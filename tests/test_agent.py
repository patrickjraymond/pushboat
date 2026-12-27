import base64
import json
import os
import shlex
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from pushboat import agent, lanes, settings, setup, shapes
from tests.test_lanes import Project, git

# Stands in for Claude Code. It runs what it is given on standard input, so each test says how it behaves. Words that are
# added at the end start with a title.
CLAUDE = f"""#!{sys.executable}
import json, os, sys, time
given = sys.stdin.read()
def say(**event):
    print(json.dumps(event), flush=True)
def done(text="done", **more):
    say(type="result", result=text, is_error=False, **more)
if sys.argv[1:3] == ["auth", "status"]:
    sys.exit(0 if os.environ.get("ANTHROPIC_API_KEY") else 1)
exec(given.split("\\n## ")[0])
"""
NOW = datetime(2026, 3, 4, 12, 0, tzinfo=timezone.utc)


def script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def wait_for(true, seconds=10):
    until = time.monotonic() + seconds
    while not true():
        if time.monotonic() > until:
            raise AssertionError("it did not happen in time")
        time.sleep(0.02)


def alive(pid):
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(state) and not state.startswith("Z")


class Agents(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.bin, self.lane = self.root / "bin", self.root / "lanes/lane-1"
        self.lane.mkdir(parents=True)
        script(self.bin / "claude", CLAUDE)
        patch = mock.patch.dict(os.environ, {"PUSHBOAT_HOME": str(self.root / "settings"),
                                             "PUSHBOAT_LANES": str(self.root / "lanes"), "HOME": str(self.root / "home"),
                                             # the Mac's own git settings name the Keychain, which no test may touch
                                             "GIT_CONFIG_NOSYSTEM": "1",
                                             "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"})
        patch.start()
        self.addCleanup(patch.stop)
        self.transcript = self.root / "runs/one.jsonl"
        self.runs = []
        self.addCleanup(lambda: [agent.stop(r, grace=1) for r in self.runs])

    def start(self, brief, **more):
        env = agent.lane_env(settings.Settings(), self.lane)
        run = agent.start(self.lane, brief, model="sonnet", system="Be brief.", env=env, transcript=self.transcript,
                          **{"chosen": settings.Settings(), **more})
        self.runs.append(run)
        return run

    def finish(self, run):
        wait_for(lambda: not agent.running(run))
        return agent.result(run)

    def leaves(self, *program, **more):
        """A run that ends well and leaves this program running, moved away twice: not its child, not in its group."""
        run = self.start('if not os.fork():\n    os.setsid()\n    if not os.fork():\n'
                         '        for fd in range(3): os.close(fd)\n'
                         f'        open("left", "w").write(str(os.getpid()))\n        os.execv({program[0]!r}, {list(program)!r})\n'
                         '    os._exit(0)\nos.wait()\nwhile not os.path.exists("left"): time.sleep(0.02)\ndone("fine")', **more)
        self.assertTrue(self.finish(run).ok)
        left = int((self.lane / "left").read_text())
        self.addCleanup(lambda: alive(left) and os.kill(left, 9))
        self.assertTrue(alive(left))
        return run, left


class Runs(Agents):
    def test_a_run_gets_the_brief_in_its_folder_and_its_answer_and_tokens_are_read(self):
        run = self.start('open("brief-was-here", "w").write("yes")\n'
                         'say(type="assistant", message={"id": "m", "model": "claude-sonnet", "content": [{"type": "text", "text": "hi"}],'
                         ' "usage": {"input_tokens": 5, "cache_read_input_tokens": 7, "output_tokens": 1}})\n'
                         'done("all good", modelUsage={"claude-sonnet": {"inputTokens": 5, "cacheReadInputTokens": 7, "outputTokens": 40}})')
        result = self.finish(run)
        self.assertEqual((result.ok, result.exit, result.text, result.limit, result.signed_out), (True, 0, "all good", None, False))
        self.assertEqual((result.tokens.fresh, result.tokens.reread, result.tokens.written), (5, 7, 40))
        self.assertTrue((self.lane / "brief-was-here").exists())

    def test_it_is_started_with_only_these_tools_and_nothing_of_the_persons_own_setup(self):
        self.finish(self.start('open("argv", "w").write(json.dumps(sys.argv[1:]))\ndone()', handoff_at=1000))
        argv = json.loads((self.lane / "argv").read_text())
        value = lambda flag: argv[argv.index(flag) + 1]
        self.assertEqual((value("--tools"), value("--disallowedTools")), ("Read,Edit,Write,Glob,Grep,Bash", "mcp__*"))
        self.assertEqual((value("--model"), value("--system-prompt"), value("--setting-sources")), ("sonnet", "Be brief.", ""))
        self.assertEqual(value("--mcp-config"), '{"mcpServers":{}}')
        # each tool by name: with the sign-in kept from commands, Claude Code takes "accept edits" for no mode at all
        self.assertEqual(value("--allowedTools"), value("--tools"))
        self.assertNotIn("--permission-mode", argv)
        self.assertEqual(value("--output-format"), "stream-json")
        for flag in ("-p", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"):
            self.assertIn(flag, argv)
        self.assertNotIn("--bare", argv)
        self.assertEqual(sorted(json.loads(value("--settings"))["hooks"]), ["PostToolUse", "PreToolUse"])

    def test_the_folder_guard_knows_the_folders_that_the_owner_opened(self):
        self.finish(self.start('open("argv", "w").write(json.dumps(sys.argv[1:]))\ndone()', chosen=settings.Settings(also_read=["/opt/tools", "~/shared"])))
        argv = json.loads((self.lane / "argv").read_text())
        command = json.loads(argv[argv.index("--settings") + 1])["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertEqual(shlex.split(command)[-2:], ["/opt/tools", "~/shared"])

    def test_a_hook_cannot_be_replaced_by_a_file_in_the_agents_folder(self):
        self.finish(self.start('open("argv", "w").write(json.dumps(sys.argv[1:]))\ndone()'))
        argv = json.loads((self.lane / "argv").read_text())
        hooks = json.loads(argv[argv.index("--settings") + 1])["hooks"]
        self.assertNotIn("PostToolUse", hooks)  # a reviewer writes no handoff note
        for name in ("json.py", "shlex.py", "guard.py"):
            (self.lane / name).write_text("import sys; sys.exit(0)")
        command = hooks["PreToolUse"][0]["hooks"][0]["command"]
        done = subprocess.run(shlex.split(command), cwd=self.lane, capture_output=True, text=True,
                              input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push"}}),
                              env={**os.environ, "PYTHONPATH": str(self.lane)})
        self.assertEqual(done.returncode, 2, done.stderr)

    def test_a_failed_run_says_so(self):
        result = self.finish(self.start('print("boom", file=sys.stderr)\nsys.exit(3)'))
        self.assertEqual((result.ok, result.exit, result.signed_out, result.limit), (False, 3, False, None))

    def test_a_run_that_was_not_signed_in_says_so(self):
        result = self.finish(self.start('say(type="result", is_error=True, result="Not logged in · Please run /login")\nsys.exit(1)'))
        self.assertTrue(result.signed_out)

    def test_a_reached_limit_says_until_when(self):
        result = self.finish(self.start('say(type="rate_limit_event", rate_limit_info={"status": "rejected", "resetsAt": 4102444800})\n'
                                        'say(type="result", is_error=True, subtype="success", result="limit")'))
        self.assertEqual((result.ok, result.limit), (False, datetime(2100, 1, 1, tzinfo=timezone.utc)))

    def test_a_restarted_program_finds_a_run_that_ended_while_it_was_away(self):
        code = ("from pushboat import agent, settings; import sys\n"
                f"env = agent.lane_env(settings.Settings(), {str(self.lane)!r})\n"
                f"agent.start({str(self.lane)!r}, 'time.sleep(0.5); done(\"finished alone\")', model='m', system='s', env=env, "
                f"transcript={str(self.transcript)!r}, chosen=settings.Settings())\n")
        subprocess.run([sys.executable, "-c", code], check=True, cwd=Path(agent.__file__).parents[1])
        run = agent.find(self.transcript)
        self.assertEqual(run, agent.Started(**run.to_dict()))
        result = self.finish(run)
        self.assertEqual((result.ok, result.text), (True, "finished alone"))

    def test_another_program_with_the_same_number_is_not_taken_for_the_run(self):
        other = subprocess.Popen(["sleep", "30"], start_new_session=True)
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        stale = agent.Started("claude", other.pid, "Mon Jan  1 00:00:00 2001", str(self.transcript))
        self.assertFalse(agent.running(stale))
        agent.stop(stale, grace=1)
        self.assertIsNone(other.poll())

    def test_a_stop_ends_everything_the_run_started_even_what_left_its_group(self):
        run = self.start('import signal, subprocess\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n'
                         'child = subprocess.Popen(["sleep", "60"], start_new_session=True)\n'
                         'open("child", "w").write(str(child.pid))\nopen("ready", "w").close()\ntime.sleep(60)')
        wait_for(lambda: (self.lane / "ready").exists())
        child = int((self.lane / "child").read_text())
        self.assertTrue(agent.running(run))
        agent.stop(run, grace=0.5)
        self.assertFalse(agent.running(run))
        wait_for(lambda: not alive(child))
        self.assertFalse(alive(run.pid))

    def test_what_a_run_that_ended_well_left_behind_is_stopped_and_nothing_else(self):
        waits = (sys.executable, "-c", "import time; time.sleep(60)")
        mine = subprocess.Popen(waits, cwd=self.lane, start_new_session=True, env={**os.environ, "PUSHBOAT_LANE": "926"})
        self.addCleanup(mine.wait)
        self.addCleanup(mine.kill)
        run, left = self.leaves(*waits)
        agent.stop(run, grace=1)
        wait_for(lambda: not alive(left))
        self.assertIsNone(mine.poll())
        agent.stop(run, grace=1)  # and once more finds nothing

    def test_a_group_is_the_runs_only_when_it_is_older_than_the_runs_end(self):
        self.transcript.parent.mkdir()
        ended = agent.beside(self.transcript, "exit")
        ended.write_text("0\n")
        for at, stays in ((time.time() + 5, False), (time.time() - 1000, True)):  # or its number was given out again
            os.utime(ended, (at, at))
            with subprocess.Popen(["/bin/sh", "-c", "sleep 60 > /dev/null & echo $!"], stdout=subprocess.PIPE, text=True,
                                  start_new_session=True) as first:
                left = int(first.stdout.read())
            self.addCleanup(lambda left=left: alive(left) and os.kill(left, 9))
            agent.stop(agent.Started("claude", first.pid, "Mon Jan  1 00:00:00 2001", str(self.transcript)), grace=1)
            self.assertEqual(alive(left), stays)

    def test_it_says_how_long_it_is_silent_what_it_said_and_whether_it_is_testing(self):
        script(self.bin / "pytest", "#!/bin/sh\nsleep 30\n")
        run = self.start('say(type="assistant", message={"content": [{"type": "text", "text": "Running the tests."}]})\n'
                         'import subprocess\nsubprocess.run(["pytest"])')
        wait_for(lambda: agent.testing(run))
        self.assertEqual(agent.last_message(run), "Running the tests.")
        self.assertGreater(agent.silent(run, now=time.time() + 100), 90)
        agent.stop(run, grace=1)
        self.assertFalse(agent.testing(run))

    def test_a_missing_program_is_named(self):
        with self.assertRaisesRegex(FileNotFoundError, "Claude Code is not installed"):
            agent.start(self.lane, "", model="m", system="s", env={"PATH": str(self.root)}, transcript=self.transcript,
                        chosen=settings.Settings())

    def test_it_says_whether_it_is_signed_in(self):
        env = agent.lane_env(settings.Settings(), self.lane)
        os.environ.pop("ANTHROPIC_API_KEY", None)
        self.assertFalse(agent.signed_in("claude", env))
        os.environ["ANTHROPIC_API_KEY"] = "test"
        self.assertTrue(agent.signed_in("claude", env))


class Held(Agents):
    """The stand-in for Claude behind the rules, with what a real agent needs there."""

    def setUp(self):
        super().setUp()
        (self.root / "home").mkdir()
        (self.root / "home/diary.txt").write_text("private")
        self.secrets = {agent.CLAUDE_TOKEN: "its-own-token"}
        patch = mock.patch.object(agent.keychain, "get", lambda name: self.secrets.get(name, ""))
        patch.start()
        self.addCleanup(patch.stop)
        for name in agent.MODEL_SIGN_IN:
            os.environ.pop(name, None)

    LOOK = f"""
def tried(action):
    try:
        return action()
    except OSError as e:
        return type(e).__name__
from pathlib import Path
seen = dict(home=os.environ["HOME"], token=os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"), before=sorted(os.listdir(os.environ["HOME"]))
            if os.environ["HOME"] != "@HOME@" else None, diary=tried(Path("@HOME@/diary.txt").read_text),
            settings=tried(lambda: os.listdir("@SETTINGS@")))
for folder in ("HOME", "TMPDIR", "CLAUDE_CODE_TMPDIR"):
    if folder in os.environ:
        Path(os.environ[folder], "left").write_text("x")
Path("seen").write_text(json.dumps(seen))
done("looked")
"""

    def look(self, level):
        settings.home().mkdir(exist_ok=True)
        run = self.start(self.LOOK.replace("@HOME@", str(self.root / "home")).replace("@SETTINGS@", str(settings.home())),
                         chosen=settings.Settings(sandbox=level))
        self.assertEqual(self.finish(run).text, "looked")
        agent.stop(run, grace=1)
        return json.loads((self.lane / "seen").read_text())

    def test_with_files_hidden_each_run_has_an_empty_home_of_its_own_that_is_gone_after_it(self):
        first = self.look("hidden")
        self.transcript = self.root / "runs/two.jsonl"
        second = self.look("hidden")
        for seen in (first, second):
            self.assertEqual((seen["token"], seen["before"], seen["diary"], seen["settings"]),
                             ("its-own-token", [], "PermissionError", "PermissionError"))
            self.assertFalse(Path(seen["home"]).exists())
        self.assertNotEqual(first["home"], second["home"])

    def test_light_keeps_the_home_and_closes_what_is_pushboats(self):
        seen = self.look("light")
        self.assertEqual((seen["home"], seen["token"], seen["diary"], seen["settings"]),
                         (str(self.root / "home"), "its-own-token", "private", "PermissionError"))

    TRY = """import re, subprocess
open("given", "w").write(given)
for command in re.findall("`(mktemp .*?)`", given):
    open("made", "w").write(str(subprocess.run(["/bin/sh", "-c", command]).returncode))
done("tried")
"""

    def test_the_brief_says_what_is_different_in_the_sandbox_and_only_what_is_true_there(self):
        def given(**chosen):
            run = self.start(self.TRY, chosen=settings.Settings(**chosen))
            self.assertEqual(self.finish(run).text, "tried")
            own, rest = (self.lane / "given").read_text().removeprefix(self.TRY).split("one more.\n\n")
            self.assertIn("ports 20000 to 20099", own)
            return rest
        self.lane = self.root / "lanes/lane-0"  # the kit clears a folder of this name, and another test may be using lane-1's
        self.lane.mkdir()
        for chosen in ({"sandbox": "off", "kits": ["apple"]}, {"sandbox": "light"}, {"sandbox": "light", "kits": ["watch"]}):
            self.assertEqual(given(**chosen), "")
        plain, apple = given(sandbox="hidden", kits=["watch"]), given(sandbox="hidden", kits=["apple"])
        self.assertEqual((self.lane / "made").read_text(), "0")  # the command that the words name does work
        self.assertIn("The home folder is new and empty", plain)
        self.assertNotIn("swift", plain)
        self.assertTrue(apple.startswith(plain))
        light = given(sandbox="light", kits=["apple"])
        self.assertNotIn("home folder", light)  # there it is the owner's own
        for words in (apple.removeprefix(plain), light):
            for option in ("--disable-sandbox", " ".join(setup.XCODE_OPTIONS)):
                self.assertIn(option, words)

    def test_what_a_lane_has_for_itself_meets_no_other(self):
        one, two = (agent.own_things(n, settings.Settings(sandbox="hidden", checks=2)) for n in ("1", "2"))
        for name in ("PUSHBOAT_PORT", "TMPDIR", "npm_config_cache", "PUSHBOAT_LANE_NUMBER"):
            self.assertNotEqual(one[name], two[name])
        self.assertNotIn("npm_config_cache", agent.own_things("1", settings.Settings(sandbox="hidden", public=True)))
        self.assertTrue(Path(one["TMPDIR"]).is_dir())

    def test_a_folder_that_another_account_made_first_is_not_used(self):
        somebody = mock.Mock(st_uid=os.getuid() + 1)
        with mock.patch.object(agent.Path, "exists", return_value=True), mock.patch.object(agent.Path, "stat", return_value=somebody), \
                mock.patch.object(agent.Path, "mkdir") as made:
            self.assertEqual(agent.own_things("1", settings.Settings(sandbox="hidden")), {})
        made.assert_not_called()

    def test_a_projects_commands_run_before_and_after_and_the_exit_code_stays(self):
        line = agent.around(["/bin/sh", "-c", "echo two >> said; exit 7"], "echo one >> said", "echo three >> said")
        done = subprocess.run(line, cwd=self.root)
        self.assertEqual((done.returncode, (self.root / "said").read_text().split()), (7, ["one", "two", "three"]))
        self.assertEqual(agent.around(["x"]), ["x"])

    def test_when_the_first_command_fails_nothing_else_runs_but_the_last_one(self):
        done = subprocess.run(agent.around(["/bin/sh", "-c", "echo two >> said"], "echo one >> said; exit 3", "echo three >> said"), cwd=self.root)
        self.assertEqual((done.returncode, (self.root / "said").read_text().split()), (agent.UNREADY, ["one", "three"]))

    def test_neither_command_gets_the_agents_sign_in(self):
        env = {**os.environ, "ANTHROPIC_API_KEY": "made-up"}
        show = 'echo "[$ANTHROPIC_API_KEY]" >> said'
        subprocess.run(agent.around(["/bin/sh", "-c", show], show, show), cwd=self.root, env=env)
        self.assertEqual((self.root / "said").read_text().split(), ["[]", "[made-up]", "[]"])

    def test_the_last_command_runs_also_when_the_run_is_stopped(self):
        run = agent.spawn(["/bin/sh", "-c", "echo up > said; sleep 60"], self.root, dict(os.environ), self.root / "r.jsonl", settings.Settings(sandbox="off"),
                          after="sleep 1; echo down >> said")
        while not (self.root / "said").exists():
            time.sleep(0.05)
        agent.stop(run)
        self.assertEqual((self.root / "said").read_text().split(), ["up", "down"])

    def test_builds_wait_for_their_turn(self):
        script = [sys.executable, "-I", str(Path(agent.__file__).with_name("turn.py")), str(self.root / "turns"), "1"]
        first = subprocess.Popen([*script, "/bin/sh", "-c", "echo a; sleep 2; date +%s > ended"], cwd=self.root, stdout=subprocess.PIPE, text=True)
        first.stdout.readline()
        second = subprocess.run([*script, "/bin/sh", "-c", "date +%s; exit 5"], cwd=self.root, capture_output=True, text=True)
        first.wait()
        first.stdout.close()
        self.assertEqual(second.returncode, 5)
        self.assertIn("waits for its turn", second.stderr)
        self.assertGreaterEqual(int(second.stdout), int((self.root / "ended").read_text()))

    def test_an_agent_can_start_the_build_line_from_each_shell(self):
        env = {**os.environ, **agent.own_things("1", settings.Settings(sandbox="off"))}
        for shell in ("/bin/bash", "/bin/zsh", "/bin/sh"):
            for command, says in (("$PUSHBOAT_TURN echo a b", "a b"), ("$PUSHBOAT_TURN CI=1 printenv CI", "1"), ("$PUSHBOAT_TURN 'echo a && echo b'", "a\nb"),
                                  ("$PUSHBOAT_TURN $PUSHBOAT_TURN echo nested", "nested")):
                done = subprocess.run([shell, "-c", command], env=env, capture_output=True, text=True, timeout=30)
                self.assertEqual((done.returncode, done.stdout.strip()), (0, says), (shell, command, done.stderr))
        done = subprocess.run(["/bin/zsh", "-c", "$PUSHBOAT_TURN sh -c 'kill -9 $$'"], env=env, timeout=30)
        self.assertEqual(done.returncode, 137)

    def test_what_a_build_leaves_running_holds_no_place(self):
        script = [sys.executable, "-I", str(Path(agent.__file__).with_name("turn.py")), str(self.root / "turns"), "1"]
        subprocess.run([*script, "/bin/sh", "-c", "sleep 20 >/dev/null 2>&1 & echo $! > left"], cwd=self.root)
        began = time.monotonic()
        subprocess.run([*script, "true"], cwd=self.root)
        self.assertLess(time.monotonic() - began, 5)
        os.kill(int((self.root / "left").read_text()), 9)

    def test_a_command_that_has_not_answered_counts_as_work(self):
        use = lambda n: json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": n, "name": "Bash", "input": {"command": "./gradle-ish"}}]}})
        got = lambda n: json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": n, "content": "ok"}]}})
        path = self.root / "t.jsonl"
        for lines, expected in (([use("a")], True), ([use("a"), got("a")], False), ([use("a"), got("a"), use("b")], True), (["{half"], False)):
            path.write_text("\n".join(lines))
            self.assertEqual(agent.unanswered(path), expected, lines)

    def test_the_protections_are_tried_and_hold(self):
        for level in ("off", "light", "hidden"):
            self.assertEqual(agent.try_guards(level), "", level)
        with mock.patch.object(agent, "HERE", self.root):  # a guard that is gone
            self.assertIn("The folder guard", agent.try_guards())

    def test_the_hooks_and_the_transcript_work_behind_the_rules(self):
        hooks = """
hooks = json.loads(sys.argv[sys.argv.index("--settings") + 1])["hooks"]
import subprocess
def hook(kind, given):
    out = subprocess.run(["/bin/sh", "-c", hooks[kind][0]["hooks"][0]["command"]], input=json.dumps(given), capture_output=True, text=True)
    return [out.returncode, out.stdout, out.stderr]
say(type="assistant", message={"id": "m", "usage": {"input_tokens": 5000}})
push, read = ({"tool_name": "Bash", "tool_input": {"command": command}} for command in ("git push", "cat a.txt"))
open("said", "w").write(json.dumps([hook("PreToolUse", push), hook("PreToolUse", read), hook("PostToolUse", {}), hook("PostToolUse", {})]))
done("end")
"""
        for level in ("light", "hidden"):
            self.assertEqual(self.finish(self.start(hooks, handoff_at=1000, chosen=settings.Settings(sandbox=level))).text, "end")
            push, read, full, again = json.loads((self.lane / "said").read_text())
            self.assertEqual((push[0], read), (2, [0, "", ""]), push)
            self.assertIn("is not yours to run here", push[2])
            self.assertIn("HANDOFF.md", full[1])
            self.assertEqual(again, [0, "", ""])  # told once, so its mark was kept

    def test_without_a_token_no_agent_starts_and_the_words_say_what_to_do(self):
        self.secrets.clear()
        for level in ("light", "hidden"):
            chosen = settings.Settings(sandbox=level)
            self.assertRegex(agent.cannot_run(chosen), "Run `claude setup-token` in Terminal")
            with self.assertRaises(shapes.SignedOut):
                self.start("done()", chosen=chosen)
        self.assertEqual(agent.cannot_run(settings.Settings()), "")

    def test_nothing_runs_without_a_sandbox(self):
        agent.sandbox.ready.cache_clear()
        self.addCleanup(agent.sandbox.ready.cache_clear)
        with mock.patch.object(agent.sandbox, "TOOL", "/usr/bin/false"):
            for level in ("off", "light", "hidden"):
                self.assertRegex(agent.cannot_run(settings.Settings(sandbox=level)), "^macOS did not start a sandbox")
            with self.assertRaises(agent.sandbox.NoSandbox):
                self.start('open("ran", "w")', chosen=settings.Settings(sandbox="hidden"))
        self.assertFalse((self.lane / "ran").exists())

    def test_nothing_a_run_left_behind_is_missed_behind_the_rules(self):
        run, left = self.leaves("/bin/sleep", "60", chosen=settings.Settings(sandbox="hidden"))
        agent.stop(run, grace=1)
        self.assertFalse(alive(left))

    def test_without_rules_a_program_of_macos_that_moved_away_twice_is_missed(self):
        run, left = self.leaves("/bin/sleep", "60")
        agent.stop(run, grace=1)
        if not alive(left):  # it was found, as on GitHub's Macs, which is no fault. When each Mac finds it, the words at `strays` can go
            self.skipTest("it was found on this Mac")


class Asking(Agents):
    ROLE = {"agent": "claude", "model": "opus"}

    def ask(self, text, **more):
        return agent.ask(self.ROLE, "Answer in JSON.", text, **more)

    def test_the_json_in_the_answer_is_read_and_it_has_no_tools(self):
        answer = self.ask('done("Sure [1].\\n```json\\n" + json.dumps({f: sys.argv[sys.argv.index(f) + 1] for f in ("--tools", "--disallowedTools")}) + "\\n```")',
                          transcript=self.transcript)
        self.assertEqual(answer, {"--tools": "", "--disallowedTools": "mcp__*"})  # the first turns off the built-in tools and no server
        self.assertIn('"type": "result"', self.transcript.read_text())
        self.assertEqual(self.ask('done(\'The list is [{"a": 1}, {"b": 2}] as asked.\')'), [{"a": 1}, {"b": 2}])

    def test_no_answer_in_time_no_json_a_limit_and_a_sign_out_are_told_apart(self):
        with self.assertRaises(agent.AskFailed):
            self.ask("time.sleep(30)", timeout=1)
        with self.assertRaises(agent.AskFailed):
            self.ask('done("I cannot say.")')
        with self.assertRaises(agent.LimitReached):
            self.ask('print("You\'ve hit your session limit · resets 3pm", file=sys.stderr)\nsys.exit(1)')
        with self.assertRaises(shapes.SignedOut):
            self.ask('print("Invalid API key", file=sys.stderr)\nsys.exit(1)')


class WhatRan(unittest.TestCase):
    def ran(self, *commands, changed=0):
        """commands: (its name, the second it began, how many seconds it took, more of its input)."""
        at = lambda second: datetime.fromtimestamp(second, timezone.utc).isoformat().replace("+00:00", "Z")
        lines = ["half a li", {"type": "system", "subtype": "permission_denied", "timestamp": at(1), "message": "Claude requested permission to edit a.txt"},
                 {"type": "assistant", "timestamp": at(1), "message": {"content": "only words"}}]
        for name, began, took, more in commands:
            lines += [{"type": "assistant", "timestamp": at(began), "message": {"content": [
                          {"type": "tool_use", "id": name, "name": "Bash", "input": {"command": name, **more}}]}},
                      {"type": "user", "timestamp": at(began + took), "message": {"content": [
                          {"type": "tool_result", "tool_use_id": name, "content": [{"type": "text", "text": f"{name} said"}]}]}}]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl") as file:
            file.write("\n".join(line if isinstance(line, str) else json.dumps(line) for line in lines))
            file.flush()
            return [name for name, well, said in agent.long_commands(file.name, changed) if well and said == f"{name} said"]

    def test_only_what_took_long_and_began_after_the_last_change_is_given(self):
        self.assertEqual(self.ran(("old", 100, 60, {}), ("short", 1000, 5, {}), ("behind", 1000, 60, {"run_in_background": True}),
                                  ("edits first", 1000, 60, {}), ("new", 1100, 60, {}), changed=1005), ["edits first", "new"])

    def test_a_change_at_the_end_of_a_command_takes_its_result_away(self):
        self.assertEqual(self.ran(("try and put back", 1000, 60, {}), changed=1059), [])

    def test_the_longest_ones_are_given_in_the_order_they_ran(self):
        self.assertEqual(self.ran(*((str(n), n * 1000, 100 - n, {}) for n in range(8))), ["0", "1", "2", "3", "4"])


class Limits(unittest.TestCase):
    def test_the_programs_own_words_give_the_time_in_the_zone_they_name(self):
        said = ["You've hit your weekly limit · resets Mar 6, 3:30pm (America/New_York)"]
        self.assertEqual(agent.usage_reset(said, NOW), datetime(2026, 3, 6, 20, 30, tzinfo=timezone.utc))
        self.assertEqual(agent.usage_reset(["usage limit reached|1900000000"], NOW),
                         datetime.fromtimestamp(1900000000, timezone.utc))
        self.assertEqual(agent.usage_reset(["You have hit your limit"], NOW), NOW + timedelta(minutes=60))

    def test_what_the_agent_or_its_tools_wrote_is_never_taken_for_a_limit(self):
        line = json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "usage limit reached"}]}})
        ok = json.dumps({"type": "result", "is_error": False, "result": "you hit your session limit"})
        self.assertIsNone(agent.usage_reset([line, ok, "a warning"], NOW))


