import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from pushboat import agent, lanes, sandbox
from pushboat import program as programs
from pushboat import settings as places
from pushboat import setup as setups
from pushboat.fakes import situations
from pushboat.github import App, Owner
from pushboat.settings import Settings
from pushboat.shapes import SignedOut
from pushboat.setup import WIDE, XCODE_OPTIONS, Outside, check_command, for_sandbox, github_repo
from tests.fake_github import REPO, FakeGitHub
from tests.fake_linear import KEY, FakeLinear

TOKEN = "sk-ant-oat01-stand-in-not-a-token"
OPTIONS = " ".join(XCODE_OPTIONS)


class GitHub(FakeGitHub):
    """The shared fake, with the few reads only setup makes."""

    def route(self, who, method, path, query, body):
        if method == "GET" and path == "user":
            return 200, {"login": "larkspur"}
        if method == "GET" and path == "user/repos":
            return 200, [{"full_name": name, "owner": {"login": name.split("/")[0]}, "archived": name.endswith("old"),
                          "permissions": {"push": not name.endswith("readonly")}}
                         for name in (REPO, "larkspur/website", "sam/fieldnotes", "sam/readonly", "larkspur/old")]
        status, found = 200, None
        if method == "GET" and path == f"repos/{self.repo}/labels":
            return 200, [{"name": name} for name in sorted(self.data.labels)]
        if method == "GET" and path == f"repos/{self.repo}/contents":
            files = self.data.branches.get(query.get("ref"), self.data.files)
            return 200, [{"name": name} for name in sorted({p.split("/")[0] for p in files})]
        if method == "GET" and path == f"repos/{self.repo}/git/trees/main":
            return 200, {"tree": [{"path": p} for p in sorted(self.data.files)]}
        status, found = super().route(who, method, path, query, body)
        if path == f"repos/{self.repo}" and method == "GET":
            found = {**found, "default_branch": "main", "owner": {"type": "User"}}
        return status, found

    def changes(self):
        return [(method, path) for _, method, path, _ in self.asked if method != "GET" and path != "graphql"]


class Linear(FakeLinear):
    def Teams(self, query, variables):
        return {"teams": {"nodes": [{"key": self.team, "name": "Birds"}]}}


class Keys(dict):
    def put(self, name, secret):
        self[name] = secret

    def get(self, name):
        return dict.get(self, name, "")

    def drop(self, name):
        self.pop(name, None)


class Mac:
    """This Mac's programs, as setup calls them."""

    def __init__(self):
        self.ran, self.serving = [], {}
        self.tail = {"BackendState": "Running", "Self": {"DNSName": "mini.tail0000.ts.net.", "UserID": 5},
                     "User": {"5": {"LoginName": "owner@example.com"}}}

    def __call__(self, args, timeout=30):
        self.ran.append(args)
        name, rest = Path(args[0]).name.lower(), args[1:]
        if name == "git":
            return 0, f"git@github.com:{REPO}.git\n", ""
        if name == "tailscale" and rest[0] == "status":
            return 0, json.dumps(self.tail), ""
        if name == "tailscale" and rest[:2] == ["serve", "status"]:
            return 0, json.dumps(self.serving), ""
        if name == "tailscale" and rest[-1] == "off":
            self.serving = {}
            return 0, "", ""
        if name == "tailscale":
            self.serving = {"Web": {"mini.tail0000.ts.net:443": {"Handlers": {"/": {"Proxy": rest[-1]}}}}}
            return 0, "", ""
        return 0, "", ""


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name) / "home"
        patch = mock.patch.dict(os.environ, {"PUSHBOAT_HOME": str(self.home),
                                             "PUSHBOAT_LANES": str(Path(folder.name) / "lanes")})
        patch.start()
        self.addCleanup(patch.stop)
        for name in agent.MODEL_SIGN_IN:
            os.environ.pop(name, None)
        self.github, self.mac, self.keys, self.linear = GitHub(), Mac(), Keys({agent.CLAUDE_TOKEN: TOKEN}), Linear()
        self.github.data.files = {"package.json": '{"scripts": {"test": "node --test"}}', "AGENTS.md": "Be kind."}
        self.outside = Outside(owner=Owner(self.github), transport=self.github, linear=self.linear, keys=self.keys, run=self.mac,
                               signed_in=lambda: True, trial=self.try_at)
        self.trial, self.tried = lambda command: (True, "3 passed"), []
        self.program = programs.Program(self.home, make_world=mock.Mock(side_effect=AssertionError("no world in setup")),
                                        outside=self.outside)
        self.addCleanup(self.program.book.db.close)

    def try_at(self, settings, command):
        """What `trial` says of the command, at the level it is given or at any."""
        self.tried.append(settings.sandbox)
        answer = self.trial(command)
        return answer[settings.sandbox] if isinstance(answer, dict) else answer

    def press(self, **answer):
        self.program.do({"setup": answer}, "you")
        return self.program.setup()

    def button(self, head):
        return next((c for c in self.program.setup()["checks"] if c["head"] == head), None)

    def try_command(self, command):
        """Presses Test it and waits for the answer."""
        self.press(test=command)
        for _ in range(500):
            if self.program.guide.trial["state"] != "running":
                break
            time.sleep(0.01)
        return self.program.setup()["test"]

    def try_lower(self):
        """Says yes to one more run with less around it, and waits for the answer."""
        self.press(lower=True)
        for _ in range(500):
            if self.program.guide.trial["state"] != "running":
                break
            time.sleep(0.01)
        return self.program.guide.trial

    def make_identity(self):
        form = self.button("Create the name")["form"]
        state = form["post"].split("state=")[1]
        self.program.identity_back("good-code", state)
        real_key = self.home / "app.pem"
        subprocess.run(["/usr/bin/openssl", "genrsa", "-out", str(real_key), "2048"], check=True, capture_output=True)
        return state


