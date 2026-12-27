"""First-time setup: what this Mac and the repository already have, and one action for each button on the setup page.

Nothing here changes GitHub until the button that says so is pressed, and every action can be pressed twice."""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from urllib.parse import quote

from pushboat import BRANCH, LINE, NAME, RULES, agent, github, keychain, lanes, newer, practice, sandbox
from pushboat import settings as places
from pushboat.github import github_repo
from pushboat.guard import SECRETS, under
from pushboat.health import WIDE
from pushboat.host import Host
from pushboat.shapes import Offline, SignedOut
from pushboat.tracker.github_issues import FORM_PATH, HELD, READY, GitHubIssues
from pushboat.tracker.linear import KEY_NAME, Linear

LINEAR_KEYS = "https://linear.app/settings/account/security"
TEAMS = "query Teams { teams(first: 50) { nodes { key name } } }"
USERS_PANE = "x-apple.systempreferences:com.apple.Users-Groups-Settings.extension"
FRESH, SLOW = 30, 300  # seconds a reading is kept
SOON = 3  # and one that found nothing, since the person may be putting it right in another window
FOUND = ("AGENTS.md", "CLAUDE.md", RULES)
INSTALL = "curl -fsSL https://claude.ai/install.sh | bash"  # the way Anthropic recommends
SIGN_IN = ("gh", "auth", "login", "--web", "--hostname", "github.com", "--git-protocol", "https")
CODE_PAGE = "https://github.com/login/device"
TOKEN = "claude setup-token"  # opens the browser, prints a token that is good for a year and keeps it nowhere
# macOS starts no sandbox inside another, so these tools must be told not to start their own
SWIFT = re.compile(r"(?<![\w-])(swift\s+(?:build|test))(?![\w.-])(?![^;&|]*--disable-sandbox)")
XCODE = re.compile(r"(?<![\w-])xcodebuild(?![\w.-])([^;&|]*)")
# for a package's own description, for its plugins, and for macros such as `@Observable`
XCODE_OPTIONS = ("-IDEPackageSupportDisableManifestSandbox=1", "-IDEPackageSupportDisablePluginExecutionSandbox=1",
                 "OTHER_SWIFT_FLAGS='$(inherited) -disable-sandbox'")
MINE = {"affiliation": "owner,collaborator,organization_member", "sort": "pushed"}


class Outside:
    """What setup and the checkup ask of this Mac, GitHub and Linear. A test passes its own."""

    def __init__(self, owner=None, transport=None, linear=None, keys=keychain, run=None, signed_in=None, ask=agent.ask, trial=None, begin=None, recipe=newer.recipe):
        self.owner = owner or github.Owner()
        self.transport, self.linear, self.keys, self.ask = transport, linear, keys, ask
        self.run = run or command
        self.signed_in = signed_in or claude_signed_in
        self.trial = trial or try_out
        self.begin = begin or begin_
        self.recipe = recipe

    def open(self, url):
        self.run(["/usr/bin/open", url])


def begin_(args):
    """Starts a command that waits for the person. What it says is read line by line, and it opens no browser itself."""
    return subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            errors="replace", start_new_session=True, env={**os.environ, "GH_BROWSER": "/usr/bin/true"})


def command(args, timeout=30):
    """(exit code, what it printed, what it complained of). A program that is not there is code 127."""
    try:
        done = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=timeout,
                              stdin=subprocess.DEVNULL, env={**os.environ, "GH_PROMPT_DISABLED": "1"})
    except FileNotFoundError:
        return 127, "", ""
    except (OSError, subprocess.TimeoutExpired):
        return 1, "", "It did not answer."
    return done.returncode, done.stdout, done.stderr


def try_out(settings, command_):
    """(whether it passed, the end of what it said): this command in a new copy of the project, as a lane would run it and
    kept from the same things."""
    root = places.home() if places.lanes_away() else places.lanes_kept()
    with tempfile.TemporaryDirectory(prefix="trial-", dir=root) as folder:
        copy = Path(folder) / "project"
        code, _, said = command(["gh", "repo", "clone", settings.repo, str(copy), "--", "-q", "--depth", "1", "--branch", settings.main], 900)
        if code:
            return False, f"The project could not be copied. {said.strip()[-300:]}"
        run = agent.spawn(["/bin/sh", "-c", f"exec 2>&1\n{command_}"], copy, agent.clean_env(Path(folder) / "env", "trial"),
                          Path(folder) / "trial.txt", settings)
        try:
            until = time.monotonic() + settings.check_minutes * 60
            while agent.running(run) and time.monotonic() < until:
                time.sleep(0.2)
            code, said = agent.exit_code(run), Path(run.transcript).read_text(errors="replace")
        finally:
            agent.stop(run)  # also what it left behind
        if code is None:
            said = f"It was not done after {settings.check_minutes} minutes."
        if code == 127:  # how a shell says that a command is not there
            said = said.strip()[-450:] + "\nA tool that this needs is not on this Mac. Install it, then test again."
        said = said.strip()
        return code == 0, said if len(said) <= 600 else said[-600:].partition("\n")[2] or said[-600:]  # from the start of a line


def for_sandbox(command_):
    """The command with the options that Swift and Xcode need inside a sandbox."""
    def xcode(found):
        return " ".join(["xcodebuild", *(option for option in XCODE_OPTIONS if option not in found[1])]) + found[1]
    return XCODE.sub(xcode, SWIFT.sub(r"\1 --disable-sandbox", command_))


def claude_signed_in():
    """True, False, or None when Claude Code is not installed."""
    try:
        return agent.signed_in("claude", agent.clean_env(places.home() / "sign-in", "sign-in"))
    except FileNotFoundError:
        return None