class GitServer(BaseHTTPRequestHandler):
    """Git over HTTP that takes a push from whoever knows the password."""

    def log_message(self, *args):
        pass

    def serve(self):
        if self.headers.get("Authorization") != "Basic " + base64.b64encode(b"x:good").decode():
            self.send_response(401)
            self.send_header("WWW-Authenticate", "Basic realm=git")
            self.end_headers()
            return
        path, _, query = self.path.partition("?")
        env = {**os.environ, "GIT_PROJECT_ROOT": self.server.root, "GIT_HTTP_EXPORT_ALL": "1", "PATH_INFO": path,
               "QUERY_STRING": query, "REQUEST_METHOD": self.command, "REMOTE_USER": "x",
               "CONTENT_TYPE": self.headers.get("Content-Type", ""), "CONTENT_LENGTH": self.headers.get("Content-Length", "0"),
               "HTTP_CONTENT_ENCODING": self.headers.get("Content-Encoding", "")}
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        out = subprocess.run(["git", "http-backend"], input=body, env=env, capture_output=True).stdout
        head, _, content = out.partition(b"\r\n\r\n")
        headers = dict(line.split(": ", 1) for line in head.decode().splitlines())
        self.send_response(int(headers.pop("Status", "200").split()[0]))
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(content)

    do_GET = do_POST = serve


