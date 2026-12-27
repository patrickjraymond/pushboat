import os
import tempfile
import unittest
from unittest import mock

from pushboat import mac

TABLE = """\
  10    1  50.0  1048576
  11   10 150.0  1048576
  12   11  10.0        0
  20    1  30.0  2097152
"""


def sampler(**probes):
    counter = iter(range(100))

    def read_ticks():
        i = next(counter)
        return [(i * 50, i * 100), (i * 10, i * 100)]
    fake = {"ticks": read_ticks, "memory": lambda: 12.0, "warmth": lambda: 1, "strain": lambda: "fine",
            "taken": lambda trees: {"Lane 1": [10.0, 2.0], "Check 1": [5.0, 1.0]}}
    return mac.Sampler(**{**fake, **probes})


class ThisMac(unittest.TestCase):
    def test_a_lane_takes_what_everything_it_started_takes(self):
        found = mac.shares({"Lane 1": 10, "Lane 2": 99}, TABLE, count=10)
        self.assertEqual(found, {"Lane 1": [21.0, 2.0], "Lane 2": [0.0, 0.0]})

    def test_load_is_the_busy_part_of_the_time_between_two_readings(self):
        self.assertEqual(mac.loads([(10, 100), (0, 100)], [(60, 200), (0, 200)]), [50.0, 0.0])
        self.assertIsNone(mac.loads(None, [(1, 2)]))

    def test_memory_in_use_is_read_from_vm_stat(self):
        text = ("Mach Virtual Memory Statistics: (page size of 1048576 bytes)\nPages wired down: 1024.\n"
                "Anonymous pages: 3072.\nPages purgeable: 1024.\nPages occupied by compressor: 1024.\n")
        with mock.patch.object(mac, "output", return_value=text):
            self.assertEqual(mac.memory_used(), 4.0)
        with mock.patch.object(mac, "output", return_value=None):
            self.assertIsNone(mac.memory_used())

    def test_ten_second_readings_become_one_sample_for_five_minutes(self):
        s = sampler()
        self.assertEqual([s.take(at, {}) for at in (600, 610, 890)], [None, None, None])
        sample = s.take(900, {})
        self.assertEqual((sample.at, sample.cpu_lanes, sample.cpu_checks, sample.cpu_other), (600, 10.0, 5.0, 15.0))
        self.assertEqual((sample.mem_lanes, sample.mem_checks, sample.mem_other, sample.heat), (2.0, 1.0, 9.0, 1))
        self.assertEqual(sample.who, {"Check 1": [5.0, 1.0], "Lane 1": [10.0, 2.0]})

    def test_a_reading_that_fails_is_left_out(self):
        values = iter([10.0, None, 14.0])
        s = sampler(memory=lambda: next(values), warmth=lambda: None)
        for at in (600, 610, 620):
            s.take(at, {})
        self.assertEqual(s.sample().mem_other, 9.0)  # 10 and 14 GB, less the 3 of the lane and the check
        self.assertNotIn("heat", s.latest)

    def test_no_sample_is_made_up_when_memory_was_never_read(self):
        s = sampler(memory=lambda: None)
        s.take(600, {})
        s.take(610, {})
        self.assertIsNone(s.sample())

    def test_disks_that_share_their_space_are_listed_once(self):
        with tempfile.TemporaryDirectory() as folder:
            os.mkdir(os.path.join(folder, "A"))
            os.mkdir(os.path.join(folder, "B"))
            (disk,) = mac.disks(folder)
            self.assertEqual(disk["name"], "A")
            self.assertLessEqual(disk["free"], disk["total"])

    def test_a_disk_finder_does_not_show_is_left_out(self):
        with tempfile.TemporaryDirectory() as folder:
            os.mkdir(os.path.join(folder, "Birds 2"))
            os.mkdir(os.path.join(folder, "A Recovery"))
            said = (f"/dev/disk3s3 on {folder}/A Recovery (apfs, local, journaled, nobrowse)\n"
                    f"/dev/disk5s1 on {folder}/Birds 2 (apfs, local, nodev, journaled)\n")
            with mock.patch.object(mac, "output", lambda *command: said):
                self.assertEqual([d["name"] for d in mac.disks(folder)], ["Birds 2"])

    def test_how_many_lanes_a_mac_is_enough_for(self):
        self.assertEqual(mac.enough(10, 32, 400), {"lanes": 4, "checks": 2})
        self.assertEqual(mac.enough(8, 16, 400), {"lanes": 2, "checks": 1})
        self.assertEqual(mac.enough(4, 8, 5), {"lanes": 1, "checks": 1})
        self.assertEqual(mac.enough(64, 512, 4000), {"lanes": 8, "checks": 4})


if __name__ == "__main__":
    unittest.main()
