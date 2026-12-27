import base64
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from pushboat import keychain, sandbox
from pushboat.github import App, Owner, Refused, finish_manifest, manifest, urllib_transport
from pushboat.settings import Settings
from pushboat.shapes import Offline, SignedOut
from tests.fake_github import REPO, FakeGitHub


def folder_for(case):
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    return Path(folder.name)


def script(path, text):
    path.write_text(f"#!/usr/bin/env python3\n{text}")
    path.chmod(0o700)
    return str(path)


def serve(case, handler):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    case.addCleanup(server.server_close)
    case.addCleanup(server.shutdown)
    return f"http://127.0.0.1:{server.server_port}/"


class OwnerThroughGh(unittest.TestCase):
    """A small fake `gh` prints what the real one does with --include."""

    def setUp(self):
        self.folder = folder_for(self)
        self.gh = script(self.folder / "gh", f"""
import json, sys
from pathlib import Path
here = Path({str(self.folder)!r})
(here / "asked.json").write_text(json.dumps([sys.argv[1:], sys.stdin.read()]))
status, out, err = json.loads((here / "reply.json").read_text())
sys.stdout.write(out)
sys.stderr.write(err)
sys.exit(status)
""")
        self.owner = Owner(command=self.gh)

    def reply(self, code, body="", err="", headers="", exit=0):
        out = f"HTTP/2.0 {code} X\r\nContent-Type: application/json\r\n{headers}\r\n{body}" if code else ""
        (self.folder / "reply.json").write_text(json.dumps([exit, out, err]))

    def test_the_body_goes_on_standard_input(self):
        self.reply(201, '{"number": 3}')
        self.assertEqual(self.owner.call("POST", "/repos/a/b/issues", {"title": "secret plan"}), {"number": 3})
        args, stdin = json.loads((self.folder / "asked.json").read_text())
        self.assertIn("repos/a/b/issues", args)
        self.assertNotIn("secret plan", " ".join(args))
        self.assertEqual(json.loads(stdin), {"title": "secret plan"})

    def test_a_sign_in_that_reaches_everything_is_told_from_a_token_for_chosen_repositories(self):
        for scopes, wide in (("X-Oauth-Scopes: gist, read:org, repo\r\n", True), ("X-Oauth-Scopes: public_repo\r\n", True),
                             ("X-Oauth-Scopes: read:org\r\n", False), ("", False)):
            self.reply(200, '{"login": "owner"}', headers=scopes)
            self.assertEqual(self.owner.wide(), wide, scopes)

    def test_a_log_with_colors_in_it_arrives_whole(self):
        """gh 2.108 answers 200 with no body for one, and names the option that it wants."""
        gh = script(self.folder / "gh-colors", """
import sys
sys.stdout.write("HTTP/2.0 200 OK\\r\\n\\r\\n")
if "--allow-escape-sequences" not in sys.argv:
    sys.exit("the response contains terminal escape sequences; pass --allow-escape-sequences to output it anyway")
sys.stdout.write("\\x1b[31mFAIL SortTests\\x1b[0m")
""")
        self.assertIn("FAIL SortTests", Owner(command=gh).send("GET", "repos/a/b/actions/jobs/1/logs", None)[2])

    def test_no_answer_and_server_errors_are_offline(self):
        self.reply(0, err="error connecting to api.github.com", exit=1)
        with self.assertRaises(Offline):
            self.owner.call("GET", "user")
        self.reply(502, "bad gateway", exit=1)
        with self.assertRaises(Offline):
            self.owner.call("GET", "user")
        self.reply(403, '{"message": "You have exceeded a secondary rate limit"}', headers="Retry-After: 60\r\n", exit=1)
        with self.assertRaises(Offline) as caught:
            self.owner.call("GET", "user")
        self.assertTrue(caught.exception.until)

    def test_a_refused_sign_in_is_signed_out_and_another_refusal_is_not(self):
        self.reply(0, err="To get started with GitHub CLI, please run:  gh auth login", exit=4)
        with self.assertRaises(SignedOut):
            self.owner.call("GET", "user")
        self.reply(401, '{"message": "Bad credentials"}', exit=1)
        with self.assertRaises(SignedOut):
            self.owner.call("GET", "user")
        self.reply(403, '{"message": "Must have push access"}', exit=1)
        with self.assertRaises(Refused):
            self.owner.call("GET", "user")


