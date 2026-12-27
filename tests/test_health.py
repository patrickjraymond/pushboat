import tempfile
import time
import unittest
from pathlib import Path

from pushboat import health
from pushboat.health import Facts
from pushboat.history import History
from pushboat.shapes import Sample

NOW = 1_800_000_000 // 300 * 300 + 60.0
DAY = 86400


def samples(minutes, memory=20.0, processor=40.0, end=NOW):
    """Five-minute rows of this Mac, oldest first."""
    last = end // 300 * 300
    return tuple({"at": last - 300 * i, "cpu_lanes": processor, "cpu_checks": 0, "cpu_other": 0, "mem_lanes": memory,
                  "mem_checks": 0, "mem_other": 0} for i in reversed(range(minutes // 5)))


def facts(**more):
    return Facts(**{"now": NOW, "lanes": 6, "running": 6, "memory_gb": 32, **more})


def rows(f, head):
    return [r for r in health.checkup(f) if head in r["head"]]


class Checkup(unittest.TestCase):
    def test_nothing_is_said_about_what_is_not_known(self):
        self.assertEqual(health.checkup(Facts()), [])

    def test_full_memory_for_half_an_hour_offers_the_number_the_mac_is_enough_for(self):
        row, = rows(facts(samples=samples(40, memory=29), enough=4), "Memory")
        self.assertEqual((row["k"], row["head"], row["text"], row["fix"], row["do"]),
                         ("warn", "Memory has been nearly full for 40 minutes", "4 lanes would finish sooner than 6.",
                          "Use 4 lanes", {"fix": "lanes"}))
        self.assertEqual(health.lanes_to_use(facts(samples=samples(40, memory=29), enough=4)), 4)

    def test_full_memory_at_the_right_number_offers_one_lane_fewer(self):
        row, = rows(facts(lanes=4, running=4, samples=samples(30, memory=29), enough=4), "Memory")
        self.assertEqual(row["fix"], "Use 3 lanes")
        row, = rows(facts(lanes=1, running=1, samples=samples(30, memory=29), enough=4), "Memory")
        self.assertEqual((row["fix"], row["do"]), ("", None))

    def test_memory_is_fine_when_it_was_full_briefly_or_not_lately(self):
        for some in (samples(25, memory=29), samples(40, memory=28), samples(40, memory=29, end=NOW - 3600)):
            row, = rows(facts(samples=some), "Memory")
            self.assertEqual(row["k"], "yes")

    def test_the_disk_warns_near_its_floor_and_says_when_starts_are_refused(self):
        self.assertEqual(rows(facts(disk_free_gb=412), "Disk")[0]["text"], "412 GB free.")
        self.assertEqual(rows(facts(disk_free_gb=22), "disk")[0]["k"], "warn")
        row, = rows(facts(disk_free_gb=9, old_lanes_gb=3), "disk")
        self.assertEqual((row["k"], row["do"]), ("no", {"fix": "clean"}))

    def test_old_lane_folders_over_five_gigabytes_can_be_freed(self):
        row, = rows(facts(old_lanes_gb=36, disk_free_gb=412), "old lane folders")
        self.assertEqual((row["w"], row["head"], row["do"]), ("Can be freed", "36 GB sits in old lane folders", {"fix": "clean"}))
        self.assertEqual(rows(facts(old_lanes_gb=5), "old lane folders"), [])

    def test_a_pinned_processor_asks_for_one_lane_fewer(self):
        self.assertEqual(rows(facts(samples=samples(30, processor=95)), "processor")[0]["fix"], "Use 5 lanes")
        self.assertEqual(rows(facts(samples=samples(20, processor=95)), "processor"), [])
        self.assertEqual(rows(facts(samples=samples(30, processor=95), running=0), "processor"), [])

    def test_a_free_lane_with_waiting_tickets_gives_the_one_reason(self):
        row, = rows(facts(running=5, ready=3, idle_reason="Waits for #12 to merge"), "A lane is free")
        self.assertEqual(row["text"], "3 ready issues wait. Waits for #12 to merge.")
        self.assertEqual(rows(facts(running=5, ready=3), "A lane is free"), [])
        self.assertEqual(rows(facts(ready=3, idle_reason="x"), "A lane is free"), [])

    def test_a_limit_reached_often_or_running_out_early_is_named(self):
        self.assertIn("reached 3 times", rows(facts(limit_hits=3), "limit")[0]["head"])
        self.assertIn("run out before", rows(facts(limit_ends_early=True), "limit")[0]["head"])
        self.assertEqual(rows(facts(limit_hits=2), "limit"), [])

    def test_three_tickets_that_were_too_big_are_named(self):
        row, = rows(facts(big=("4", "7", "BIR-9")), "too big")
        self.assertTrue(row["text"].startswith("#4, #7 and BIR-9 needed"))
        self.assertEqual(rows(facts(big=("4", "7")), "too big"), [])

    def test_more_fix_rounds_than_the_week_before_are_reported(self):
        self.assertEqual(rows(facts(fixes_before=0.4, fixes_now=1.1), "fix rounds")[0]["k"], "warn")
        for before, now in ((None, 2), (1.0, 1.1), (0.0, 0.3)):
            self.assertEqual(rows(facts(fixes_before=before, fixes_now=now), "fix rounds"), [])

    def test_sleeping_during_a_run_offers_to_keep_the_mac_awake(self):
        row, = rows(facts(slept_minutes=18), "fall asleep")
        self.assertEqual((row["fix"], row["do"]), ("Keep it awake", {"fix": "awake"}))
        self.assertEqual(rows(facts(slept_minutes=18, awake=True), "Sleep")[0]["k"], "yes")
        self.assertEqual(rows(facts(slept_minutes=None), "Sleep"), [])

    def test_a_github_sign_in_that_reaches_every_repository_is_a_warning(self):
        self.assertEqual(rows(facts(github="ok", github_wide=True), "every repository")[0]["k"], "warn")
        for wide in (False, None):
            self.assertEqual(rows(facts(github="ok", github_wide=wide), "every repository"), [])

    def test_each_connection_says_whether_it_answers_and_is_signed_in(self):
        found = health.checkup(facts(github="silent", github_silent_minutes=12, claude="signed out", tracker="linear",
                                     linear="ok"))
        by = {r["head"]: r for r in found}
        self.assertEqual(by["GitHub"]["text"], "No answer for 12 minutes. It is asked again every 2 minutes.")
        self.assertEqual((by["Claude Code"]["k"], by["Claude Code"]["w"]), ("no", "Signed out"))
        self.assertEqual(by["Linear"]["k"], "yes")
        self.assertNotIn("Linear", {r["head"] for r in health.checkup(facts(linear="ok"))})

    def test_the_check_command_says_when_it_last_passed(self):
        noon = time.mktime((2026, 12, 22, 12, 0, 0, 0, 0, -1))
        row, = rows(Facts(now=noon + 9000, check_command="npm test", check_minutes=4, check_passed_at=noon), "check command")
        self.assertEqual(row["text"], "npm test takes about 4 minutes and last passed at 12:00 PM.")
        row, = rows(Facts(now=noon + 2 * DAY, check_command="npm test", check_passed_at=noon), "check command")
        self.assertEqual(row["text"], "npm test last passed on Dec 22 at 12:00 PM.")
        self.assertEqual(rows(facts(check_command=""), "check command")[0]["k"], "no")

    def test_phone_access_the_identity_and_the_lane_folder_are_checked(self):
        self.assertEqual(rows(facts(tailscale=True), "Phone")[0]["k"], "mu")
        self.assertEqual(rows(facts(tailscale=False, phone=True), "Phone")[0]["k"], "no")
        self.assertEqual(rows(facts(tailscale=True, phone=True), "Phone")[0]["k"], "warn")
        self.assertEqual(rows(facts(tailscale=True, phone=True, phone_login="a@b.c"), "Phone")[0]["k"], "yes")
        self.assertEqual(rows(facts(identity="missing"), "identity")[0]["k"], "warn")
        self.assertIn("as bird-builder", rows(facts(identity="ok", identity_name="bird-builder"), "identity")[0]["text"])
        under = str(Path.home() / "Documents" / "lanes")
        self.assertEqual(rows(facts(lanes_folder=under), "Lane folders")[0]["head"], "Lane folders sit under Documents")
        self.assertEqual(rows(facts(lanes_folder=str(Path.home() / "lanes")), "Lane folders"), [])

    def test_no_line_has_a_long_dash(self):
        everything = facts(samples=samples(40, memory=29, processor=99), disk_free_gb=1, old_lanes_gb=9, ready=1, running=5,
                           idle_reason="x", slept_minutes=1, big=("1", "2", "3"), limit_hits=5, fixes_before=0, fixes_now=2)
        said = " ".join(r["head"] + r["text"] for r in health.checkup(everything))
        self.assertNotIn("\u2014", said)
        self.assertNotIn("\u2013", said)


class FromHistory(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.history = History(Path(folder.name) / "history.db")
        self.addCleanup(self.history.db.close)

    def ticket(self, n, age, fixes):
        end = NOW - age * DAY
        self.history.put("tickets", (f"t{n}", str(n), "", "", 1, end - 60, end, "merged", "", fixes, 1, n, 0))

    def test_fix_rounds_are_compared_once_both_weeks_have_five_tickets(self):
        for n in range(5):
            self.ticket(n, 2, 2)
        self.assertEqual(health.from_history(self.history, NOW)["fixes_before"], None)
        for n in range(5, 10):
            self.ticket(n, 9, 0)
        found = health.from_history(self.history, NOW)
        self.assertEqual((found["fixes_before"], found["fixes_now"]), (0, 2))

    def test_a_limit_counts_once_for_each_window_it_was_reached_in(self):
        for day in (1, 2, 3):
            resets = NOW - day * DAY
            self.history.put("limits", (resets - 600, "session", 100, resets), (resets - 300, "session", 100, resets))
        found = health.from_history(self.history, NOW)
        self.assertEqual(found["limit_hits"], 3)

    def test_a_pace_that_ends_a_limit_before_its_reset_is_seen(self):
        self.history.put("limits", (NOW, "session", 60, NOW + 3 * 3600))  # 60 percent in two of five hours
        self.assertTrue(health.from_history(self.history, NOW)["limit_ends_early"])
        self.history.put("limits", (NOW, "session", 60, NOW + 3600))
        self.assertFalse(health.from_history(self.history, NOW)["limit_ends_early"])

    def test_a_full_memory_raises_one_question_card_that_can_be_answered(self):
        for row in samples(35, memory=29):
            self.history.put_sample(Sample(row["at"], mem_lanes=29))
        card, = health.warnings(facts(enough=4), self.history, NOW)
        self.assertEqual((card["id"], card["key"], card["head"]),
                         ("mac-memory", "", "Memory is nearly full, so checks are slower."))
        self.assertEqual(card["buttons"], [{"t": "Use 4 lanes", "do": {"fix": "lanes"}, "main": True}])
        self.assertEqual(health.warnings(facts(lanes=1, running=1), self.history, NOW), [])

    def test_a_calm_mac_raises_no_card(self):
        self.assertEqual(health.warnings(facts(), self.history, NOW), [])


if __name__ == "__main__":
    unittest.main()