class NothingInstalled(Case):
    def github_line(self, *tools):
        self.outside.owner = Owner()  # the real one, on a Mac with only these tools
        with mock.patch("shutil.which", lambda name, *a, **k: f"/opt/{name}" if name in tools else None), \
                mock.patch.object(Owner, "send", side_effect=SignedOut("no sign-in")):
            return self.button("GitHub")

    def test_a_mac_without_githubs_tool_gets_the_command_that_installs_it(self):
        line = self.github_line("brew")
        self.assertEqual(line["copy"], "brew install gh")
        self.assertIn("not on this Mac", line["text"])

    def test_a_mac_without_homebrew_is_sent_to_the_tools_own_page(self):
        line = self.github_line()
        self.assertNotIn("copy", line)
        self.assertIn("cli.github.com", line["text"])

    def signing_in(self, script):
        """Presses Sign in. A shell script stands in for gh, and gh is signed in once the script is there and has ended well."""
        self.outside.owner = Owner(self.github)
        signed, call = self.folder_of("signed"), self.outside.owner.call
        self.outside.owner.call = lambda method, path, *a, **k: call(method, path, *a, **k) if signed.exists() else (_ for _ in ()).throw(SignedOut("no"))
        self.outside.begin = lambda args: self.began.append(args) or setups.begin_(["/bin/sh", "-c", script.replace("SIGNED", str(signed))])
        self.began = []
        self.program.guide.kept.clear()
        self.press(sign_in=True)

    def folder_of(self, name):
        return Path(self.home) / name

    def until(self, head, wanted):
        for _ in range(500):
            if wanted(line := self.button(head)):
                return line
            time.sleep(0.01)
        self.fail(f"it stayed at: {line}")

    def test_the_sign_in_shows_the_code_and_goes_on_by_itself(self):
        go = self.folder_of("go")
        self.signing_in(f"echo '! One-time code (AB12-CD34) copied'; while [ ! -e '{go}' ]; do sleep 0.02; done; touch SIGNED")
        line = self.until("GitHub", lambda c: c.get("code") == "AB12-CD34")
        self.assertEqual((line["fix"], line["link"]), ("Open GitHub", "https://github.com/login/device"))
        self.press(sign_in=True)  # a second press does not start a second one
        self.assertEqual([list(a) for a in self.began], [list(setups.SIGN_IN)])
        go.touch()
        self.assertIn("You are", self.until("GitHub", lambda c: c["k"] == "yes")["text"])

    def test_a_sign_in_that_fails_says_why_and_can_be_tried_again(self):
        self.signing_in("echo 'the code has expired'; exit 1")
        line = self.until("GitHub", lambda c: c["fix"] == "Try again")
        self.assertIn("the code has expired", line["text"])
        self.assertEqual(line["do"], {"setup": {"sign_in": True}})

    def test_claude_code_is_installed_with_one_press(self):
        ran, there = [], []
        self.outside.signed_in = lambda: False if there else None
        def run(args, timeout=30):
            ran.append(args)
            there.append(1)
            return 0, "", ""
        self.outside.run = run
        self.program.guide.kept.clear()
        self.assertEqual(self.button("Claude Code")["fix"], "Install it")
        ran.clear()
        self.press(get_claude=True)
        line = self.until("Claude Code", lambda c: c.get("copy") == "claude")
        self.assertIn("sign in", line["text"])
        self.assertIn(["/bin/bash", "-o", "pipefail", "-c", setups.INSTALL], ran)

    def test_an_install_that_fails_gives_the_command(self):
        self.outside.signed_in = lambda: None
        self.outside.run = lambda args, timeout=30: (1, "", "curl: (6) Could not resolve host")
        self.program.guide.kept.clear()
        self.press(get_claude=True)
        line = self.until("Claude Code", lambda c: "not installed" in c["text"])
        self.assertIn("Could not resolve host", line["text"])
        self.assertEqual(line["copy"], setups.INSTALL)

    def test_a_check_that_needs_a_missing_tool_says_so(self):
        def copied(args, timeout=30):
            Path(args[4]).mkdir()
            return 0, "", ""
        with mock.patch.object(setups, "command", copied):
            self.assertIn("Install it", setups.try_out(Settings(repo=REPO), "no-such-tool-here test")[1])
            self.assertNotIn("Install it", setups.try_out(Settings(repo=REPO), "echo 1 failed; exit 1")[1])
            said = setups.try_out(Settings(repo=REPO), "for n in $(seq 200); do echo line $n; done; exit 1")[1]
            self.assertTrue(said.startswith("line ") and said.endswith("line 200") and len(said) <= 600, said)  # whole lines