class TheApp(unittest.TestCase):
    def setUp(self):
        self.folder = folder_for(self)
        self.key = self.folder / "app.pem"
        subprocess.run(["/usr/bin/openssl", "genrsa", "-out", str(self.key), "2048"], check=True, capture_output=True)
        self.github = FakeGitHub()
        self.now = time.time()
        self.app = App(Settings(repo=REPO, app={"id": 77}), self.github, key_path=self.key, clock=lambda: self.now)

    def test_it_asks_for_a_token_for_this_repository_and_never_for_workflows(self):
        token = self.app.token()
        self.assertEqual(self.github.tokens[token], {"repositories": ["birdlist"], "permissions":
                         {"contents": "write", "pull_requests": "write", "checks": "read"}})

    def test_its_sign_in_is_signed_with_the_key(self):
        head, claims, signature = self.app.jwt().split(".")
        plain = lambda part: base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
        self.assertEqual(json.loads(plain(claims))["iss"], "77")
        public = self.folder / "public.pem"
        subprocess.run(["/usr/bin/openssl", "rsa", "-in", str(self.key), "-pubout", "-out", str(public)], check=True,
                       capture_output=True)
        (self.folder / "signature").write_bytes(plain(signature))
        checked = subprocess.run(["/usr/bin/openssl", "dgst", "-sha256", "-verify", str(public), "-signature",
                                  str(self.folder / "signature")], input=f"{head}.{claims}".encode(), capture_output=True)
        self.assertEqual(checked.returncode, 0)

    def test_the_token_is_kept_until_shortly_before_it_runs_out(self):
        first = self.app.token()
        self.assertEqual(self.app.token(), first)
        self.now += 3400
        self.assertNotEqual(self.app.token(), first)

    def test_a_token_taken_back_early_is_made_again(self):
        first = self.app.token()
        del self.github.tokens[first]
        self.github.tokens["placeholder"] = {}  # keeps the next token's name new
        self.assertEqual(self.app.call("GET", f"repos/{REPO}")["full_name"], REPO)

    def test_it_cannot_do_what_its_token_does_not_allow(self):
        with self.assertRaises(Refused):
            self.app.call("POST", f"repos/{REPO}/issues", {"title": "x"})

    def test_without_an_app_it_is_signed_out(self):
        with self.assertRaises(SignedOut):
            App(Settings(repo=REPO), self.github, key_path=self.folder / "none").token()

    def test_the_manifest_makes_a_private_app_without_a_webhook_or_workflows(self):
        made = manifest(Settings(repo=REPO), "http://127.0.0.1:4870/back")
        self.assertRegex(made["name"], r"^birdlist-[0-9a-f]{4}-builder$")
        self.assertFalse(made["public"])
        self.assertNotIn("hook_attributes", made)
        self.assertNotIn("workflows", made["default_permissions"])

    def test_two_people_with_the_same_project_name_ask_for_two_names(self):
        names = [manifest(Settings(repo=f"{owner}/{'practice' * 8}"), "http://127.0.0.1:4870/back")["name"] for owner in ("larkspur", "wren")]
        self.assertNotEqual(*names)
        self.assertEqual({len(name) for name in names}, {34})  # the most that GitHub takes

    def test_githubs_code_becomes_the_apps_id_slug_and_key(self):
        github = lambda *args: (201, {}, json.dumps({"id": 1, "slug": "s", "pem": "k"}))
        self.assertEqual(finish_manifest("abc123", github), {"id": 1, "slug": "s", "key": "k"})
        with self.assertRaises(ValueError):
            finish_manifest("../../user", github)

    def test_a_server_that_is_down_or_gone_is_offline(self):
        class Down(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(503)
                self.end_headers()

            def log_message(self, *args):
                pass
        for base in (serve(self, Down), "http://127.0.0.1:1/"):
            with self.assertRaises(Offline):
                App(Settings(repo=REPO, token_command="/bin/echo t"), urllib_transport(base)).call("GET", "user")


class Pushing(unittest.TestCase):
    def test_git_pushes_with_the_apps_token_and_no_agent_can_read_it_meanwhile(self):
        folder = folder_for(self)
        home, lane = folder / "Pushboat", folder / "lane"
        lane.mkdir()
        patch = mock.patch.dict(os.environ, {"PUSHBOAT_HOME": str(home)})
        patch.start()
        self.addCleanup(patch.stop)
        seen, arguments, read = [], [], []
        # what an agent at Light can find out: the words and the environment of every program, and that file
        code = ("import ctypes, sys\nfor pid in sys.argv[2:]:\n    size = ctypes.c_size_t(1 << 20)\n    found = ctypes.create_string_buffer(size.value)\n"
                "    name = (ctypes.c_int * 3)(1, 49, int(pid))\n    if not ctypes.CDLL(None).sysctl(name, 3, found, ctypes.byref(size), None, 0):\n"
                "        sys.stdout.buffer.write(found.raw[:size.value])\n"
                "try:\n    print(open(sys.argv[1]).read())\nexcept OSError as e:\n    print('closed', e)\n")
        looks = sandbox.line(sandbox.Box(lane, level="light", port=9), [sys.executable, "-I", "-c", code, str(home / "git-sign-in")])
        control = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], env={"A_STAND_IN": "seen-by-an-agent"})
        self.addCleanup(control.wait)
        self.addCleanup(control.kill)
        remote = folder / "remote" / "larkspur" / "birdlist.git"
        plain = {"PATH": os.environ["PATH"], "HOME": str(folder), "GIT_CONFIG_NOSYSTEM": "1"}
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True, env=plain)
        subprocess.run(["git", "-C", str(remote), "config", "http.receivepack", "true"], check=True, env=plain)
        work = folder / "work"
        subprocess.run(["git", "init", "-q", str(work)], check=True, env=plain)
        subprocess.run(["git", "-C", str(work), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty",
                        "-m", "one"], check=True, env=plain)
        token = f"ghs_{secrets.token_hex(16)}"  # new each time, so no other program's arguments can hold it
        command = script(folder / "token", f"print({token!r})\n")
        app = App(Settings(repo=REPO, token_command=command))
        secret = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        expected = f"Basic {secret}"

        class Git(BaseHTTPRequestHandler):
            def run_backend(self):
                if self.headers["Authorization"] != expected:
                    self.send_response(401)
                    self.end_headers()
                    return
                seen.append(self.command)
                arguments.append(subprocess.run(["ps", "-axww", "-o", "command="], capture_output=True, text=True).stdout)
                pids = subprocess.run(["ps", "-axo", "pid="], capture_output=True, text=True).stdout.split()
                read.append(subprocess.run([*looks, *pids], capture_output=True, text=True, errors="replace").stdout)
                path, _, query = self.path.partition("?")
                env = {**plain, "GIT_PROJECT_ROOT": str(folder / "remote"), "GIT_HTTP_EXPORT_ALL": "1", "PATH_INFO": path,
                       "QUERY_STRING": query, "REQUEST_METHOD": self.command, "CONTENT_TYPE": self.headers["Content-Type"] or "",
                       "CONTENT_LENGTH": self.headers["Content-Length"] or "",
                       "HTTP_CONTENT_ENCODING": self.headers["Content-Encoding"] or ""}
                body = self.rfile.read(int(self.headers["Content-Length"] or 0))
                out = subprocess.run(["git", "http-backend"], input=body, env=env, capture_output=True).stdout
                head, _, rest = out.partition(b"\r\n\r\n")
                self.send_response(200)
                for line in head.decode().splitlines():
                    if not line.startswith("Status:"):
                        self.send_header(*line.split(": ", 1))
                self.end_headers()
                self.wfile.write(rest)

            do_GET = do_POST = run_backend

            def log_message(self, *args):
                pass

        app.git_url = serve(self, Git)
        push = ["git", "-C", str(work), "push", app.push_url, "HEAD:refs/heads/pushboat/7"]
        with app.push_env(plain) as env:
            self.assertEqual([p.stat().st_mode & 0o777 for p in home.iterdir()], [0o600])
            out = subprocess.run(push, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(list(home.iterdir()), [])
        found = "".join(read)
        self.assertTrue("A_STAND_IN=seen-by-an-agent" in found and "GIT_CONFIG_COUNT=" in found, "it could read the environment of others")
        self.assertIn("closed [Errno 1]", found)
        self.assertFalse(token in found or secret in found, "an agent could read the token")
        self.assertIn("POST", seen)
        said = "".join(arguments) + " ".join(push)
        self.assertIn("git -C", "".join(arguments), "the running push was seen")
        self.assertFalse(token in said or secret in said, "the token is in an argument list")
        refused = subprocess.run(push, env={**plain, "GIT_TERMINAL_PROMPT": "0"}, capture_output=True, timeout=60)
        self.assertNotEqual(refused.returncode, 0)
        files = [p for p in folder.rglob("*") if p.is_file()]
        self.assertEqual([p.name for p in files if token.encode() in p.read_bytes()], ["token"])


class TheKeychain(unittest.TestCase):
    """A fake `security` that keeps one file and reads commands from standard input under -i, as the real one does."""

    def setUp(self):
        folder = folder_for(self)
        self.asked = folder / "asked"
        tool = script(folder / "security", f"""
import json, shlex, sys
from pathlib import Path
store, asked = Path({str(folder / "store")!r}), Path({str(self.asked)!r})
args = sys.argv[1:]
with asked.open("a") as f:
    f.write(" ".join(args) + "\\n")
if args == ["-i"]:
    args = shlex.split(sys.stdin.read())
kept = json.loads(store.read_text()) if store.exists() else {{}}
value = lambda flag: args[args.index(flag) + 1]
name = value("-s") + "/" + value("-a")
if args[0] == "add-generic-password":
    kept[name] = bytes.fromhex(value("-X")).decode()
elif name not in kept:
    sys.exit(44)
elif args[0] == "find-generic-password":
    print(kept[name])
else:
    del kept[name]
store.write_text(json.dumps(kept))
""")
        patched = mock.patch.object(keychain, "TOOL", tool)
        patched.start()
        self.addCleanup(patched.stop)

    def test_a_secret_is_put_read_and_dropped_without_being_an_argument(self):
        self.assertEqual(keychain.get("linear-key"), "")
        keychain.put("linear-key", "lin_api_Se\"cr'et\\")
        self.assertEqual(keychain.get("linear-key"), "lin_api_Se\"cr'et\\")
        self.assertNotIn("lin_api", self.asked.read_text())
        keychain.drop("linear-key")
        keychain.drop("linear-key")
        self.assertEqual(keychain.get("linear-key"), "")

    def test_what_could_be_a_second_command_is_refused_without_repeating_it(self):
        for name, secret in (("a b", "x"), ("a", "x y"), ("a", "x\ndelete-keychain")):
            with self.assertRaises(ValueError) as caught:
                keychain.put(name, secret)
            self.assertNotIn(secret, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