def tailscale_tool():
    return shutil.which("tailscale") or "/Applications/Tailscale.app/Contents/MacOS/Tailscale"


def check_command(files, read):
    """(the command, the file it came from) for the root of a project, or ("", ""). read(name) gives a file's text."""
    if "package.json" in files:
        try:
            scripts = json.loads(read("package.json")).get("scripts", {})
        except (ValueError, AttributeError):
            scripts = {}
        with_ = next((tool for lock, tool in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lock", "bun"),
                                              ("bun.lockb", "bun")) if lock in files), "npm")
        for name in ("check", "test"):
            if name in scripts and "no test specified" not in str(scripts[name]):
                return f"{with_} test" if name == "test" and with_ != "bun" else f"{with_} run {name}", "package.json"
    if "Makefile" in files:
        text = read("Makefile")
        for name in ("check", "test"):
            if re.search(rf"^{name}\s*:(?!=)", text, re.M):
                return f"make {name}", "Makefile"
    if "pyproject.toml" in files:
        if "pytest" in read("pyproject.toml"):
            return "python3 -m pytest", "pyproject.toml"
        if "tests" in files:
            return "python3 -m unittest discover", "pyproject.toml"
    for name, run in (("Package.swift", "swift test"), ("Cargo.toml", "cargo test"), ("go.mod", "go test ./...")):
        if name in files:
            return run, name
    return "", ""


def row(k, word, head, text, fix="", main=False, **more):
    return {"k": k, "w": word, "head": head, "text": text, "fix": fix, "main": main, **more}


def press(**answer):
    return {"setup": answer}


LINEAR = ("key", "teams", "ready state", "states", "writers linear")
OUR_LABEL = NAME.lower()  # the one label setup offers to keep to
CHANGED = {  # the readings each button makes old. A button that is not here changes none
    "repo": ("organization", "installation", "project", "labels", "writers github", "branches"), "branch": ("project",), "tracker": ("labels", *LINEAR),
    "linear_key": LINEAR, "team": LINEAR, "ready": LINEAR, "prepare": ("labels", *LINEAR), "look": ("project",), "practice": ("repos", "organization", "installation", "project", "labels", "branches"),
    "identity": ("installation",), "install": ("installation",), "phone": ("tailscale",), "disk": ("disks",),
    "label": ("ready state",), "claude_token": ("claude token",)}


def together(*asks):
    """Asks everything at once and waits for all the answers. Each trip to GitHub takes a third of a second."""
    with ThreadPoolExecutor(len(asks)) as pool:
        return [asked.result() for asked in [pool.submit(ask) for ask in asks]]


def people(n):
    return "1 person" if n == 1 else f"{n} people"


