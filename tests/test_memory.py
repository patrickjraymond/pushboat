"""The list of running issues: gone, cut off or written over, and who may write it. With the scene of test_runner."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from pushboat import lanes, memory, program, settings
from pushboat.github import offline
from tests.test_agent import alive
from pushboat.tracker.linear import Linear
from tests.fake_linear import KEY, FakeLinear
from tests.test_runner import BODY, Case

HOW = {"gone": lambda path: path.unlink(), "empty": lambda path: path.write_text("{}"),
       "cut off": lambda path: path.write_text(path.read_text()[:200]),
       "of another project": lambda path: path.write_text(json.dumps({"77": {"key": "77", "started": 5.0, "phase": "review", "lane": 1}})),
       "not a list at all": lambda path: path.write_text('{"1": [1], "2": {"title": "no key"}, "3": null}')}


class TheListIsDamaged(Case):
    def damaged(self, s, how, *files):
        for name in files or ("lanes.json",):
            HOW[how](settings.project() / name)
        s.boot()

    def test_a_question_that_waits_is_still_there_and_a_yes_is_kept(self):
        for how in HOW:
            with self.subTest(how):
                s = self.scene(merge="ask")
                key = s.ticket()
                s.until(lambda: s.asked(key))
                s.step()
                self.damaged(s, how)
                s.step()
                self.assertTrue(s.result(key).startswith("waits for approval to merge"), s.result(key))
                self.assertIn("The list of running issues was damaged", s.log())
                s.press(key)
                s.step(0)  # the yes is taken in, and the next step is where it is acted on
                s.world.tick(s.now)
                self.damaged(s, how)
                s.until(lambda: s.done(key))
                self.assertEqual((s.runs(key), s.runs(key, "review"), len(s.hub.merges)), (1, 1, 1))

    def test_all_the_files_can_go_at_once(self):
        for how in ("gone", "cut off", "empty"):
            with self.subTest(how):
                s = self.scene(merge="ask", lanes=2)
                asks, works = s.ticket(), s.ticket(write=["commit busy"])
                s.until(lambda: s.asked(asks))
                s.step()
                before = lanes.holders()
                self.damaged(s, how, "lanes.json", "held.json", "belt.json")
                s.step()
                self.assertEqual(lanes.holders(), before)
                self.assertIn(asks, {q for q, one in json.loads((settings.project() / "belt.json").read_text())["units"].items() if one["ask"]})
                (s.tmp / f"go-{works}").write_text("")
                s.until(lambda: s.asked(works))
                self.assertEqual((s.runs(asks), s.runs(works)), (1, 1))

    def test_a_second_damage_finds_the_first_one_in_the_copy_and_stops_nothing(self):
        s = self.scene(merge="ask")
        key = s.ticket()
        s.until(lambda: s.asked(key))
        self.damaged(s, "of another project", "held.json")
        s.step()  # which copies it as it is
        self.damaged(s, "not a list at all")
        s.press(key)
        s.until(lambda: s.done(key))
        self.assertEqual((s.runs(key), len(s.hub.merges)), (1, 1))

    def test_an_agent_that_works_goes_on_and_no_second_one_starts(self):
        s = self.scene()
        key = s.ticket(write=["commit busy"])
        s.until(lambda: s.runs(key) == 1)
        s.step()
        pid = s.world.runner.records[key].proc["pid"]
        self.damaged(s, "empty")
        s.step()
        self.assertEqual(s.world.runner.records[key].proc["pid"], pid)
        (s.tmp / f"go-{key}").write_text("")
        s.until(lambda: s.done(key))
        self.assertEqual((s.runs(key), len(s.hub.merges)), (1, 1))

    def test_the_lane_of_an_agent_at_work_is_never_given_to_another_issue(self):
        for how in ("empty", "gone", "cut off"):
            with self.subTest(how):
                s = self.scene(lanes=2)
                first = s.ticket(write=["uncommitted busy"])
                s.until(lambda: s.runs(first) == 1)
                s.step()
                pid = s.world.runner.records[first].proc["pid"]
                self.damaged(s, how, "held.json")
                for one in memory.copies(settings.project()):  # as when no copy has it either
                    (one / "held.json").write_text("{}")
                second = s.ticket()
                s.until(lambda: s.done(second))
                self.assertEqual((lanes.holders(), alive(pid)), ({1: first}, True))
                (s.tmp / f"go-{first}").write_text("")
                s.until(lambda: s.done(first))
                self.assertTrue(s.on_main(f"half-{first}.txt"))

    def test_with_linear_too_a_question_is_still_there(self):
        for how in HOW:
            with self.subTest(how):
                s, linear = self.scene(merge="ask"), FakeLinear()
                s.settings = s.settings.change(tracker="linear", linear={"team": "BIR"}, linear_label="pushboat")
                settings.save(s.settings)

                def boot():
                    s.boot()
                    s.world.tracker = Linear(s.world.settings, linear, key=lambda: KEY)
                boot()
                key = linear.add_issue("Thing", BODY, "Ready", labels=("pushboat",))
                s.until(lambda: s.result(key))
                s.step()
                HOW[how](settings.project() / "lanes.json")
                boot()
                s.step()
                self.assertTrue(s.result(key).startswith("waits for approval to merge"), s.log())
                self.assertIn("The list of running issues was damaged", s.log())

    def test_a_list_that_is_gone_is_not_taken_for_an_old_install(self):
        s = self.scene(merge="ask")
        settings.save(s.settings)
        key = s.ticket()
        s.until(lambda: s.asked(key))
        s.step()
        for name in ("lanes.json", "held.json"):  # as an install from before 0.2 left them
            (settings.home() / name).write_text("{}")
        branch = lanes.head(f"refs/heads/pushboat/{key}")
        (settings.project() / "lanes.json").unlink()
        lanes.adopt()
        self.assertEqual(lanes.head(f"refs/heads/pushboat/{key}"), branch)
        s.boot()
        s.step()
        self.assertTrue(s.result(key).startswith("waits for approval to merge"))

    def test_an_issue_that_had_only_just_started_goes_on_as_if_nothing_was(self):
        s = self.scene()
        key = s.ticket()
        s.step()  # it is started, and no agent, branch or label shows it yet
        self.assertEqual((s.runs(key), s.issue(key)["labels"].count("in-progress")), (0, 0))
        self.damaged(s, "of another project")
        s.until(lambda: s.done(key))
        self.assertNotIn("investigat", s.log())
        self.assertEqual((s.runs(key), [r["ticket"] for r in s.world.history.all("SELECT ticket FROM tickets")]), (1, [key]))  # and not 77

    def test_a_run_that_the_copy_does_not_know_is_stopped_and_its_step_is_made_again(self):
        s = self.scene()
        key = s.ticket(write=["commit"], review=["busy", "pass"])
        s.until(lambda: s.runs(key) == 1)
        old = memory.copies(settings.project())[0]
        kept = {name: (old / name).read_text() for name in memory.FILES if (old / name).exists()}
        s.until(lambda: s.runs(key, "review") == 1)
        pid = s.world.runner.records[key].proc["pid"]
        for one in memory.copies(settings.project()):  # only the older copy is left
            for name in memory.FILES:
                (one / name).unlink(missing_ok=True)
                if name in kept:
                    (one / name).write_text(kept[name])
        self.damaged(s, "empty")
        s.step()
        self.assertFalse(alive(pid))
        s.until(lambda: s.done(key))
        self.assertEqual(len(s.hub.merges), 1)

    def test_what_is_over_does_not_come_back(self):
        s = self.scene()
        key = s.ticket()
        s.until(lambda: s.done(key))
        s.step()
        s.step()
        s.boot()
        s.step()
        self.assertEqual(s.world.runner.records, {})
        self.assertNotIn("damaged", s.log())

    def test_nothing_moves_before_the_list_was_compared(self):
        s = self.scene(merge="ask")
        key = s.ticket()
        s.until(lambda: s.asked(key))
        s.step()
        copies = memory.copies(settings.project())
        self.damaged(s, "empty")
        with mock.patch.object(s.world.host, "pull_requests", side_effect=offline("GitHub is not answering")):
            s.step()
        self.assertEqual((memory.copies(settings.project()), s.world.runner.records), (copies, {}))
        s.until(lambda: s.result(key))
        self.assertTrue(s.result(key).startswith("waits for approval"))


class Copies(unittest.TestCase):
    def test_the_last_ones_stay_and_before_them_one_for_each_ten_minutes(self):
        with tempfile.TemporaryDirectory() as folder:
            project, start = Path(folder), datetime(2026, 3, 2, 14, 0, tzinfo=timezone.utc)
            for minute in range(300):
                (project / "lanes.json").write_text(json.dumps({"minute": minute}))
                memory.copy(project, start + timedelta(minutes=minute))
            said = [json.loads((one / "lanes.json").read_text())["minute"] for one in memory.copies(project)]
            self.assertEqual(said[:10], list(range(299, 289, -1)))
            self.assertEqual(said[10:], list(range(289, 189, -10)))
            self.assertEqual(oct((project / "copies").stat().st_mode & 0o777), "0o700")


class OneWriter(unittest.TestCase):
    WRITE = ("from pushboat import settings, lanes, runner, belt\nfrom datetime import datetime\nfrom types import SimpleNamespace as N\n"
             "for name, write in (('list', lambda: runner.Runner(N()).save()), ('lanes', lambda: lanes.hold_again({'1': '5'}, set())),\n"
             "                    ('belt', lambda: belt.Belt(settings.home(), N(), datetime.now(), settings.project()).save()),\n"
             "                    ('settings', lambda: settings.save(settings.Settings()))):\n"
             "    try:\n        write()\n        print(name, 'written')\n    except RuntimeError as e:\n        print(name, 'refused')\n")

    def test_while_the_program_runs_no_other_process_writes_what_it_keeps(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {**os.environ, "PUSHBOAT_HOME": folder}
            other = lambda: subprocess.run([sys.executable, "-c", self.WRITE], env=env, capture_output=True, text=True, check=True).stdout.split("\n")[:-1]
            with mock.patch.dict(os.environ, env):
                lock = program.only_one(Path(folder))
                settings.write_kept(settings.project() / "lanes.json", '{"mine": 1}')  # the one that holds the lock
                self.assertEqual(other(), [f"{name} refused" for name in ("list", "lanes", "belt", "settings")])
                self.assertEqual((settings.project() / "lanes.json").read_text(), '{"mine": 1}')
                with tempfile.TemporaryDirectory() as elsewhere:  # the demo has a belt of its own
                    done = subprocess.run([sys.executable, "-m", "pushboat", "demo", "--export", elsewhere], env=env, capture_output=True, text=True)
                    self.assertEqual(done.returncode, 0, done.stderr)
                lock.close()
                self.assertEqual(other(), [f"{name} written" for name in ("list", "lanes", "belt", "settings")])


if __name__ == "__main__":
    unittest.main()
