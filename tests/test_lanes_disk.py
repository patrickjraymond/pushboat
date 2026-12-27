"""The disk the lanes are on: chosen from the connected ones, and nothing starts or is written while it is away."""
import json
import os
import shutil
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from pushboat import health, lanes, logs, mac
from pushboat import settings as places
from pushboat.page import state as page
from tests import test_setup
from tests.test_runner import Case


class Disks:
    """Stand-ins for /Volumes. A disk is connected while its folder holds the mark; a folder alone is a leftover."""

    def __init__(self, root):
        self.root = Path(root) / "Volumes"
        self.root.mkdir()
        (self.root / "Macintosh HD").symlink_to("/")
        self.plug("Dev")

    def plug(self, name):
        (self.root / name).mkdir(exist_ok=True)
        (self.root / name / ".mounted").write_text("")

    def pull(self, name):
        shutil.rmtree(self.root / name)

    def listed(self):
        found = [{"name": "Dev", "free": 642, "total": 1000}] if (self.root / "Dev/.mounted").exists() else []
        return [{"name": "Macintosh HD", "free": 21, "total": 500}, *found]

    @contextmanager
    def standing_in(self):
        with mock.patch.object(places, "VOLUMES", self.root), \
                mock.patch.object(places, "mounted", lambda disk: (Path(disk) / ".mounted").exists()), \
                mock.patch.object(lanes, "connected_disks", self.listed):
            yield

    def lanes(self):
        return self.root / "Dev" / "pushboat-lanes"


def stand_in(case):
    tmp = tempfile.TemporaryDirectory()
    case.addCleanup(tmp.cleanup)
    disks = Disks(Path(tmp.name).resolve())
    patch = disks.standing_in()
    patch.__enter__()
    case.addCleanup(patch.__exit__, None, None, None)
    return disks


class Choosing(test_setup.Case):
    def setUp(self):
        super().setUp()
        self.disks = stand_in(self)

    def disk(self):
        return self.program.setup()["disk"]

    def test_setup_offers_the_connected_disks_with_their_free_space(self):
        self.assertEqual(self.disk(), {"value": "", "choices": [["", "Macintosh HD, 21 GB free"], ["Dev", "Dev, 642 GB free"]]})

    def test_another_disk_means_the_lanes_folder_at_its_top_and_the_startup_disk_means_todays_place(self):
        today = places.lanes_home()
        page_ = self.press(disk="Dev")
        self.assertEqual(places.load().lanes_folder, str(self.disks.lanes()))
        self.assertEqual(places.lanes_home(), self.disks.lanes())  # read from the file, as the command line does
        self.assertEqual(self.disk()["value"], "Dev")
        self.assertFalse(self.disks.lanes().exists())
        self.press(disk="")
        self.assertEqual((places.load().lanes_folder, places.lanes_home()), ("", today))
        self.assertNotIn("connect", " ".join(page_["needs"]))

    def test_only_a_disk_from_the_list_is_taken_and_no_path_from_the_page(self):
        for name in ("Nowhere", "Macintosh HD", "/tmp", "Dev/../x", ".."):
            with self.assertRaisesRegex(ValueError, "from the list", msg=name):
                self.press(disk=name)
        for name, value in (("lanes_folder", "/tmp/x"), ("lanes_disk", "/tmp/x"), ("lanes_disk", 3)):
            with self.assertRaises(ValueError, msg=(name, value)):
                self.program.do({"set": {name: value}}, "you")
        for typed in ("/tmp/x", str(self.disks.root / "Dev" / "other"), str(self.disks.root / "Dev")):
            with self.assertRaises(ValueError, msg=typed):
                self.program.change(lanes_folder=typed)
        self.assertEqual(places.load().lanes_folder, "")

    def test_the_settings_view_moves_them_too_and_is_told_the_disks(self):
        self.program.disks = self.disks.listed()
        self.program.publish()
        self.assertEqual(self.program.state()["settings"]["lane_disk"],
                         {"value": "", "choices": [["", "Macintosh HD, 21 GB free"], ["Dev", "Dev, 642 GB free"]]})
        self.program.do({"set": {"lanes_disk": "Dev"}}, "you")
        self.assertEqual(places.lanes_home(), self.disks.lanes())

    def test_it_does_not_move_while_a_lane_is_held(self):
        with lanes.held() as record:
            record["1"] = "7"
        with self.assertRaisesRegex(ValueError, "Stop the running issues first"):
            self.press(disk="Dev")
        self.assertEqual(places.load().lanes_folder, "")

    def test_a_chosen_disk_that_is_away_is_said_and_setup_waits_for_it(self):
        self.press(disk="Dev")
        self.disks.pull("Dev")
        self.assertEqual(self.button("The disk with the working copies")["k"], "no")
        self.assertIn(["Dev", "Dev, not connected"], self.disk()["choices"])
        self.assertIn("connect the disk with the working copies", self.program.setup()["needs"])
        self.press(disk="")  # the way out when a disk is gone for good
        self.assertEqual(places.load().lanes_folder, "")