class Setup:
    """The setup page's state and its buttons. `program` holds the settings and saves what changes."""

    def __init__(self, program, outside, clock=time.monotonic):
        self.program, self.outside, self.clock, self.kept = program, outside, clock, {}
        self.asking, self.forgot = {}, {}
        self.trial = None  # {"command", "state": running, passed, failed or options, "seconds", "text", "better", "lower", "ask"}
        self.signing = None  # {"state": waiting or failed, "code", "text"} while gh waits for the person
        self.getting = None  # {"state": running or failed, "text"} while Claude Code is installed

    @property
    def settings(self):
        return self.program.settings

    # ---- readings, kept a while so the page's asking costs nothing
    def reading(self, name, seconds, take, missing=None):
        with self.asking.setdefault(name, threading.RLock()):  # a second asker waits for the first one's answer
            kept = self.kept.get(name)
            if kept and self.clock() - kept[0] < (seconds if kept[1] and kept[1] != missing else min(seconds, SOON)):
                return kept[1]
            forgot = self.forgot.get(name)
            try:
                value = take()
            except (github.Refused, Offline, SignedOut, OSError, ValueError, KeyError, TypeError):
                value = missing
            if forgot == self.forgot.get(name):  # else a button changed something after this was asked
                self.kept[name] = (self.clock(), value)
            return value

    def forget(self, *names):
        """These readings, or every one."""
        for name in names or [*self.kept, *self.asking]:
            self.forgot[name] = self.forgot.get(name, 0) + 1
            self.kept.pop(name, None)

    def read_ahead(self):
        """Everything the page shows, asked at once. Each answer is kept, so the lines that need it only pick it up."""
        linear = (self.key_saved, self.teams) if self.settings.tracker == "linear" else ()
        together(self.repos, self.login, self.wide, self.claude, self.token, self.identity, self.project, self.prepared, self.writers,
                 self.tailscale, self.disks, self.branches, *linear)

    def login(self):
        return self.reading("login", SLOW, lambda: self.outside.owner.call("GET", "user")["login"], "")

    def wide(self):
        """Whether the owner's GitHub sign-in reaches every repository, or None when GitHub does not say."""
        return self.reading("wide", SLOW, self.outside.owner.wide)

    def claude(self):
        return self.reading("claude", SLOW, self.outside.signed_in)

    def token(self):
        """What agents sign in with while the Keychain is closed to them: "key", an API key of this Mac, or a token of
        Claude's own, "saved" or "missing"."""
        if any(os.environ.get(name) for name in agent.MODEL_SIGN_IN[:2]):
            return "key"
        return "saved" if self.reading("claude token", SLOW, lambda: bool(self.outside.keys.get(agent.CLAUDE_TOKEN)), False) else "missing"

    def repos(self):
        def take():
            found = []
            folder = places.home() / "folder"  # where `setup` was started
            if folder.exists():
                code, out, _ = self.outside.run(["git", "-C", folder.read_text().strip(), "config", "--get", "remote.origin.url"])
                found = [github_repo(out)] if code == 0 else []
            listed = [r for r in self.outside.owner.pages("user/repos", MINE)
                      if r.get("permissions", {}).get("push") and not r.get("archived")]
            who = self.login().lower()
            names = [r["full_name"] for r in listed]
            return {"here": found[0] if found and found[0] in names else "", "all": names,
                    "shared": [r["full_name"] for r in listed if r["owner"]["login"].lower() != who]}
        return self.reading("repos", SLOW, take, {"here": "", "all": [], "shared": []})

    def branches(self):
        """{"default", "all"}: the repository's branches that can be worked from, the default one first."""
        if not self.settings.repo:
            return {"default": "", "all": []}

        def take():
            owner, path = self.outside.owner, f"repos/{self.settings.repo}"
            repo, found = together(lambda: owner.call("GET", path), lambda: owner.pages(f"{path}/branches"))
            default = repo["default_branch"]
            others = [b["name"] for b in found if b["name"] != default and not b["name"].startswith((BRANCH, LINE)) and usable(b["name"])]
            return {"default": default, "all": [default, *others]}
        return self.reading("branches", FRESH, take, {"default": "", "all": []})

    def tracker(self):
        settings = self.settings
        if settings.tracker == "linear":
            return Linear(replace(settings, linear=dict(settings.linear)), self.outside.linear,
                          lambda: self.outside.keys.get(KEY_NAME))
        return GitHubIssues(settings, self.outside.owner)

    def app(self):
        return github.App(self.settings, self.outside.transport)

    def key_saved(self):
        return self.reading("key", SLOW, lambda: bool(self.outside.keys.get(KEY_NAME)), False)

    def teams(self):
        return self.reading("teams", FRESH, lambda: self.tracker().send(TEAMS)["teams"]["nodes"], None)

    def disks(self):
        return self.reading("disks", SOON, lanes.connected_disks, [])

    def writers(self):
        """How many people can mark a ticket ready, or None."""
        return self.reading(f"writers {self.settings.tracker}", SLOW, lambda: len(self.tracker().can_mark_ready()))

    def tailscale(self):
        """{"name", "login"} of this Mac on the owner's Tailscale network, {} when it is off, None when not installed."""
        def take():
            code, out, _ = self.outside.run([tailscale_tool(), "status", "--json"])
            if code == 127:
                return None
            found = json.loads(out) if code == 0 else {}
            if found.get("BackendState") != "Running":
                return {}
            user = found.get("User", {}).get(str(found["Self"].get("UserID")), {}).get("LoginName", "")
            return {"name": found["Self"]["DNSName"].rstrip(".").lower(), "login": "" if user == "tagged-devices" else user}
        return self.reading("tailscale", SLOW, take, {})

    def identity(self):
        """"ok", "not installed" or "missing": whether the agents' own GitHub identity is ready."""
        settings = self.settings
        if settings.token_command:
            return "ok"
        if not settings.app.get("id") or not (places.home() / github.KEY_FILE).is_file():
            return "missing"
        if settings.app.get("installation"):
            return "ok"

        def installed():
            found = self.app().installation()
            self.program.change(app={**self.settings.app, "installation": found})
            return "ok"
        return self.reading("installation", 10, installed, "not installed")

    def project(self):
        """What the repository's main branch already has, or None when it cannot be read."""
        settings, owner = self.settings, self.outside.owner
        if not settings.repo:
            return None
        path = f"repos/{settings.repo}/contents"

        def listed(folder):
            try:
                return [e["name"] for e in owner.call("GET", f"{path}/{folder}".rstrip("/"), params={"ref": settings.main})]
            except github.Refused as e:
                if e.status != 404:
                    raise
                return []

        def read(name):
            got = owner.call("GET", f"{path}/{name}", params={"ref": settings.main})
            return base64.b64decode(got["content"]).decode(errors="replace")

        def take():
            files, own, checked = together(lambda: listed(""), lambda: listed(RULES), Host(settings, owner, None).has_checks)
            said = read(f"{RULES}/check.md") if "check.md" in own else ""
            found = next(filter(None, places.values(said, "Before a merge")), "")
            command_, source = (found, f"{RULES}/check.md") if found else check_command(files, read)
            return {"has": [n for n in FOUND if n in files], "command": command_, "source": source,
                    "rules": bool(own), "written": bool(found),
                    "github": checked}
        return self.reading("project", FRESH, take)

    def prepared(self):
        """Whether the tickets' place has its labels."""
        if self.settings.tracker == "linear":
            return bool(self.settings.linear.get("ready"))
        if not self.settings.repo:
            return False

        def take():
            owner, path = self.outside.owner, f"repos/{self.settings.repo}"
            labels, _ = together(lambda: owner.pages(f"{path}/labels"), lambda: owner.call("GET", f"{path}/contents/{FORM_PATH}"))
            return {READY, HELD} <= {label["name"].lower() for label in labels}
        return self.reading("labels", FRESH, take, False)

    # ---- the page
    def state(self):
        self.read_ahead()
        repos = self.repos()
        if not self.settings.repo and repos["here"]:
            self.tried(self.choose_repo, repos["here"])
            self.forget(*CHANGED["repo"])
            self.read_ahead()
        settings = self.settings
        checks, needs, steps = [], [], []
        for step, adds in (("in", (self.tools, self.agent_line)), ("project", (self.repo_line,)), ("agents", (self.identity_line,)),
                           ("tests", (self.check_lines,)), ("issues", (self.tickets_line,)), ("settings", (self.disk_line,))):
            rows, left = len(checks), len(needs)
            for add in adds:
                add(checks, needs)
            for one in checks[rows:]:
                one["step"] = step
            steps.append({"id": step, "need": next(iter(needs[left:]), "")})
        writers = self.writers()
        mark = "move an issue to ready in Linear" if settings.tracker == "linear" else "add the ready label"
        ready = {"text": f"{people(writers)} can {mark}." if writers else f"Everyone who can {mark} can start work.",
                 "warning": "Anyone can read this repository and open an issue. Only a mark from someone with write access "
                            "starts one, so read a stranger's issue before you mark it. GitHub hides some text in an issue. "
                            "To see all of it, press Edit there." if settings.public else ""}
        repos = self.repos()
        return {"account": settings.account or "own", "login": self.login(), "repo": settings.repo,
                "repos": list(dict.fromkeys(filter(None, [settings.repo, *repos["all"]]))), "shared": repos["shared"],
                "main": settings.main, "branches": self.branches()["all"], "checks": checks, "steps": steps, "test": self.test_state(),
                "sandbox": {"level": settings.sandbox, "read": settings.also_read, "apple": "apple" in settings.kits, "watch": "watch" in settings.kits, "token": self.token()},
                "tracker": settings.tracker, "linear": self.linear_state(), "ready": ready, "lanes": settings.lanes,
                "disk": {"value": places.lanes_disk(), "choices": lanes.disk_choices(self.disks())},
                "merge": settings.merge, "public": settings.public, "needs": needs, "started": settings.started}

    def linear_state(self):
        settings = self.settings
        mine = settings.tracker == "linear"
        saved = mine and self.key_saved()
        teams = (self.teams() if saved else None) or []
        return {"key_url": LINEAR_KEYS, "saved": saved, "label": settings.linear_label, "team": settings.linear.get("team", ""),
                "teams": [[t["key"], t["name"]] for t in teams]}

    def test_state(self):
        """What proves a change: the command the project keeps, GitHub's own checks, or one that was found and not tried yet."""
        found = self.project() or {}
        how = ("written" if found.get("written") else "github" if found.get("github") else "found" if found.get("command") else "")
        command_ = found.get("command", "")
        better = for_sandbox(command_) if self.settings.sandbox != "off" else command_
        corrected = how == "found" and better != command_  # a guess of Pushboat's own, so it may as well be right
        return {"how": how, "command": better if corrected else command_, "corrected": corrected,
                "better": better if how == "written" and better != command_ else "", "source": found.get("source", ""), "trial": self.trial}

    def repo_line(self, checks, needs):
        if not self.settings.repo:
            needs.append("choose a repository")

    def tried(self, run, *args):
        try:
            run(*args)
        except (github.Refused, Offline, SignedOut, OSError, ValueError, KeyError):
            pass

    def tools(self, checks, needs):
        who = self.login()
        if who:
            checks.append(row("yes", "Signed in", "GitHub", f"You are {who}."))
        else:
            needs.append("sign in to GitHub")
            checks.append(self.sign_in_row() if self.outside.owner.installed() else self.no_tool_row())
        if who and self.settings.sandbox != "hidden" and self.wide():
            checks.append(row("warn", "Wide", WIDE,
                              "An agent that means to can take it, in either Mac account. A token for one repository does not "
                              "work here yet, because GitHub does not let one read checks."))

    def no_tool_row(self):
        said = "Its tool, gh, is not on this Mac yet."
        if shutil.which("brew"):
            return row("warn", "Needs you", "GitHub", f"{said} Run this in Terminal.", "Copy the command", True, copy="brew install gh")
        return row("warn", "Needs you", "GitHub", f"{said} Install it from cli.github.com.")

    def sign_in_row(self):
        now = self.signing or {"state": "", "code": "", "text": ""}
        if now["code"]:
            return row("warn", "Needs you", "GitHub", "Enter this code on GitHub, and this page goes on by itself.",
                       "Open GitHub", True, link=CODE_PAGE, code=now["code"])
        if now["state"] == "waiting":
            return row("mu", "Starting", "GitHub", "The code comes in a moment.")
        failed = f"GitHub did not sign you in. {now['text']}".strip() if now["state"] == "failed" else ""
        return row("warn", "Needs you", "GitHub", failed or "Press the button. You get a short code to enter on GitHub.",
                   "Try again" if failed else "Sign in", True, do=press(sign_in=True))

    def agent_line(self, checks, needs):
        signed = self.claude()
        own = "" if self.settings.sandbox == "off" else self.token()
        if signed and own == "missing":
            needs.append("give Claude a token of its own")
            checks.append(row("warn", "Needs you", "Claude Code", f"{NAME} closes your Keychain to agents, so Claude needs a token of its own. "
                              "This command makes one.", "Copy the command", True, copy=TOKEN, token=True))
            return
        if signed:
            checks.append(row("yes", "Signed in", "Claude Code", {
                "": f"{NAME} starts it and never sees the sign-in.", "key": "Agents use the API key that is set on this Mac.",
                "saved": "Agents use a token of their own. It is in the Keychain of this Mac."}[own]))
            return
        needs.append("sign in to Claude Code")
        now = self.getting or {"state": "", "text": ""}
        if signed is not None:
            checks.append(row("warn", "Needs you", "Claude Code", "Run claude in Terminal and sign in.", "Copy the command", True, copy="claude"))
        elif now["state"] == "running":
            checks.append(row("mu", "Installing", "Claude Code", "This takes a minute or two."))
        elif now["state"] == "failed":
            checks.append(row("warn", "Needs you", "Claude Code", f"It was not installed. {now['text']} Run this in Terminal to try again.",
                              "Copy the command", True, copy=INSTALL))
        else:
            checks.append(row("warn", "Needs you", "Claude Code", f"It is not on this Mac yet. {NAME} gets it from Anthropic and installs it for you.",
                              "Install it", True, do=press(get_claude=True)))

    def identity_line(self, checks, needs):
        state, slug, repo = self.identity(), self.settings.app.get("slug", ""), self.settings.repo or "your repository"
        if state == "ok" and not slug:
            checks.append(row("yes", "Ready", "The agents’ GitHub identity", "A token from your own command."))
            return
        make, allow = "Create the name", "Allow it to use your repository"
        how = f"On GitHub, choose Only select repositories and pick {repo}."
        if state == "missing":
            needs.append("create the agents’ name")
            more = {"form": self.form()} if self.settings.repo else {}
            checks.append(row("warn", "Needs you", make, "GitHub opens with everything filled in. Press the green button there.",
                              "Create it" if more else "", True, **more))
            checks.append(row("mu", "Next", allow, how))
            return
        checks.append(row("yes", "Created", make, slug))
        if state == "ok":
            checks.append(row("yes", "Allowed", allow, f"{NAME} uses only {repo}. " + ("At Off, an agent can read its key." if self.settings.sandbox == "off" else "Agents never hold its key.")))
        else:
            needs.append("allow the agents to use the repository")
            checks.append(row("warn", "Needs you", allow, how, "Allow it", True, do=press(install=True)))

    def form(self):
        """What the browser posts to GitHub to create the App."""
        nonce = places.home() / "manifest-state"
        if not nonce.exists():
            places.write_private(nonce, secrets.token_urlsafe(24))
        organization = self.reading("organization", SLOW, lambda: self.outside.owner.call(
            "GET", f"repos/{self.settings.repo}")["owner"]["type"] == "Organization", False)
        back = f"http://127.0.0.1:{self.settings.port}/setup/github"
        return {"post": github.form_url(self.settings, organization, nonce.read_text()),
                "fields": {"manifest": json.dumps(github.manifest(self.settings, back))}}

    def tickets_line(self, checks, needs):
        if self.settings.tracker == "github":
            head, text = "The ready label and an issue form", "The label says what can start. The form asks for what an agent needs."
            if self.prepared():
                checks.append(row("yes", "Added", head, text))
            else:
                needs.append("add the ready label")
                default = self.branches()["default"] or self.settings.main
                where = default if default == self.settings.main else f"{default}, the only branch GitHub reads it from"
                checks.append(row("warn", "Needs you", head, f"{text} It adds a few labels and one file on {where}.", "Add them", True,
                                  **({"do": press(prepare=True)} if self.settings.repo else {})))
            return
        if not self.key_saved():
            needs.append("connect Linear")
            return
        if self.teams() is None:
            needs.append("connect Linear with a key that works")
            checks.append(row("no", "No answer", "Linear", "Linear did not accept the key or did not answer."))
            return
        checks.append(row("yes", "Connected", "Linear", "The key is in the Keychain of this Mac."))
        if not self.settings.linear.get("team"):
            needs.append("choose a Linear team")
            return
        name, settled, inside = self.reading("ready state", FRESH, lambda: self.tracker().ready_state(), ("", False, 0))
        now = f"{inside} {'issue is' if inside == 1 else 'issues are'} in it now, and Pushboat can start {'it' if inside == 1 else 'them'}." if inside else "No issue is in it now."
        if settled and self.prepared():
            checks.append(row("yes", "Ready", f"The status {name}", f"Only the issues in it can start. {now}"))
            return
        needs.append("add the status Ready")
        if settled:
            checks.append(row("warn", "Needs you", f"The status {name}", f"Only the issues in it can start. {now} This also adds a needs-you label.",
                              "Use it", True, do=press(prepare=True)))
        else:
            checks.append(row("warn", "Needs you", "A status named Ready", "Your team needs one more status, so that only the issues you choose can start.",
                              "Add it", True, do=press(ready="Ready")))

    def check_lines(self, checks, needs):
        found = self.project() or {}
        if not (found.get("written") or found.get("github")):
            needs.append("choose how a change is tested")

    def disk_line(self, checks, needs):
        free = lanes.free()
        if free is None:
            needs.append("connect the disk with the working copies")
            checks.append(row("no", "Not connected", "The disk with the working copies", "Connect it, or choose another one."))
        elif free < self.settings.disk_floor_gb + 10:
            checks.append(row("warn", "Nearly full", "Disk space", f"{free:.0f} GB is free. New issues are refused below {self.settings.disk_floor_gb} GB."))

    # ---- the buttons
    def act(self, sent):
        """One action. Raises ValueError, in words for the page."""
        if not isinstance(sent, dict) or len(sent) != 1:
            raise ValueError("That is not something setup does.")
        (name, value), = sent.items()
        wanted = {"sandbox": str, "claude_token": str, "folder": str, "close": str, "apple": bool, "watch": bool, "branch": str, "label": str, "disk": str, "account": str, "open": str, "repo": str, "tracker": str, "linear_key": str, "team": str, "ready": str,
                  "lower": bool, "lanes": int, "merge": str, "identity": bool, "install": bool, "prepare": bool, "test": str, "look": bool, "sign_in": bool, "get_claude": bool, "practice": bool, "phone": bool, "start": bool}
        if name not in wanted or type(value) is not wanted[name]:
            raise ValueError("That is not something setup does.")
        try:
            getattr(self, "set_" + name)(value)
        except github.Refused as e:
            raise ValueError(f"It was refused: {e}") from None
        except (Offline, SignedOut, OSError) as e:
            raise ValueError(str(e)) from None
        finally:
            if name in CHANGED:
                self.forget(*CHANGED[name])

    def set_account(self, value):
        if value not in ("own", "separate"):
            raise ValueError("The account is your own or a separate one.")
        self.program.change(account=value)

    def set_open(self, value):
        if value != "users":
            raise ValueError("That is not something setup opens.")
        self.outside.open(USERS_PANE)

    def set_repo(self, value):
        if value not in self.repos()["all"]:
            raise ValueError("Choose a repository from the list.")
        self.choose_repo(value)

    def choose_repo(self, repo):
        if repo == self.settings.repo:
            return
        found = self.outside.owner.call("GET", f"repos/{repo}")
        public = found["private"] is False
        app = {k: v for k, v in self.settings.app.items() if k != "installation"}
        kits, self.trial = self.kits_for(repo, found["default_branch"]), None
        with self.program.between_sweeps():
            if self.settings.repo and places.lanes_away():
                raise ValueError("Connect the disk with the working copies first, or choose another place for them in Settings, Work.")
            self.program.may_move()
            closed = {}
            if self.settings.repo:
                if self.settings.tracker == "linear":  # the team stays chosen, and its issues may belong to the last project
                    places.write_private(places.home() / "HOLD", "")
                lanes.leave()
                closed = self.settings.start_closed()
                if self.settings.tracker == "linear":
                    closed["closed_again"] = True  # so that the page says why it is paused
            self.program.change(repo=repo, main=found["default_branch"], public=public, became_public=False, app=app, kits=kits,
                                merge="ask" if public and self.settings.merge == "auto" else self.settings.merge, **closed)

    def kits_for(self, repo, branch):
        """The kits that this project's files ask for, in any folder of it."""
        try:
            tree = self.outside.owner.call("GET", f"repos/{repo}/git/trees/{quote(branch, safe='')}", params={"recursive": 1})["tree"]
        except (github.Refused, KeyError):
            return []  # a repository with nothing in it yet
        apple = any(re.search(r"(^|/)Package\.swift$|\.(xcodeproj|xcworkspace)(/|$)", entry["path"]) for entry in tree)
        return ["apple"] if apple else []

    # ---- what agents can use
    def set_sandbox(self, value):
        """The owner's level. One that a trial offered also keeps the trial's command, which passed there."""
        was, trial = self.settings, self.trial
        if was.sandbox == "off" and value != "off" and self.token() == "missing":
            raise ValueError("Give Claude a token of its own first.")
        kits = self.kits_for(was.repo, was.main) if was.sandbox == "off" and was.repo else was.kits
        self.program.change(sandbox=value, sandbox_chosen=True, closed_again=False, kits=kits)
        if trial and trial["lower"] == value:
            self.write_check(trial["command"])
            self.trial = {**trial, "state": "passed", "lower": "", "text": ""}
        elif trial and value != was.sandbox:
            self.trial = None  # it was made at the other level
        self.forget("project")

    def set_claude_token(self, value):
        """What `claude setup-token` printed. A narrow Terminal breaks it into lines, so what stands between them goes."""
        token = "".join(value.split())
        if not token.startswith("sk-ant-") or token.startswith("sk-ant-api"):
            raise ValueError("That is not the token. Copy the long line that starts with sk-ant-.")
        self.outside.keys.put(agent.CLAUDE_TOKEN, token)

    def set_folder(self, value):
        value = value.strip()
        chosen, full = self.settings.change(also_read=[*dict.fromkeys([*self.settings.also_read, value])]), os.path.expanduser(value)
        if not os.path.exists(full):
            raise ValueError(f"There is nothing at {value}.")
        if under(full, [*SECRETS, places.home(), places.lanes_home()]):
            raise ValueError(f"That stays closed to agents. It holds sign-ins or {NAME}’s own files.")
        self.program.change(also_read=chosen.also_read)

    def set_close(self, value):
        self.program.change(also_read=[folder for folder in self.settings.also_read if folder != value])

    def set_apple(self, value):
        self.set_kit("apple", value)

    def set_watch(self, value):
        self.set_kit("watch", value)

    def set_kit(self, kit, on):
        others = [k for k in self.settings.kits if k != kit]
        self.program.change(kits=[*others, kit] if on and kit not in self.settings.kits else self.settings.kits if on else others)

    def set_practice(self, value):
        """A private repository on the owner's account with the bird list and its issues. One made before is used again."""
        if not shutil.which("node"):
            raise ValueError("The practice project needs Node.js. Run brew install node in Terminal, then press it again.")
        owner, who = self.outside.owner, self.login()
        if not who:
            raise ValueError("Sign in to GitHub first.")
        repo = f"{who}/{practice.REPO}"
        path = f"repos/{repo}"
        try:
            owner.call("GET", path)
        except github.Refused as e:
            if e.status != 404:
                raise
            owner.call("POST", "user/repos", {"name": practice.REPO, "description": practice.ABOUT, "private": True, "auto_init": True})
        branch = owner.call("GET", path)["default_branch"]
        names = {e["name"] for e in owner.call("GET", f"{path}/contents")}
        if "server.js" not in names:
            head = owner.call("GET", f"{path}/git/ref/heads/{branch}")["object"]["sha"]
            tree = owner.call("POST", f"{path}/git/trees", {"base_tree": head, "tree": [
                {"path": name, "mode": "100644", "type": "blob", "content": text} for name, text in practice.FILES.items()]})["sha"]
            new = owner.call("POST", f"{path}/git/commits", {"message": "A small bird list with tests", "tree": tree, "parents": [head]})["sha"]
            owner.call("PATCH", f"{path}/git/refs/heads/{branch}", {"sha": new})
        have = {i["title"] for i in owner.pages(f"{path}/issues", {"state": "all"})}
        for title, body in practice.ISSUES:
            if title not in have:
                owner.call("POST", f"{path}/issues", {"title": title, "body": body})
        self.choose_repo(repo)

    def set_branch(self, value):
        if value not in self.branches()["all"]:
            raise ValueError("Choose a branch from the list.")
        if value != self.settings.main:
            self.program.may_move()
            self.program.change(main=value)

    def set_tracker(self, value):
        if value != self.settings.tracker:
            self.program.may_move()
            self.program.change(tracker=value)

    def set_linear_key(self, value):
        """Linear is asked first, so a key that does not work is never kept and never replaces one that does."""
        value = value.strip()
        try:
            teams = Linear(self.settings, self.outside.linear, lambda: value).send(TEAMS)["teams"]["nodes"]
        except SignedOut:
            raise ValueError("Linear does not know that key. Copy the whole key again, or create a new one.") from None
        except github.Refused as e:
            raise ValueError(f"{e}. The key was not saved.") from None
        self.outside.keys.put(KEY_NAME, value)
        if len(teams) == 1:
            self.program.change(linear={**self.settings.linear, "team": teams[0]["key"]})

    def set_team(self, value):
        if value not in [t["key"] for t in self.tracker().send(TEAMS)["teams"]["nodes"]]:
            raise ValueError("Linear has no team with that key.")
        if value != self.settings.linear.get("team"):
            self.program.may_move()
            self.program.change(linear={"team": value})

    def set_label(self, value):
        if value not in ("", OUR_LABEL, self.settings.linear_label):
            raise ValueError(f"Choose every ready issue, or only issues with the label {OUR_LABEL}.")
        if value and self.settings.tracker == "linear" and self.settings.linear.get("team"):
            self.tracker().label_id(value)  # with no such label in Linear nothing would ever start
        self.program.change(linear_label=value)

    def set_disk(self, value):
        self.program.move_lanes(value)

    def set_lanes(self, value):
        self.program.change(lanes=value)

    def set_merge(self, value):
        self.program.change(merge=value)

    def set_identity(self, value):
        raise ValueError("Press Create it, which opens GitHub.")

    def set_install(self, value):
        slug = self.settings.app.get("slug", "")
        if not re.fullmatch(r"[\w-]+", slug):
            raise ValueError("Create the agents’ identity first.")
        self.outside.open(f"https://github.com/apps/{slug}/installations/new")

    def identity_back(self, code, state):
        """GitHub sends the browser back here with a code good for one hour."""
        nonce = places.home() / "manifest-state"
        if not nonce.exists() and self.settings.app.get("id"):
            return  # the same page loaded again
        if not nonce.exists() or not secrets.compare_digest(state, nonce.read_text()):
            raise ValueError("That answer is not for this setup. Press Create it again.")
        try:
            made = github.finish_manifest(code, self.outside.transport)
        except (github.Refused, Offline, SignedOut) as e:
            raise ValueError(f"GitHub did not finish it: {e}") from None
        places.write_private(places.home() / github.KEY_FILE, made["key"])
        self.program.change(app={"id": made["id"], "slug": made["slug"]})
        nonce.unlink()
        self.forget("installation")

    def set_ready(self, value):
        """The yes to a state of the Linear team that is not named Ready."""
        tracker = self.tracker()
        if self.settings.tracker != "linear":
            raise ValueError("Choose Linear first.")
        if value == "Ready":
            tracker.add_ready()
        elif tracker.ready_state()[0] != value:
            raise ValueError(f"The Linear team has no status called {value} that can mean ready.")
        tracker.settings.linear = {**tracker.settings.linear, "ready": value}
        tracker.prepare()
        self.program.change(linear=tracker.settings.linear)

    def set_prepare(self, value):
        tracker = self.tracker()
        said = tracker.prepare()
        if self.settings.tracker == "linear":
            self.program.change(linear=tracker.settings.linear)
        elif said:
            raise ValueError(" ".join(said))

    def set_look(self, value):
        """Reads the project again. The forgetting is in CHANGED."""

    def set_sign_in(self, value):
        if not (self.signing and self.signing["state"] == "waiting"):
            self.signing = {"state": "waiting", "code": "", "text": ""}
            threading.Thread(target=self.sign_in, daemon=True).start()

    def sign_in(self):
        """Runs gh's own sign-in, which gives a code and waits. gh keeps the result, and this never sees it."""
        done, said = False, ""
        try:
            with self.outside.begin(SIGN_IN) as run:
                for line in run.stdout:
                    said = line.strip() or said
                    if code := re.search(r"\b[A-Z0-9]{4}-[A-Z0-9]{4}\b", line):
                        self.signing = {"state": "waiting", "code": code[0], "text": ""}
            done = run.returncode == 0
        except OSError as e:
            said = str(e)
        self.signing = None if done else {"state": "failed", "code": "", "text": said[-200:]}
        self.forget("login", "wide", "repos")

    def set_get_claude(self, value):
        if not (self.getting and self.getting["state"] == "running"):
            self.getting = {"state": "running", "text": ""}
            threading.Thread(target=self.get_claude, daemon=True).start()

    def get_claude(self):
        code, out, complaint = self.outside.run(["/bin/bash", "-o", "pipefail", "-c", INSTALL], timeout=900)
        said = (complaint.strip() or out.strip()).splitlines()
        self.getting = {"state": "failed", "text": said[-1][-200:] if said else ""} if code else None
        self.forget("claude")

    def set_test(self, value):
        """Tries this command in a new copy of the project, and keeps it in the project when it passes."""
        value = value.strip()
        if not value or len(value) > 500 or "`" in value or not value.isprintable():
            raise ValueError("Write the command on one line.")
        if not self.settings.repo:
            raise ValueError("Choose a repository first.")
        if self.trial and self.trial["state"] == "running":
            raise ValueError("One test is running already.")
        self.trial = {"command": value, "state": "running", "seconds": 0, "text": "", "better": "", "lower": "", "ask": False}
        if self.settings.sandbox != "off" and (better := for_sandbox(value)) != value:
            self.trial.update(state="options", better=better)
            return
        threading.Thread(target=self.try_command, args=(value,), daemon=True).start()

    def try_command(self, value):
        began, passed = time.monotonic(), False
        try:
            passed, said = self.outside.trial(self.settings, value)
            took = time.monotonic() - began
            if passed:
                self.write_check(value)
        except (github.Refused, Offline, SignedOut, OSError, ValueError, sandbox.NoSandbox) as e:
            passed, said, took = False, f"It passed, but {RULES}/check.md was not written: {e}" if passed else str(e), 0
        self.trial = {"command": value, "state": "passed" if passed else "failed", "seconds": round(took), "text": said, "better": "", "lower": "",
                      # the owner may have it tried with less around it, which nothing here does unasked
                      "ask": not passed and self.settings.sandbox != "off" and 0 < took < self.settings.check_minutes * 60}
        self.forget("project")

    def set_lower(self, value):
        """The owner said yes: the command that just failed runs again with less around it, to find where it passes."""
        if not self.trial or not self.trial.get("ask"):
            raise ValueError("Test the command first.")
        self.trial = {**self.trial, "state": "running", "ask": False}
        threading.Thread(target=self.try_lower, args=(self.trial,), daemon=True).start()

    def try_lower(self, trial):
        try:
            lower = self.passes_lower(trial["command"]) or "none"
        except (github.Refused, Offline, SignedOut, OSError, ValueError, sandbox.NoSandbox):
            lower = "none"
        self.trial = {**trial, "state": "failed", "lower": lower}

    def passes_lower(self, value):
        """The next level down where this command passes, or "". Without a sandbox first: what fails there, too, has another
        fault, and one more run tells."""
        level = self.settings.sandbox
        if level == "off" or not self.outside.trial(replace(self.settings, sandbox="off"), value)[0]:
            return ""
        return "light" if level == "hidden" and self.outside.trial(replace(self.settings, sandbox="light"), value)[0] else "off"

    def write_check(self, value):
        """The command, in the project's own check.md on the branch that is worked from."""
        owner, path, line = self.outside.owner, f"repos/{self.settings.repo}/contents/{RULES}/check.md", f"Before a merge: `{value}`"
        text, more = f"# The check\n\n{line}\n", {}
        try:
            got = owner.call("GET", path, params={"ref": self.settings.main})
            before = base64.b64decode(got["content"]).decode(errors="replace")
            old = list(re.finditer(places.line_of("Before a merge"), before, re.M | re.I))
            text = f"{before[:old[0].start()]}{line}{before[old[0].end():]}" if len(old) == 1 and old[0]["said"].strip() else ""
            if places.values(text, "Before a merge") != [value]:  # written in a way that one line cannot take the place of
                rest = re.sub(places.line_of("Before a merge"), "", before, flags=re.M | re.I)
                text = f"{line}\n\n{rest.lstrip()}"
            more = {"sha": got["sha"]}
            if text == before:
                return
        except github.Refused as e:
            if e.status != 404:
                raise
        owner.call("PUT", path, {"message": f"Add the check command for {NAME}", "content": base64.b64encode(text.encode()).decode(),
                                 "branch": self.settings.main, **more})

    def set_phone(self, value):
        tool = tailscale_tool()
        if not value:
            if self.settings.phone:
                code, _, complaint = self.outside.run([tool, "serve", "--https=443", "off"])
                if code and "does not exist" not in complaint:
                    raise ValueError(f"Tailscale did not turn it off. {first_line(complaint)}")
                self.program.change(phone=False, phone_login="")
            return
        tail = self.tailscale()
        if not tail or not tail.get("login"):
            raise ValueError("Turn Tailscale on and sign in as yourself first.")
        ours = f"http://127.0.0.1:{self.settings.port}"
        code, out, _ = self.outside.run([tool, "serve", "status", "--json"])
        served = json.loads(out or "{}").get("Web", {}) if code == 0 else {}
        if any(h.get("Proxy") != ours for name, site in served.items() if name.endswith(":443")
               for h in site.get("Handlers", {}).values()):
            raise ValueError("Tailscale already shares something else from this Mac, so it was left as it is.")
        code, _, complaint = self.outside.run([tool, "serve", "--bg", "--https=443", ours])
        if code:
            raise ValueError(f"Tailscale did not turn it on. {first_line(complaint)}")
        self.program.change(phone=True, phone_login=tail["login"])

    def set_start(self, value):
        if self.settings.started:
            return
        self.forget()
        needs = self.state()["needs"]
        if needs:
            raise ValueError(f"First {needs[0]}.")
        self.program.change(started=True, account=self.settings.account or "own")


def usable(branch):
    """Whether git in the lanes takes this branch's name."""
    try:
        return bool(lanes.checked(branch))
    except ValueError:
        return False


def first_line(text):
    return next((line.strip() for line in text.splitlines() if line.strip()), "")