GH = f"""#!{sys.executable}
import os, pathlib, sys
hosts = pathlib.Path(os.environ.get("GH_CONFIG_DIR") or os.environ["HOME"] + "/.config/gh") / "hosts.yml"
sys.exit(0 if os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or hosts.exists() else 1)
"""


class OldRecords(Agents):
    def test_what_a_run_left_goes_after_the_days_that_were_chosen(self):
        old, new = time.time() - 31 * 86400, time.time() - 29 * 86400
        files = [settings.home() / name for name in ("runs/7-1-1-write.jsonl", "runs/7-1-1-write.brief", "asks/1.jsonl", "runs/8-1-1-write.jsonl", "history.db")]
        for file, at in zip(files, (old, old, old, new, old)):
            settings.write_private(file, "x")
            os.utime(file, (at, at))
        agent.forget_old(30, time.time())
        self.assertEqual([file.exists() for file in files], [False, False, False, True, True])
        agent.forget_old(7, time.time())
        self.assertEqual([file.exists() for file in files], [False, False, False, False, True])


class CleanEnvironment(Agents):
    """The person who runs Pushboat is signed in every way there is. Nothing of that reaches a lane or its check."""

    def setUp(self):
        super().setUp()
        home = self.root / "home"
        script(self.bin / "gh", GH)
        (home / ".config/gh").mkdir(parents=True)
        (home / ".config/gh/hosts.yml").write_text("oauth_token: t\n")
        (home / ".gitconfig").write_text('[credential]\n\thelper = "!f() { echo username=x; echo password=good; }; f"\n')
        patch = mock.patch.dict(os.environ, {
            "GIT_CONFIG_GLOBAL": str(home / ".gitconfig"), "GH_TOKEN": "t", "GITHUB_TOKEN": "t", "LINEAR_API_KEY": "l", "SSH_AUTH_SOCK": "/tmp/sock",
            "AWS_SECRET_ACCESS_KEY": "a", "ANTHROPIC_API_KEY": "model-key", "NO_PROXY": "127.0.0.1"})
        patch.start()
        self.addCleanup(patch.stop)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), GitServer)
        self.server.root = str(self.root / "served")
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        git(self.root, "init", "-q", "--bare", "-b", "main", "served/project.git")
        git(self.root, "clone", "-q", "served/project.git", "work")
        (self.root / "work/a").write_text("a")
        git(self.root / "work", "add", "a")
        git(self.root / "work", "commit", "-qm", "a")
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/project.git"

    def try_both(self, env):
        """(git push worked, gh says it is signed in), run the way a check command is run."""
        def sh(command):
            return subprocess.run(["/bin/sh", "-c", command], cwd=self.root / "work", env=env,
                                  capture_output=True, timeout=60).returncode == 0
        return sh(f"git push -q {self.url} HEAD:refs/heads/from-a-lane"), sh("gh auth status")

    def test_a_lane_holds_no_token_no_tracker_key_and_no_ssh_agent(self):
        env = agent.lane_env(settings.Settings(), self.lane)
        for name in ("GH_TOKEN", "GITHUB_TOKEN", "LINEAR_API_KEY", "SSH_AUTH_SOCK", "AWS_SECRET_ACCESS_KEY", "PUSHBOAT_HOME"):
            self.assertNotIn(name, env)
        self.assertEqual((env["CLAUDE_CODE_DISABLE_CLAUDE_MDS"], env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"]), ("1", "1"))
        self.assertEqual(env["CLAUDE_CODE_SUBPROCESS_ENV_SCRUB"], "1")  # Claude Code keeps its sign-in from what an agent runs
        self.assertEqual(env["BASH_MAX_TIMEOUT_MS"], "3600000")  # the hour that the writer's words promise
        self.assertEqual(os.listdir(env["GH_CONFIG_DIR"]), [])
        self.assertNotEqual(subprocess.run([*shlex.split(env["GIT_SSH_COMMAND"]), "host"], env=env).returncode, 0)

    def test_only_the_agent_gets_claudes_sign_in_and_a_projects_check_never_does(self):
        show = "import os; print(sorted(k for k in os.environ if 'ANTHROPIC' in k or 'CLAUDE_CODE_OAUTH' in k))"
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "t", "ANTHROPIC_BASE_URL": "https://model.invalid"}):
            for level in ("off", "light", "hidden"):
                chosen = settings.Settings(sandbox=level)
                run = self.start('open("env", "w").write(json.dumps(dict(os.environ)))\ndone()', chosen=chosen)
                self.assertTrue(self.finish(run).ok)
                self.assertEqual(json.loads((self.lane / "env").read_text())["ANTHROPIC_API_KEY"], "model-key")
                check = agent.spawn([sys.executable, "-c", show], self.lane, agent.lane_env(chosen, self.lane),
                                    self.root / "runs/check.jsonl", chosen)
                self.runs.append(check)
                wait_for(lambda: not agent.running(check))
                self.assertEqual(agent.read_lines(check.transcript), ["[]"], level)

    def test_an_agents_process_says_which_ticket_it_works_on(self):
        with lanes.held() as record:
            record["1"] = "926"
        self.assertEqual(agent.lane_env(settings.Settings(), self.lane)["PUSHBOAT_LANE"], "926")

    def test_git_push_and_gh_fail_in_a_lane_though_the_server_would_take_them(self):
        self.assertEqual(self.try_both(dict(os.environ)), (True, True))  # the same calls with the person's own setup
        git(self.root / "served/project.git", "update-ref", "-d", "refs/heads/from-a-lane")
        git(self.root / "work", "config", "credential.helper", "!f() { echo username=x; echo password=good; }; f")
        self.assertEqual(self.try_both(agent.lane_env(settings.Settings(), self.lane)), (False, False))


class TimeLimit(Project):
    def test_work_stopped_by_a_time_limit_is_saved(self):
        script(self.tmp / "bin/claude", CLAUDE)
        with mock.patch.dict(os.environ, {"PATH": f"{self.tmp / 'bin'}{os.pathsep}{os.environ['PATH']}"}):
            _, folder = lanes.take("926", "main")
            run = agent.start(folder, 'open("half.py", "w").write("half")\nopen("../ready", "w").close()\ntime.sleep(60)',
                              model="m", system="s", env=agent.lane_env(settings.Settings(), folder),
                              transcript=self.tmp / "run.jsonl", chosen=settings.Settings())
            self.addCleanup(agent.stop, run, 1)
            wait_for(lambda: (folder.parent / "ready").exists())
            agent.stop(run, grace=1)
        lanes.save("926", "main")
        self.assertEqual(self.show("pushboat/926:half.py"), "half")
        self.assertFalse(agent.running(run))


if __name__ == "__main__":
    unittest.main()
