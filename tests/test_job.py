import os
import plistlib
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from pushboat import JOB, job

# Keeps what is loaded in a file beside itself. SCREEN=no stands for an account that is not on screen.
FAKE = """#!{python}
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
def read(name, other):
    path = os.path.join(here, name)
    return json.load(open(path)) if os.path.exists(path) else other
loaded, calls = read("loaded", {{}}), read("calls", [])
verb, args = sys.argv[1], sys.argv[2:]
calls.append([verb, *args])
json.dump(calls, open(os.path.join(here, "calls"), "w"))
code = 0
if verb == "print" and "/" not in args[0].split("/", 1)[1]:
    code = 113 if args[0].startswith("gui/") and os.environ.get("SCREEN") == "no" else 0
elif verb == "print":
    code = 0 if args[0] in loaded else 113
    print(args[0] + " = {{\\n" + loaded.get(args[0], "") + "\\n\\tevent = {{\\n\\t\\tstate = nested\\n\\t}}\\n}}")
elif verb == "bootstrap":
    loaded[args[0] + "/{job}"] = "\\tstate = running\\n\\tpid = " + os.environ["FAKE_PID"]
elif verb == "bootout":
    loaded.pop(args[0], None)
json.dump(loaded, open(os.path.join(here, "loaded"), "w"))
sys.exit(code)
"""