class WhatAgentsCanUse(Case):
    def test_a_new_install_hides_the_files_and_asks_for_claudes_own_token(self):
        self.keys.clear()
        page = self.press(repo=REPO)
        self.assertEqual(page["sandbox"], {"level": "hidden", "read": [], "apple": False, "watch": False, "token": "missing"})
        self.assertEqual(page["steps"][0], {"id": "in", "need": "give Claude a token of its own"})
        line = self.button("Claude Code")
        self.assertEqual((line["k"], line["copy"], line["token"]), ("warn", "claude setup-token", True))
        self.assertIn("Keychain", line["text"])
        for wrong in ("claude setup-token", "sk-ant-api03-a-key-of-another-kind", ""):
            with self.assertRaisesRegex(ValueError, "not the token"):
                self.press(claude_token=wrong)
        self.assertEqual(self.keys, {})
        page = self.press(claude_token=f" {TOKEN[:20]}\n {TOKEN[20:]}\n")  # as a narrow Terminal breaks it
        self.assertEqual(self.keys, {agent.CLAUDE_TOKEN: TOKEN})
        self.assertEqual((page["sandbox"]["token"], page["steps"][0]["need"], self.button("Claude Code")["k"]), ("saved", "", "yes"))
        self.assertNotIn(TOKEN, json.dumps([page, self.program.state()]))
        for file in filter(Path.is_file, self.home.rglob("*")):
            self.assertNotIn(TOKEN.encode(), file.read_bytes(), file)

    def test_no_token_is_asked_for_with_an_api_key_or_without_the_sandbox(self):
        self.keys.clear()
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "stand-in"}):
            self.assertEqual((self.program.setup()["sandbox"]["token"], self.button("Claude Code")["k"]), ("key", "yes"))
        self.assertEqual(self.button("Claude Code")["k"], "warn")
        self.press(sandbox="off")
        self.assertEqual((self.button("Claude Code")["k"], self.program.setup()["steps"][0]["need"]), ("yes", ""))
        with self.assertRaisesRegex(ValueError, "token of its own first"):
            self.press(sandbox="hidden")
        self.assertEqual(places.load().sandbox, "off")

    def test_a_command_that_passes_only_lower_down_offers_that_level_and_does_not_take_it(self):
        self.press(repo=REPO)
        for light, tried in ((True, "light"), (False, "off")):
            self.press(sandbox="hidden")
            self.tried.clear()
            self.trial = lambda command: {"hidden": (False, "cannot read ~/fixtures"), "light": (light, "x"), "off": (True, "3 passed")}
            trial = self.try_command("make test")["trial"]
            self.assertEqual((trial["state"], trial["ask"], trial["lower"], self.tried), ("failed", True, "", ["hidden"]))  # and no further unasked
            trial = self.try_lower()
            self.assertEqual((trial["state"], trial["ask"], trial["lower"], trial["text"]), ("failed", False, tried, "cannot read ~/fixtures"))
            self.assertEqual((self.tried, places.load().sandbox), (["hidden", "off", "light"], "hidden"))
            self.assertNotIn(".pushboat/check.md", self.github.data.files)
            page = self.press(sandbox=tried)
            self.assertEqual((places.load().sandbox, page["test"]["how"], page["test"]["trial"]["state"]), (tried, "written", "passed"))
            self.assertIn("make test", self.github.data.files.pop(".pushboat/check.md"))

    def test_a_result_is_not_shown_for_another_level_than_its_own(self):
        self.press(repo=REPO)
        self.try_command("make test")
        self.assertEqual(self.press(sandbox="hidden")["test"]["trial"]["state"], "passed")
        self.assertIsNone(self.press(sandbox="light")["test"]["trial"])

    def test_a_command_that_fails_everywhere_is_not_blamed_on_the_sandbox(self):
        self.press(repo=REPO)
        self.trial = lambda command: (False, "1 failed")
        self.try_command("make test")
        self.assertEqual((self.try_lower()["lower"], self.tried), ("none", ["hidden", "off"]))
        with self.assertRaisesRegex(ValueError, "Test the command first"):  # one yes is for one time
            self.press(lower=True)
        self.press(sandbox="off")
        self.tried.clear()
        self.assertFalse(self.try_command("make test")["trial"]["ask"])
        self.assertEqual(self.tried, ["off"])

    def test_the_trial_is_held_by_the_level_that_was_chosen(self):
        private = self.home / "private.txt"
        private.write_text("a private line")
        def copied(args, timeout=30):
            Path(args[4]).mkdir()
            return 0, "", ""
        with mock.patch.object(setups, "command", copied), mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            for level, passes in (("hidden", False), ("light", False), ("off", True)):  # Pushboat's own folder, which both close
                passed, said = setups.try_out(Settings(repo=REPO, sandbox=level), f"echo out; cat '{private}'; code=$?; echo end >&2; exit $code")
                self.assertEqual((passed, said.startswith("out\n"), said.endswith("end"), "a private line" in said), (passes, True, True, passes), said)
            with mock.patch.object(sandbox, "ready", side_effect=sandbox.NoSandbox("macOS did not start a sandbox")):
                self.program.change(repo=REPO)
                self.outside.trial = setups.try_out
                self.assertIn("macOS did not start", self.try_command("true")["trial"]["text"])
        self.assertEqual([p.name for p in places.lanes_home().glob("trial-*")], [])

    def test_another_project_starts_with_files_hidden_no_extra_folder_and_no_lane_of_the_last(self):
        self.program.change(started=True, repo="larkspur/website", sandbox="light", sandbox_chosen=True, also_read=["/opt/tools"])
        old = lanes.folder(1)
        old.mkdir(parents=True)
        self.press(repo=REPO)
        mine = places.load()
        self.assertEqual((mine.repo, mine.sandbox, mine.also_read, old.exists()), (REPO, "hidden", [], False))
        card = next(q for q in self.program.state()["questions"] if q["id"] == "closed")
        self.assertEqual((card["head"], card["text"]), ("You changed the project.", "Agents have Files hidden again, and can read no other folder."))
        self.program.do(card["buttons"][-1]["do"], "phone")
        self.assertEqual([q["id"] for q in self.program.state()["questions"] if q["id"] == "closed"], [])

    def test_a_change_of_project_pauses_when_linear_would_bring_the_last_ones_issues(self):
        for tracker, paused in (("github", False), ("linear", True)):
            (self.home / "HOLD").unlink(missing_ok=True)
            self.program.change(started=True, repo="larkspur/website", tracker=tracker, linear={"team": "BIR"})
            self.press(repo=REPO)
            found = self.program.state()
            self.assertEqual((found["paused"], (self.home / "HOLD").exists()), (paused, paused), tracker)
            said = [q["text"] for q in found["questions"] if q["id"] == "closed"]
            self.assertEqual(any("same team in Linear" in text for text in said), paused, tracker)

    def test_a_project_is_not_left_while_the_disk_with_its_lanes_is_away(self):
        self.program.change(repo="larkspur/website")
        with mock.patch.object(places, "lanes_away", return_value=True), self.assertRaisesRegex(ValueError, "Connect the disk"):
            self.press(repo=REPO)
        self.assertEqual(places.load().repo, "larkspur/website")

    def test_a_change_of_project_waits_for_the_sweep_under_way(self):
        self.program.change(repo="larkspur/website")
        with self.program.sweeping, mock.patch.object(programs, "LOOK", 0.05), self.assertRaisesRegex(ValueError, "busy"):
            self.press(repo=REPO)
        self.assertEqual(places.load().repo, "larkspur/website")
        self.assertEqual(self.press(repo=REPO)["repo"], REPO)

    def test_a_project_for_apple_devices_gets_its_kit_and_no_other_does(self):
        self.assertEqual(self.press(repo=REPO)["sandbox"]["apple"], False)
        for file in ("Package.swift", "ios/Birds.xcodeproj/project.pbxproj", "Birds.xcworkspace/contents.xcworkspacedata"):
            self.program.change(repo="larkspur/website")
            self.github.data.files = {"README.md": "Birds", file: ""}
            self.assertEqual((self.press(repo=REPO)["sandbox"]["apple"], places.load().kits), (True, ["apple"]), file)
        self.press(apple=False)
        self.assertEqual(self.press(sandbox="light")["sandbox"]["apple"], False)
        self.press(sandbox="off")
        self.assertEqual(self.press(sandbox="hidden")["sandbox"]["apple"], True)  # who chooses it for the first time

    def test_each_kit_is_turned_on_and_off_without_the_other(self):
        self.press(repo=REPO)
        for change, kits in (({"watch": True}, ["watch"]), ({"apple": True}, ["watch", "apple"]), ({"watch": True}, ["watch", "apple"]),
                             ({"watch": False}, ["apple"]), ({"apple": False}, [])):
            page = self.press(**change)["sandbox"]
            self.assertEqual((places.load().kits, page["apple"], page["watch"]), (kits, "apple" in kits, "watch" in kits), change)

    def test_a_command_that_starts_a_sandbox_of_its_own_is_corrected_before_it_is_tried(self):
        self.github.data.files = {"Package.swift": ""}
        found = self.press(repo=REPO)["test"]
        self.assertEqual((found["command"], found["corrected"]), ("swift test --disable-sandbox", True))
        trial = self.try_command("swift test")["trial"]
        self.assertEqual((trial["state"], trial["better"], self.tried), ("options", "swift test --disable-sandbox", []))
        self.github.data.files[".pushboat/check.md"] = "Before a merge: `swift test`\n"
        self.program.guide.forget()
        found = self.program.setup()["test"]
        self.assertEqual((found["command"], found["better"]), ("swift test", "swift test --disable-sandbox"))
        self.press(sandbox="off")
        self.assertEqual(self.program.setup()["test"]["better"], "")

    def test_the_options_go_where_the_tool_reads_them_and_only_once(self):
        for command, better in (("swift build && swift test --parallel", "swift build --disable-sandbox && swift test --disable-sandbox --parallel"),
                                ("cd app && xcodebuild test -scheme Birds | tee log", f"cd app && xcodebuild {OPTIONS} test -scheme Birds | tee log"),
                                # one that had the first two, from an older Pushboat, gets only the third
                                (f"xcodebuild {' '.join(XCODE_OPTIONS[:2])} test", f"xcodebuild {XCODE_OPTIONS[2]} {' '.join(XCODE_OPTIONS[:2])} test"),
                                ("xcodebuild build && xcodebuild test", f"xcodebuild {OPTIONS} build && xcodebuild {OPTIONS} test")):
            self.assertEqual((for_sandbox(command), for_sandbox(better)), (better, better))
        for command in ("npm test", "make swift-test", "./xcodebuild.sh", "swift run birds", "my-xcodebuild test", "swift test.swift"):
            self.assertEqual(for_sandbox(command), command)

    def test_folders_are_added_and_removed_and_each_refusal_is_said(self):
        owner = self.home.parent / "owner"
        (owner / "shared").mkdir(parents=True)
        (owner / ".config/gh").mkdir(parents=True)
        with mock.patch.dict(os.environ, {"HOME": str(owner)}):
            for wrong, words in (("shared", "written in full"), ("~", "never opened"), ("~/nowhere", "nothing at ~/nowhere"),
                                 ("~/.config/gh", "stays closed"), (str(places.lanes_home()), "nothing at|stays closed")):
                with self.assertRaisesRegex(ValueError, words):
                    self.press(folder=wrong)
            self.press(folder=" ~/shared ")
            self.assertEqual(self.press(folder="~/shared")["sandbox"]["read"], ["~/shared"])
            self.assertEqual(self.press(close="~/shared")["sandbox"]["read"], [])