class Away(Case):
    def scene_on_dev(self, **how):
        scene = self.scene(**how)
        self.disks = stand_in(self)
        scene.settings = scene.settings.change(lanes_folder=str(self.disks.lanes()))
        places.save(scene.settings)
        scene.world.settings = scene.settings
        return scene

    def headline(self, s):
        hold = s.world.hold(s.now)
        return page.headline(0, False, hold["kind"], 0, 3, 0, 0) if hold else None

    def test_lanes_are_made_on_the_chosen_disk(self):
        s = self.scene_on_dev()
        key = s.ticket(write=["hang"])
        s.until(lambda: s.runs(key) == 1)
        self.assertEqual(lanes.folder(1), self.disks.lanes() / "larkspur__birdlist.noindex" / "lane-1")
        self.assertTrue((lanes.folder(1) / "a.txt").exists())
        self.assertFalse((s.tmp / "lanes").exists())
        (s.tmp / f"go-{key}").write_text("")
        s.until(lambda: s.done(key))

    def test_nothing_starts_and_no_folder_is_made_until_the_disk_is_back(self):
        s = self.scene_on_dev()
        key = s.ticket()
        self.disks.pull("Dev")
        (self.disks.root / "Dev").mkdir()  # a leftover folder of the same name is not the disk
        for _ in range(4):
            s.step()
        self.assertEqual((s.runs(key), lanes.holders(), list((self.disks.root / "Dev").iterdir())), (0, {}, []))
        self.assertEqual(s.world.disk_free(), 0)
        self.assertEqual(s.world.hold(s.now)["kind"], "lanes")
        self.assertEqual(self.headline(s)["rest"], "The disk with the lanes is not connected.")
        self.disks.plug("Dev")
        s.until(lambda: s.done(key))

    def test_a_running_lane_holds_and_a_stopped_one_is_saved_when_the_disk_is_back(self):
        s = self.scene_on_dev()
        key = s.ticket(write=["uncommitted hang"])
        s.until(lambda: s.runs(key) == 1)
        away = self.disks.root.parent / "unplugged"
        (self.disks.root / "Dev").rename(away)
        for _ in range(3):
            s.step()
        self.assertEqual((s.result(key), s.runs(key)), ("", 1))
        s.press(key, "stop")
        s.step()
        self.assertEqual(lanes.holders(), {1: key})
        s.world.save_left_work()
        self.assertEqual(lanes.holders(), {1: key})
        away.rename(self.disks.root / "Dev")
        s.step()
        self.assertEqual(lanes.holders(), {})
        self.assertIn(f"half-{key}.txt", lanes.in_repo("ls-tree", "--name-only", f"pushboat/{key}").stdout)


    def unplug_in_the_middle(self, s, key, role):
        """The disk goes while this agent is at work and is back a few minutes later. Then the agent ends."""
        away = self.disks.root.parent / "unplugged"
        (self.disks.root / "Dev").rename(away)
        for _ in range(3):
            s.step()
        away.rename(self.disks.root / "Dev")
        (s.tmp / f"go-{key}").write_text("")

    def test_a_turn_that_the_disk_cut_off_does_not_count_and_its_work_is_not_taken_for_tested(self):
        s = self.scene_on_dev()
        key = s.ticket(write=["commit notdone", "uncommitted hang notdone", "commit"])
        s.until(lambda: s.runs(key) == 2)
        self.unplug_in_the_middle(s, key, "write")
        s.until(lambda: s.done(key))
        self.assertEqual((s.runs(key), s.runs(key, "review"), len(s.hub.data.pulls)), (3, 1, 1))  # a writer again before the check
        told = s.brief(key, n=2)
        self.assertIn("The disk with your folder was disconnected in the middle of the last run.", told)
        self.assertIn("Work saved from a run that was cut off", told)
        self.assertIn("Point 1 (part, by the writer): the second half", told)  # it was the second turn, so this one still is

    def test_a_review_that_the_disk_cut_off_is_made_again(self):
        s = self.scene_on_dev()
        key = s.ticket(review=["hang pass", "pass"])
        s.until(lambda: s.runs(key, "review") == 1)
        self.unplug_in_the_middle(s, key, "review")
        s.until(lambda: s.done(key))
        self.assertEqual((s.runs(key), s.runs(key, "review")), (1, 2))


class Said(unittest.TestCase):
    def test_the_checkup_says_the_disk_is_not_connected(self):
        rows = health.checkup(health.Facts(lanes_disk_away="Dev", disk_floor_gb=15))
        row, = [r for r in rows if r["head"] == "The disk with the lanes is not connected."]
        self.assertEqual((row["k"], row["text"]), ("no", "Nothing starts until Dev is connected again."))

    def test_the_startup_disk_is_told_apart(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        disks = Disks(tmp.name)
        self.assertEqual((mac.startup("Macintosh HD", disks.root), mac.startup("Dev", disks.root)), (True, False))

    def test_the_logs_of_lanes_on_another_disk_are_not_counted_as_chats(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name in ("-Volumes-Work-drive-pushboat-lanes-lane-2", "-Volumes-Dev-pushboat-lanes-me--birds-noindex-lane-1",
                     "-Volumes-Dev-pushboat-lanes-me--birds-lane-1", "-Users-me-project"):
            (Path(tmp.name) / name).mkdir()
            (Path(tmp.name) / name / "a.jsonl").write_text("{}\n")
        reader = logs.ChatReader(None, root=tmp.name)
        self.assertEqual([Path(p).parent.name for p, _ in reader.files()], ["-Users-me-project"])


if __name__ == "__main__":
    unittest.main()
