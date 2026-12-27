import contextlib
import io
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from pushboat import cli, job
from pushboat import program as programs
from pushboat import settings as places
from pushboat.settings import Settings
from tests.test_program import SERVE

ROOT = Path(__file__).resolve().parent.parent
# prints nothing and knows no job
LAUNCHCTL = "#!/bin/sh\necho \"$@\" >> \"$0.ran\"\nexit 1\n"


def free_port():
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        return free.getsockname()[1]


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.launchctl = self.folder / "launchctl"
        self.launchctl.write_text(LAUNCHCTL)
        self.launchctl.chmod(0o700)
        self.home = self.folder / "home"
        patch = mock.patch.dict(os.environ, {
            "PUSHBOAT_HOME": str(self.home), "PUSHBOAT_LANES": str(self.folder / "lanes"), "HOME": str(self.folder),
            "PUSHBOAT_LAUNCH_AGENTS": str(self.folder / "agents"), "PUSHBOAT_LAUNCHCTL": str(self.launchctl),
            "PUSHBOAT_OPEN": "/usr/bin/true", "PUSHBOAT_OSASCRIPT": "/usr/bin/true",
            "CLAUDE_CONFIG_DIR": str(self.folder / "claude")})
        patch.start()
        self.addCleanup(patch.stop)

    def command(self, *words):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cli.main(list(words))
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def serving(self, **more):
        port = free_port()
        places.save(Settings(repo="larkspur/birdlist", started=True, port=port, notify=False, **more))
        env = {k: v for k, v in os.environ.items() if k != "PUSHBOAT_LANE"}
        running = subprocess.Popen([sys.executable, "-c", SERVE, str(self.home)], cwd=ROOT, env=env,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(running.wait)
        self.addCleanup(running.kill)
        until = time.monotonic() + 20
        while not (cli.running() and (found := cli.ask_page(port, "/api/state")) and found["tickets"]):
            self.assertLess(time.monotonic(), until, "it did not start")
            time.sleep(0.1)
        return running, port


class Words(Case):
    def test_help_fits_a_screen_and_does_not_show_the_hidden_command(self):
        code, out, _ = self.command("--help")
        self.assertEqual(code, 0)
        for name in ("setup", "start", "stop", "status", "check", "demo", "profile"):
            self.assertIn(name, out)
        self.assertNotRegex(out, r"(?m)^\s+run\b(?! it)")
        self.assertLessEqual(len(out.splitlines()), 24)
        self.assertLessEqual(max(map(len, out.splitlines())), 80)

    def test_an_unknown_command_is_a_usage_error(self):
        self.assertEqual(self.command("launch")[0], 2)

    def test_before_setup_stop_says_nothing_about_agents(self):
        for words in (("stop",), ("stop", "--now")):
            self.assertEqual(self.command(*words), (0, "Pushboat is stopped.\n", ""))

    def test_before_setup_start_and_check_say_to_set_up_first(self):
        for name in ("start", "check"):
            code, _, err = self.command(name)
            self.assertEqual(code, 1, name)
            self.assertIn("Run pushboat setup first.\n", err, name)
        code, out, _ = self.command("status")
        self.assertEqual((code, out), (1, "Pushboat is not set up to run. Run pushboat setup.\n"))

    def set_up(self):
        """Runs setup with a job that starts at once. (its exit code, the address it opened)"""
        up = []
        with mock.patch.object(job, "start", side_effect=up.append), mock.patch.object(cli, "running", side_effect=lambda: bool(up)), \
                mock.patch.object(cli, "ask_page", return_value={"ok": 1}), mock.patch.object(cli, "open_page") as opened:
            code, _, _ = self.command("setup")
        self.assertEqual(up[0][-1], "run")
        return code, opened.call_args.args[0]

    def test_setup_starts_the_program_and_opens_its_page(self):
        port = free_port()
        places.save(Settings(port=port))
        self.assertEqual(self.set_up(), (0, f"http://127.0.0.1:{port}/#setup"))
        self.assertEqual((self.home / "folder").read_text().strip(), os.getcwd())

    def test_a_port_that_another_accounts_pushboat_holds_is_left_to_it(self):
        with socket.socket() as other:
            other.bind(("127.0.0.1", 0))
            other.listen()
            taken = other.getsockname()[1]
            places.save(Settings(port=taken))
            code, opened = self.set_up()
        mine = places.load().port
        self.assertNotEqual(mine, taken)
        self.assertEqual((code, opened), (0, f"http://127.0.0.1:{mine}/#setup"))

    def test_an_answer_from_another_accounts_pushboat_is_not_taken_for_its_own(self):
        places.save(Settings(port=free_port()))
        with mock.patch.object(job, "start"), mock.patch.object(cli, "running", return_value=False), \
                mock.patch.object(cli, "wait_for", lambda done: done()), \
                mock.patch.object(cli, "ask_page", return_value={"ok": 1}), mock.patch.object(cli, "open_page") as opened:
            code, _, err = self.command("setup")
        self.assertEqual(code, 1)
        self.assertIn("did not start", err)
        opened.assert_not_called()

    def test_a_program_that_does_not_come_up_is_said_with_its_last_words(self):
        places.save(Settings(started=True))
        (self.home / "job.log").write_text("the port is taken\n")
        with mock.patch.object(job, "start"), mock.patch.object(cli, "WAIT", 0), \
                mock.patch.object(cli, "wait_for", return_value=None):
            code, _, err = self.command("start")
        self.assertEqual(code, 1)
        self.assertIn("Pushboat did not start. the port is taken\n", err)


class Running(Case):
    def test_status_is_short_and_stop_ends_it(self):
        running, port = self.serving()
        code, out, _ = self.command("status")
        self.assertEqual(code, 0)
        self.assertLessEqual(len(out.splitlines()), 10)
        self.assertIn("Lanes: 0 of 2.", out)
        self.assertEqual(out.splitlines()[-1], f"http://127.0.0.1:{port}")
        code, out, _ = self.command("stop")
        self.assertEqual(code, 0, out)
        self.assertIn("stop --now", out)
        self.assertEqual(running.wait(timeout=10), 0)
        self.assertFalse(cli.running())

    def test_check_prints_the_checkup_and_fails_on_a_broken_line(self):
        self.serving()
        rows = [{"k": "yes", "w": "Good", "head": "Disk", "text": "Free."}]
        for extra, want in (([], 0), ([{"k": "no", "w": "Signed out", "head": "GitHub", "text": "Sign in."}], 1)):
            with mock.patch.object(cli, "ask_page", return_value={"health": rows + extra}):
                code, out, _ = self.command("check")
            self.assertEqual(code, want)
            self.assertIn("Disk. Free.", out)

    def test_stop_now_stops_the_agents_and_saves_their_work(self):
        places.save(Settings(repo="larkspur/birdlist", started=True))
        world = mock.Mock()
        with mock.patch.object(programs, "real_world", return_value=world):
            code, out, _ = self.command("stop", "--now")
        self.assertEqual(code, 0)
        world.stop_all.assert_called_once()
        self.assertIn("saved", out)


class Demo(Case):
    def test_it_writes_the_demo_to_a_folder(self):
        code, out, _ = self.command("demo", "--export", str(self.folder / "out"))
        self.assertEqual(code, 0)
        self.assertIn("demo.js", (self.folder / "out/index.html").read_text())

    def close(self, running):
        running.send_signal(signal.SIGINT)
        running.stdout.close()
        try:
            running.wait(5)
        except subprocess.TimeoutExpired:  # a shell's background job starts everything deaf to Ctrl-C
            running.kill()
            running.wait()

    def test_it_serves_every_file_the_page_asks_for_and_opens_it(self):
        line = [sys.executable, "-m", "pushboat", "demo"]
        running = subprocess.Popen(line, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.addCleanup(self.close, running)
        url = re.search(r"http://127\.0\.0\.1:\d+/", running.stdout.readline())[0]
        page = urllib.request.urlopen(url, timeout=10).read().decode()
        files = re.findall(r'(?:src|href)="([^"]+)"', page)
        self.assertGreater(len(files), 10)
        for name in files:
            self.assertEqual(urllib.request.urlopen(url + name, timeout=10).status, 200, name)


if __name__ == "__main__":
    unittest.main()