class HowLongItTakes(Case):
    """Each question to GitHub takes a third of a second, so what matters is how many wait for one another."""

    def test_questions_that_do_not_need_each_other_are_asked_at_the_same_time(self):
        self.press(repo=REPO)
        self.program.guide.forget()
        together, answer = threading.Barrier(4), self.github.route

        def slow(who, method, path, query, body):
            if path in ("user", f"repos/{REPO}/labels", f"repos/{REPO}/contents", f"repos/{REPO}/contents/.pushboat"):
                together.wait(5)  # breaks unless all four are waiting for an answer at once
            return answer(who, method, path, query, body)
        self.program.guide.wide = lambda: None  # it asks for `user` too
        with mock.patch.object(self.github, "route", slow):
            self.assertEqual(self.program.setup()["repo"], REPO)
        self.assertFalse(together.broken)

    def test_a_button_asks_again_only_about_what_it_changed(self):
        self.press(repo=REPO)
        asked = self.github.asked
        asked.clear()
        self.assertEqual(self.try_command("npm test")["how"], "written")
        self.assertEqual({path.split("?")[0] for _, _, path, _ in asked if "/contents" not in path and "/rules/" not in path}, set())
        asked.clear()
        self.press(prepare=True)
        self.assertEqual([path for _, _, path, _ in asked if "collaborators" in path or path == "user"], [])
        asked.clear()
        self.press(merge="protected")
        self.assertEqual(asked, [])

    def test_an_answer_asked_for_before_a_press_is_not_kept_after_it(self):
        guide = self.program.guide
        self.assertEqual(guide.reading("project", 60, lambda: guide.forget("project") or "old"), "old")
        self.assertEqual(guide.reading("project", 60, lambda: "new"), "new")
        self.assertEqual(guide.reading("project", 60, lambda: "newer"), "new")

    def test_a_sign_in_that_was_missing_is_looked_for_again_soon(self):
        now, found = [0], [""]
        guide = self.program.guide
        guide.clock = lambda: now[0]
        self.assertEqual(guide.reading("login", 300, lambda: found[0], ""), "")
        found[0], now[0] = "owner", 11
        self.assertEqual(guide.reading("login", 300, lambda: found[0], ""), "owner")
        self.assertIs(guide.reading("claude", 300, lambda: False), False)
        now[0] += 11
        self.assertIs(guide.reading("claude", 300, lambda: True), True)
        found[0], now[0] = "", 200
        self.assertEqual(guide.reading("login", 300, lambda: found[0], ""), "owner")


