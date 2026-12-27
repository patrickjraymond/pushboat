"""How GitHub is reached: as the owner through `gh`, and as the agents' own App with a token made fresh.

A transport is `(method, target, data, authorization) -> (status, headers, text)` and raises Offline when nobody
answers. A test passes its fake as one."""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import datetime
from urllib.parse import urlencode

from pushboat import settings as places
from pushboat.shapes import Offline, SignedOut

API = "https://api.github.com/"
ACCEPT = "application/vnd.github+json"
KEY_FILE = "app.pem"
# What a token may do. Never `workflows`: with it a change could rewrite what GitHub runs.
TOKEN_MAY = {"contents": "write", "pull_requests": "write", "checks": "read"}
APP_MAY = {"contents": "write", "pull_requests": "write", "checks": "read", "statuses": "read", "actions": "read",
           "metadata": "read"}


class Refused(Exception):
    """A service answered and said no."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def offline(why, until=None):
    error = Offline(why)
    error.until = until  # when a rate limit lifts, in seconds, or None
    return error


def answer(status, headers, text):
    """What a reply means: its JSON (or text), or the error it stands for."""
    try:
        body = json.loads(text) if text.strip() else None
    except ValueError:
        body = text
    if 200 <= status < 300:
        return body
    headers = {name.lower(): value for name, value in headers.items()}
    body = body if isinstance(body, dict) else {}
    message = str(body.get("message") or f"HTTP {status}")
    if status == 401:
        raise SignedOut("GitHub refused the sign-in")
    spent = headers.get("x-ratelimit-remaining") == "0" or "retry-after" in headers or "rate limit" in message.lower()
    if status == 429 or status == 403 and spent:
        wait = headers.get("retry-after")
        reset = time.time() + float(wait) if wait else float(headers.get("x-ratelimit-reset") or 0) or None
        raise offline("GitHub asks to slow down" + (f" until {datetime.fromtimestamp(reset):%H:%M}" if reset else ""), reset)
    if status >= 500:
        raise offline(f"GitHub answered HTTP {status}")
    details = "; ".join(str(e.get("message", "")) for e in body.get("errors") or [] if isinstance(e, dict))
    raise Refused(status, f"{message}: {details}" if details else message)


COLORS = "--allow-escape-sequences"  # an older gh does not know this one, so it is only given when gh asks for it


class Client:
    def call(self, method, path, body=None, params=None):
        target = path.lstrip("/") + (f"?{urlencode(params)}" if params else "")
        data = None if body is None else json.dumps(body).encode()
        return answer(*self.send(method, target, data))

    def pages(self, path, params=None, under=None):
        """Every item of a list, a hundred at a time."""
        found, page = [], 1
        while True:
            got = self.call("GET", path, params={**(params or {}), "per_page": 100, "page": page})
            got = got[under] if under else got
            found += got
            if len(got) < 100:
                return found
            page += 1


class Owner(Client):
    """GitHub as the owner. `gh` keeps the sign-in; this never sees it."""

    def __init__(self, transport=None, command="gh"):
        self.transport, self.command = transport, command

    def installed(self):
        return self.transport is not None or shutil.which(self.command) is not None

    def send(self, method, target, data):
        if self.transport:
            return self.transport(method, target, data, None)
        args = [self.command, "api", "--include", "--method", method, "-H", f"Accept: {ACCEPT}", target]
        run = lambda more: subprocess.run(args + more, input=data or b"", capture_output=True, timeout=60,
                                          env={**os.environ, "GH_PROMPT_DISABLED": "1"})
        try:
            out = run(["--input", "-"] if data is not None else [])
            if method == "GET" and COLORS.encode() in out.stderr:  # it holds back a log with colors, and only says so there
                out = run([COLORS])
        except subprocess.TimeoutExpired:
            raise offline("GitHub did not answer in a minute") from None
        except FileNotFoundError:
            raise SignedOut("The gh command is not installed") from None
        head, _, text = out.stdout.decode(errors="replace").replace("\r\n", "\n").partition("\n\n")
        lines = head.splitlines()
        if not lines or not lines[0].startswith("HTTP/"):
            said = out.stderr.decode(errors="replace")
            if out.returncode == 4 or "gh auth login" in said:
                raise SignedOut("gh is not signed in")
            raise offline("GitHub is not answering")
        return int(lines[0].split()[1]), dict(line.split(": ", 1) for line in lines[1:] if ": " in line), text

    def wide(self):
        """Whether this sign-in reaches every repository its owner can. GitHub names the scopes of such a one and says
        nothing for a fine-grained token, which holds only what was picked for it."""
        status, headers, text = self.send("GET", "user", None)
        answer(status, headers, text)
        scopes = {k.lower(): v for k, v in headers.items()}.get("x-oauth-scopes", "")
        return bool({"repo", "public_repo"} & {s.strip() for s in scopes.split(",")})

    def graphql(self, query, variables):
        got = self.call("POST", "graphql", {"query": query, "variables": variables})
        errors = got.get("errors")
        if errors:
            if any(e.get("type") == "RATE_LIMITED" for e in errors):
                raise offline("GitHub asks to slow down")
            raise Refused(200, "; ".join(str(e.get("message", "?")) for e in errors))
        return got["data"]


def urllib_transport(base, name="GitHub", accept=ACCEPT):
    def send(method, target, data, authorization):
        request = urllib.request.Request(base + target, data=data, method=method,
                                         headers={"Accept": accept, "Content-Type": "application/json", "User-Agent": "pushboat"})
        if authorization:  # not carried along when GitHub redirects to another host
            request.add_unredirected_header("Authorization", authorization)
        try:
            try:
                with urllib.request.urlopen(request, timeout=30) as reply:
                    return reply.status, dict(reply.headers), reply.read().decode(errors="replace")
            except urllib.error.HTTPError as e:
                with e:
                    return e.code, dict(e.headers), e.read().decode(errors="replace")
        except (urllib.error.URLError, OSError) as e:
            raise offline(f"{name} is not answering: {getattr(e, 'reason', e)}") from None
    return send


def b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class App(Client):
    """GitHub as the agents' App. Its token lives in this object only."""

    def __init__(self, settings, transport=None, key_path=None, git_url="https://github.com/", clock=time.time):
        self.settings, self.clock, self.git_url = settings, clock, git_url
        self.transport = transport or urllib_transport(API)
        self.key_path = key_path or places.home() / KEY_FILE
        self.held, self.expires = "", 0.0

    @property
    def push_url(self):
        return f"{self.git_url}{self.settings.repo}.git"

    def jwt(self):
        now = int(self.clock())
        if not self.settings.app.get("id") or not self.key_path.is_file():
            raise SignedOut("The agents' GitHub App is not set up")
        claims = {"iat": now - 60, "exp": now + 540, "iss": str(self.settings.app["id"])}
        signed = ".".join(b64url(json.dumps(part).encode()) for part in ({"alg": "RS256", "typ": "JWT"}, claims))
        out = subprocess.run(["/usr/bin/openssl", "dgst", "-sha256", "-sign", str(self.key_path)], input=signed.encode(),
                             capture_output=True, timeout=30)
        if out.returncode:
            raise SignedOut("The App's key file cannot sign")
        return f"{signed}.{b64url(out.stdout)}"

    def as_app(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        return answer(*self.transport(method, path, data, f"Bearer {self.jwt()}"))

    def installation(self):
        """The id under which the App is installed on the repository."""
        return self.settings.app.get("installation") or self.as_app("GET", f"repos/{self.settings.repo}/installation")["id"]

    def token(self):
        if self.held and self.expires - self.clock() > 300:
            return self.held
        if self.settings.token_command:
            self.held, self.expires = self.from_command(), self.clock() + 600
            return self.held
        only = {"repositories": [self.settings.repo.split("/")[1]], "permissions": TOKEN_MAY}
        got = self.as_app("POST", f"app/installations/{int(self.installation())}/access_tokens", only)
        self.held, self.expires = got["token"], datetime.fromisoformat(got["expires_at"]).timestamp()
        return self.held

    def from_command(self):
        try:  # no shell: the setting is one program and its arguments
            out = subprocess.run(shlex.split(self.settings.token_command), capture_output=True, text=True, timeout=60)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            out = None
        if not out or out.returncode or not out.stdout.strip():
            raise SignedOut("The token command gave no token")
        return out.stdout.strip()

    def send(self, method, target, data):
        kept = bool(self.held)
        got = self.transport(method, target, data, f"Bearer {self.token()}")
        if got[0] == 401:  # a token taken back early is made once more
            self.held = ""
            if kept:
                got = self.transport(method, target, data, f"Bearer {self.token()}")
        return got

    @contextmanager
    def push_env(self, base=None):
        """An environment in which git can push with the token, for one call. The token itself is not in it, since a program
        can read the environment of every other one of its account. It is in a file in Pushboat's own folder, which is closed
        to agents, and gone after the call. One that a crash left behind is written over by the next."""
        basic = base64.b64encode(f"x-access-token:{self.token()}".encode()).decode()
        file = places.home() / "git-sign-in"
        # the empty values clear the owner's own helpers and headers, so git can neither use their sign-in nor save this one
        places.write_private(file, f'[http "{self.git_url}"]\n\textraheader =\n\textraheader = "Authorization: Basic {basic}"\n')
        try:
            yield git_env(base, [("credential.helper", ""), ("include.path", str(file))])
        finally:
            file.unlink(missing_ok=True)


def github_repo(url):
    """owner/name from a remote's address, or ""."""
    found = re.match(r"(?:https://(?:[^@/]+@)?github\.com/|git@github\.com:|ssh://git@github\.com/)([\w.-]+/[\w.-]+?)(?:\.git)?/?$",
                     url.strip())
    return found[1] if found else ""


def owner_push_env(base=None, git_url="https://github.com/"):
    """An environment in which git pushes under the owner's own sign-in, which `gh` hands over and nothing else does.
    Only for a push the owner said yes to and the App may not make."""
    return git_env(base, [("credential.helper", ""), (f"http.{git_url}.extraheader", ""),
                          ("credential.helper", "!gh auth git-credential")])


def git_env(base, pairs):
    """`base`, or this program's environment, with these git settings on top."""
    env = dict(os.environ if base is None else base)
    first = int(env.get("GIT_CONFIG_COUNT") or 0)
    for number, (name, value) in enumerate(pairs, first):
        env[f"GIT_CONFIG_KEY_{number}"], env[f"GIT_CONFIG_VALUE_{number}"] = name, value
    env.update(GIT_CONFIG_COUNT=str(first + len(pairs)), GIT_TERMINAL_PROMPT="0", GIT_SSH_COMMAND="/usr/bin/false")
    return env


# ---- creating the App from the setup page
def form_url(settings, organization, state):
    """Where the setup page posts the manifest, as the form field `manifest`."""
    owner = settings.repo.split("/")[0]
    start = f"https://github.com/organizations/{owner}" if organization else "https://github.com"
    return f"{start}/settings/apps/new?{urlencode({'state': state})}"


def manifest(settings, back_url):
    """The App as GitHub's page offers it. No two Apps on GitHub have the same name, and none has more than 34 letters."""
    name = settings.repo.split("/")[1]
    return {"name": f"{name[:21]}-{secrets.token_hex(2)}-builder", "url": f"https://github.com/{settings.repo}", "redirect_url": back_url,
            "public": False, "default_permissions": dict(APP_MAY), "default_events": []}


def finish_manifest(code, transport=None):
    """GitHub's one-hour code becomes {"id", "slug", "key"}. The key is the caller's to write to KEY_FILE."""
    if not re.fullmatch(r"[\w-]+", code):
        raise ValueError("That is not a code from GitHub.")
    got = answer(*(transport or urllib_transport(API))("POST", f"app-manifests/{code}/conversions", b"", None))
    return {"id": got["id"], "slug": got["slug"], "key": got["pem"]}


# ---- who is trusted
class Writers:
    """Who has write access. Each person is asked about once an hour."""

    def __init__(self, github, repo, clock=time.monotonic):
        self.github, self.repo, self.clock, self.known = github, repo, clock, {}

    def can(self, login):
        """True, False, or None when it cannot be told."""
        if not login or not re.fullmatch(r"[A-Za-z0-9_-]+", login):
            return None
        kept = self.known.get(login.lower())
        if kept and self.clock() - kept[1] < 3600:
            return kept[0]
        try:
            may = self.github.call("GET", f"repos/{self.repo}/collaborators/{login}/permission")["permission"] in ("admin", "write")
        except Refused as e:
            if e.status != 404:
                return None
            may = False
        self.known[login.lower()] = (may, self.clock())
        return may