class Job(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.fake = self.root / "launchctl"
        self.fake.write_text(FAKE.format(python=sys.executable, job=JOB))
        self.fake.chmod(0o755)
        env = mock.patch.dict(os.environ, {
            "PUSHBOAT_LAUNCHCTL": str(self.fake), "PUSHBOAT_LAUNCH_AGENTS": str(self.root / "agents"),
            "PUSHBOAT_HOME": str(self.root / "home"), "FAKE_PID": str(os.getpid()), "PATH": "/opt/tools:/usr/bin"})
        env.start()
        self.addCleanup(env.stop)

    def said(self, name):
        import json
        path = self.root / name
        return json.loads(path.read_text()) if path.exists() else None

    def installed(self):
        return plistlib.loads((self.root / "agents" / f"{JOB}.plist").read_bytes())

    def loaded_as(self, text):
        import json
        (self.root / "loaded").write_text(json.dumps({f"gui/{os.getuid()}/{JOB}": text}))
        job.plist_path().parent.mkdir(parents=True, exist_ok=True)
        job.plist_path().write_bytes(b"")

    def test_start_installs_a_job_that_stays_up_and_lets_agents_live(self):
        job.start(["/usr/local/bin/pushboat", "serve"])
        plist = self.installed()
        self.assertEqual(plist["ProgramArguments"], ["/usr/local/bin/pushboat", "serve"])
        self.assertEqual((plist["Label"], plist["RunAtLoad"], plist["KeepAlive"], plist["AbandonProcessGroup"],
                          plist["ProcessType"]), (JOB, True, True, True, "Interactive"))
        self.assertEqual(plist["StandardOutPath"], str(self.root / "home" / "job.log"))
        path = plist["EnvironmentVariables"]["PATH"].split(":")
        self.assertEqual(path[:2], ["/opt/tools", "/usr/bin"])
        self.assertIn("/opt/homebrew/bin", path)  # a tool installed after setup is found too
        self.assertEqual(len(path), len(set(path)))
        self.assertNotIn("LimitLoadToSessionType", plist)
        verbs = [c[0] for c in self.said("calls")]
        self.assertLess(verbs.index("bootstrap"), verbs.index("kickstart"))
        state = job.state()
        self.assertEqual(state["state"], "running")
        self.assertLess(state["since"], time.time() + 1)

    def test_starting_twice_replaces_the_job(self):
        job.start(["/bin/old"])
        job.start(["/bin/new"])
        self.assertEqual(self.installed()["ProgramArguments"], ["/bin/new"])
        self.assertEqual(list(self.said("loaded")), [f"gui/{os.getuid()}/{JOB}"])

    def test_an_account_that_is_not_on_screen_uses_its_own_domain(self):
        with mock.patch.dict(os.environ, {"SCREEN": "no"}):
            job.start(["/bin/pushboat"])
            self.assertEqual(list(self.said("loaded")), [f"user/{os.getuid()}/{JOB}"])
            self.assertEqual(self.installed()["LimitLoadToSessionType"], "Background")
            self.assertEqual(job.state()["state"], "running")

    def test_stop_keeps_it_from_coming_back_and_remembers_that_the_owner_did_it(self):
        self.assertEqual(job.state()["state"], "not installed")
        job.start(["/bin/pushboat"])
        job.stop()
        self.assertEqual(self.said("loaded"), {})
        self.assertEqual((self.installed()["RunAtLoad"], self.installed()["KeepAlive"]), (False, False))
        self.assertEqual(job.state()["state"], "stopped")
        self.assertTrue((self.root / "home" / "stopped").exists())

    def test_a_job_that_keeps_dying_is_failing_with_its_last_words(self):
        self.loaded_as("\tstate = spawn scheduled\n\tlast exit code = 1")
        job.log_path().parent.mkdir(parents=True)
        job.log_path().write_text("one\ntwo\n\nthree\nport 4870 is taken\n")
        self.assertEqual(job.state(), {"state": "failing", "since": None, "words": "two\nthree\nport 4870 is taken"})
        self.loaded_as("\tstate = not running\n\tlast exit code = 0")
        self.assertEqual(job.state()["state"], "stopped")

    def test_the_log_keeps_its_newest_lines_once_it_is_too_big(self):
        job.log_path().parent.mkdir(parents=True)
        job.log_path().write_text("".join(f"line {n}\n" for n in range(1000)))
        with open(job.log_path(), "a") as still_open:
            job.trim_log(limit=2000)
            still_open.write("after\n")
        kept = job.log_path().read_text().splitlines()
        self.assertEqual((kept[-2], kept[-1]), ("line 999", "after"))
        self.assertTrue(kept[0].startswith("line "))
        self.assertLess(job.log_path().stat().st_size, 1100)

    def test_an_upgrade_by_homebrew_does_not_break_the_job(self):
        cellar = self.root / "brew/Cellar/pushboat/0.1.0/bin"
        cellar.mkdir(parents=True)
        self.assertEqual(job.stable(cellar / "pushboat"), str(self.root / "brew/opt/pushboat/bin/pushboat"))
        (self.root / "brew/bin").mkdir()
        (self.root / "brew/bin/pushboat").touch()
        self.assertEqual(job.stable(cellar / "pushboat"), str(self.root / "brew/bin/pushboat"))
        self.assertEqual(job.stable("/usr/bin/python3"), "/usr/bin/python3")

    def test_run_from_a_checkout_the_job_can_still_find_the_program(self):
        with mock.patch.object(sys, "argv", ["/somewhere/__main__.py"]):
            command = job.this_program()
        self.assertEqual(command[1:], ["-m", "pushboat"])
        job.start([*command, "serve"])
        package = Path(self.installed()["EnvironmentVariables"]["PYTHONPATH"]) / "pushboat"
        self.assertTrue((package / "job.py").is_file())

    def test_the_mac_is_held_awake_only_while_wanted(self):
        fake = self.root / "caffeinate"
        fake.write_text("#!/bin/sh\necho \"$@\" > \"$0.args\"\nexec sleep 30\n")
        fake.chmod(0o755)
        with mock.patch.dict(os.environ, {"PUSHBOAT_CAFFEINATE": str(fake), "PATH": "/bin:/usr/bin"}):
            self.assertIsNone(job.keep_awake(None, False))
            held = job.keep_awake(None, True, pid=4242)
            self.addCleanup(held.kill)
            self.assertIs(job.keep_awake(held, True), held)
            args = self.root / "caffeinate.args"
            for _ in range(200):
                if args.exists() and args.read_text():
                    break
                time.sleep(0.02)
            self.assertEqual(args.read_text().strip(), "-i -w 4242")
            self.assertIsNone(job.keep_awake(held, False))
            self.assertIsNotNone(held.poll())


if __name__ == "__main__":
    unittest.main()