class TheWholeWay(Case):
    def test_from_the_folder_it_started_in_to_start_with_nothing_on_github_changed_before_its_button(self):
        places.write_private(self.home / "folder", "/somewhere\n")
        page = self.program.setup()
        self.assertEqual((page["repo"], page["repos"]), (REPO, [REPO, "larkspur/website", "sam/fieldnotes"]))
        self.assertEqual(page["shared"], ["sam/fieldnotes"])
        self.assertEqual(page["needs"], ["create the agents’ name", "choose how a change is tested", "add the ready label"])
        self.assertEqual([s["id"] for s in page["steps"] if s["need"]], ["agents", "tests", "issues"])
        self.assertEqual((page["test"]["how"], page["test"]["command"]), ("found", "npm test"))
        with self.assertRaisesRegex(ValueError, "First create the agents’ name"):
            self.press(start=True)
        self.assertEqual(self.github.changes(), [])

        self.make_identity()
        self.assertEqual(self.program.settings.app["slug"], "birdlist-builder")
        self.assertEqual(self.program.setup()["needs"], ["choose how a change is tested", "add the ready label"])
        self.press(prepare=True)
        self.press(prepare=True)
        self.try_command("npm test")
        self.assertEqual(self.try_command("npm test")["how"], "written")
        self.assertIn("Before a merge: `npm test`", self.github.data.files[".pushboat/check.md"])
        self.assertIn(".github/ISSUE_TEMPLATE/ticket.yml", self.github.data.files)
        page = self.press(start=True)
        self.assertEqual((page["needs"], page["started"], places.load().started, places.load().account), ([], True, True, "own"))
        self.assertTrue(self.press(start=True)["started"])

    def test_create_it_posts_a_form_to_github_and_the_answer_is_taken_once(self):
        self.press(repo=REPO)
        form = self.button("Create the name")["form"]
        self.assertTrue(form["post"].startswith("https://github.com/settings/apps/new?state="))
        self.assertIn("/setup/github", json.loads(form["fields"]["manifest"])["redirect_url"])
        with self.assertRaisesRegex(ValueError, "not for this setup"):
            self.program.identity_back("good-code", "someone-else")
        state = self.make_identity()
        self.program.identity_back("good-code", state)  # the browser loads it again
        self.assertEqual((self.home / "app.pem").stat().st_mode & 0o077, 0)

    def test_an_identity_not_yet_installed_has_an_install_button(self):
        self.press(repo=REPO)
        self.make_identity()
        with mock.patch.object(App, "installation", side_effect=ValueError("404")):
            self.assertEqual(self.button("Allow it to use your repository")["do"], {"setup": {"install": True}})
            self.press(install=True)
        self.assertIn(["/usr/bin/open", "https://github.com/apps/birdlist-builder/installations/new"], self.mac.ran)


class TheShape(Case):
    def test_the_page_is_given_the_same_fields_the_demo_gives_it(self):
        self.press(repo=REPO)
        real, made_up = self.program.setup(), situations.setup_state()
        self.assertEqual(set(real), set(made_up))
        for part in ("test", "sandbox"):
            self.assertEqual(set(real[part]), set(made_up[part]))
        for row in real["checks"]:
            self.assertLessEqual({"k", "w", "head", "text", "fix", "main"}, set(row))
            self.assertLessEqual(len({"do", "copy", "form"} & set(row)), 1)


class Choices(Case):
    def test_add_them_also_makes_the_report_label(self):
        self.press(repo=REPO)
        self.press(prepare=True)
        self.assertIn("report", self.github.data.labels)

    def test_a_repository_with_the_other_labels_is_not_told_the_report_label_is_missing(self):
        self.press(repo=REPO)
        self.press(prepare=True)
        self.github.data.labels.discard("report")
        self.program.guide.forget()
        self.assertEqual(self.button("The ready label and an issue form")["k"], "yes")
        self.assertNotIn("add the ready label", self.program.setup()["needs"])

    def test_a_repository_not_on_the_list_and_an_unknown_answer_are_refused(self):
        for answer in [{"repo": "someone/else"}, {"account": "root"}, {"open": "keychain"}, {"lanes": 40}, {"lanes": "3"},
                       {"merge": "always"}, {"tracker": "jira"}, {"run": "ls"}, {"lanes": 2, "merge": "ask"}]:
            with self.assertRaises(ValueError, msg=answer):
                self.press(**answer)
        self.assertEqual(places.load(), Settings(sandbox="hidden", sandbox_chosen=True))

    def test_a_public_repository_warns_and_never_merges_by_itself(self):
        self.press(merge="auto")
        self.github.data.private = False
        page = self.press(repo=REPO)
        self.assertEqual((page["public"], page["merge"]), (True, "ask"))
        self.assertIn("write access", page["ready"]["warning"])
        with self.assertRaises(ValueError):
            self.press(merge="auto")

    def test_users_and_groups_opens_for_a_separate_account(self):
        self.press(account="separate")
        self.press(open="users")
        self.assertIn(["/usr/bin/open", "x-apple.systempreferences:com.apple.Users-Groups-Settings.extension"], self.mac.ran)

    def test_the_linear_key_goes_to_the_keychain_and_never_back_to_the_page(self):
        self.press(tracker="linear")
        with self.assertRaisesRegex(ValueError, "Linear does not know that key"):
            self.press(linear_key="lin_api_wrong")
        self.assertEqual(list(self.keys), [agent.CLAUDE_TOKEN])
        page = self.press(linear_key=KEY)
        self.assertEqual(page["linear"]["saved"], True)
        self.assertNotIn(KEY, json.dumps(page) + (self.home / "settings.json").read_text())
        self.assertEqual(self.program.settings.linear, {"team": "BIR"})
        self.press(prepare=True)
        self.assertEqual(self.program.settings.linear["ready"], "Ready")
        self.assertIn("needs-you", self.linear.labels.values())
        self.assertNotIn("prepare Linear", self.program.setup()["needs"])
        with self.assertRaisesRegex(ValueError, "does not know"):
            self.press(linear_key="lin_api_wrong")
        self.assertEqual(self.keys["linear-key"], KEY)  # the one that works stays

    def test_a_linear_team_without_ready_gets_it_from_one_button_and_nothing_starts_by_that(self):
        self.linear.states["state-2"]["name"] = "Todo"
        self.linear.add_issue("a", state="Todo")
        self.press(tracker="linear")
        page = self.press(linear_key=KEY)
        self.assertEqual((page["linear"]["teams"], page["linear"]["team"]), ([["BIR", "Birds"]], "BIR"))
        self.assertEqual(self.button("A status named Ready")["do"], {"setup": {"ready": "Ready"}})
        self.press(ready="Ready")
        self.press(ready="Ready")
        self.assertEqual([s["type"] for s in self.linear.states.values() if s["name"] == "Ready"], ["unstarted"])
        self.assertEqual(self.program.settings.linear["ready"], "Ready")
        self.assertIn("No issue is in it now", self.button("The status Ready")["text"])
        self.assertNotIn("issues", [s["id"] for s in self.program.setup()["steps"] if s["need"]])

    def test_choosing_the_label_makes_it_in_linear(self):
        self.press(tracker="linear")
        self.press(linear_key=KEY)
        self.press(label="pushboat")
        self.assertIn("pushboat", self.linear.labels.values())

    def test_a_command_that_fails_is_not_kept_and_says_what_it_said(self):
        self.press(repo=REPO)
        self.trial = lambda command: (False, "1 failed")
        found = self.try_command("make test")
        self.assertEqual((found["how"], found["trial"]["state"], found["trial"]["text"]), ("found", "failed", "1 failed"))
        self.assertNotIn(".pushboat/check.md", self.github.data.files)
        self.trial = lambda command: (True, "")
        self.assertEqual(self.try_command("make test")["command"], "make test")

    def test_the_line_is_replaced_in_each_form_that_is_read(self):
        self.press(repo=REPO)
        for before in ("**Before a merge:** `npm test`\nNo check: *.md\n", "- Before a merge: npm test\n- No check: *.md\n", "Before a merge:\n```\nnpm test\n```\nNo check: *.md\n",
                       "Before a merge: `npm run lint`\nBefore a merge: `npm test`\nNo check: *.md\n"):
            self.github.data.files[".pushboat/check.md"] = before
            self.try_command("make test")
            rules = places.read_rules({".pushboat/check.md": self.github.data.files[".pushboat/check.md"]}.get, lambda name: "")
            self.assertEqual((rules.check, rules.no_check), ("make test", ("*.md",)), before)

    def test_another_command_later_replaces_the_line_and_keeps_the_rest(self):
        self.press(repo=REPO)
        self.github.data.files[".pushboat/check.md"] = "# The check\n\nBefore a merge: `npm test`\nWhile working: `npm run quick`\n"
        self.try_command("make test")
        self.assertEqual(self.github.data.files[".pushboat/check.md"], "# The check\n\nBefore a merge: `make test`\nWhile working: `npm run quick`\n")

    def test_the_practice_project_is_private_and_made_once(self):
        made, answer = [], self.github.route
        name = "larkspur/pushboat-practice"

        def route(who, method, path, query, body):
            if path == "user/repos" and method == "POST":
                made.append(body)
                return 200, {}
            if path.startswith(f"repos/{name}"):
                rest = path[len(f"repos/{name}"):]
                if not made:
                    return 404, {"message": "Not Found"}
                if method == "POST" and rest == "/issues":
                    made.append(body)
                if rest == "/git/trees":
                    made.append(body)
                return 200, {"": {"default_branch": "main", "private": True, "owner": {"type": "User"}}, "/contents": [{"name": "README.md"}] if len(made) < 2 else [{"name": "server.js"}],
                             "/git/ref/heads/main": {"object": {"sha": "a"}}, "/git/trees": {"sha": "b"}, "/git/commits": {"sha": "c"},
                             "/issues": [{"title": m["title"]} for m in made if "title" in m] if method == "GET" else {}}.get(rest, {})
            return answer(who, method, path, query, body)
        with mock.patch.object(self.github, "route", route), mock.patch("pushboat.setup.shutil.which", return_value="/x/node"):
            self.program.do({"setup": {"practice": True}}, "you")
            self.assertEqual((places.load().repo, places.load().public), (name, False))
            self.program.guide.set_practice(True)
        self.assertEqual([m["private"] for m in made if "private" in m], [True])
        self.assertIn("server.js", [f["path"] for f in made[1]["tree"]])
        self.assertEqual(len([m for m in made if "title" in m]), 4)
        with mock.patch("pushboat.setup.shutil.which", return_value=None), self.assertRaisesRegex(ValueError, "Node.js"):
            self.program.do({"setup": {"practice": True}}, "you")

    def test_what_is_no_command_is_refused(self):
        self.press(repo=REPO)
        for wrong in ("", "  ", "a\nb", "echo `id`", "x" * 501):
            with self.assertRaises(ValueError, msg=wrong):
                self.press(test=wrong)

    def test_a_sign_in_that_reaches_every_repository_is_said_and_does_not_stop_setup(self):
        self.press(sandbox="light")
        before = self.program.setup()
        self.assertIsNone(self.button(WIDE))
        self.github.scopes = "gist, read:org, repo"
        self.program.guide.forget()
        self.assertEqual(self.button(WIDE)["k"], "warn")
        self.assertEqual(self.program.setup()["needs"], before["needs"])
        self.assertEqual(self.button(WIDE)["fix"], "")
        self.press(sandbox="hidden")
        self.assertIsNone(self.button(WIDE))  # no agent can reach the sign-in there

    def test_setup_offers_no_command_that_does_not_exist(self):
        self.press(repo=REPO)
        for page in (self.program.setup(), situations.setup_state()):
            for row in page["checks"]:
                self.assertFalse(row.get("copy", "").startswith("/"), row)

    def test_phone_access_is_turned_on_with_this_macs_own_name_and_login_and_off_again(self):
        self.press(phone=True)
        self.press(phone=True)
        self.assertEqual((places.load().phone, places.load().phone_login), (True, "owner@example.com"))
        self.press(phone=False)
        self.press(phone=False)
        self.assertEqual((places.load().phone, places.load().phone_login, self.mac.serving), (False, "", {}))

    def test_what_tailscale_already_shares_is_left_alone(self):
        self.mac.serving = {"Web": {"mini.tail0000.ts.net:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:9"}}}}}
        with self.assertRaisesRegex(ValueError, "something else"):
            self.press(phone=True)
        self.assertFalse(places.load().phone)


class Reading(unittest.TestCase):
    def test_a_check_command_is_found_in_the_files_a_project_has(self):
        cases = [({"package.json": '{"scripts": {"check": "x"}}', "pnpm-lock.yaml": ""}, "pnpm run check"),
                 ({"Makefile": "build:\n\ntest: build\n"}, "make test"), ({"pyproject.toml": "[tool.pytest]"}, "python3 -m pytest"),
                 ({"Package.swift": ""}, "swift test"), ({"Cargo.toml": ""}, "cargo test"), ({"go.mod": ""}, "go test ./..."),
                 ({"package.json": '{"scripts": {"test": "echo \\"Error: no test specified\\""}}'}, ""), ({"README.md": ""}, "")]
        for files, command in cases:
            self.assertEqual(check_command(list(files), files.get)[0], command, files)

    def test_a_github_remote_names_the_repository(self):
        for url in ("https://github.com/a/b.git", "git@github.com:a/b.git", "ssh://git@github.com/a/b", "https://github.com/a/b"):
            self.assertEqual(github_repo(url), "a/b", url)
        self.assertEqual(github_repo("https://example.com/a/b"), "")


if __name__ == "__main__":
    unittest.main()
