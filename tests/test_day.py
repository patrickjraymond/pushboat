"""A whole made-up day under the real belt: what happens to every ticket, and what never happens."""
import tempfile
import unittest
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from pushboat.belt import Belt
from pushboat.fakes.world import FakeWorld, Script
from pushboat.prompts import buttons
from pushboat.settings import Settings
from pushboat.shapes import Ticket

START = datetime.fromisoformat("2026-12-21T00:00:00-08:00")
BODY = "## Goal\nSomething a person can see.\n"
LANES, CHECKS = 3, 2

SCRIPTS = {
    "3": Script(fails=1), "4": Script(blocks=1), "5": Script(silent=True), "6": Script(over=True),
    "7": Script(protected=True), "8": Script(fails=99, write=8, check=2), "9": Script(protected=True, write=35), "12": Script(write=70),
}
# minute of the day: the tickets marked ready then
MARKED = {0: range(1, 7), 90: range(7, 11), 300: range(11, 17), 600: range(17, 25), 900: range(25, 31), 1200: range(31, 34)}


class Day:
    def __init__(self, home):
        tickets = [Ticket(str(n), f"Issue {n}", BODY, priority=1 + n % 4, created=f"2026-12-01T{n:04}")
                   for n in range(1, 34)]
        tickets += [Ticket("34", "No goal", "", state="ready"),
                    Ticket("35", "Waits", BODY, blockers=("34",), state="ready")]
        settings = Settings(lanes=LANES, checks=CHECKS, merge="protected")
        self.world = FakeWorld(home, settings, START, tickets, SCRIPTS)
        self.belt = Belt(home, self.world, START)
        self.most_lanes = self.most_checks = 0
        self.asked = []

    def sweep(self):
        self.belt.now = self.world.now
        self.belt.sweep()
        self.most_lanes = max(self.most_lanes, len(self.world.lanes))
        self.most_checks = max(self.most_checks, sum(lane.step == "check" for lane in self.world.lanes.values()))

    def answer(self):
        """The owner looks every half hour and takes the first button, except where the same stop came back."""
        for key, ask in list(self.world.questions.items()):
            if any(a.key == key for a in self.world.pressed):
                continue
            word = "park" if ask["kind"] == "stuck" else buttons(ask["kind"])[0][1]
            self.asked.append(ask["kind"])
            self.world.press(key, word)

    def run(self):
        minute = 0
        while minute < 1440:
            for key in MARKED.get(minute, ()):
                self.world.mark_ready(str(key))
            if minute == 420:
                self.world.offline = True
            if minute == 450:
                self.world.offline = False
            if minute == 700:
                self.world.limit_until = self.world.now + timedelta(minutes=60)
            if minute == 1000:
                self.world.advance(timedelta(minutes=45), asleep=True)
                minute += 45
            if minute % 30 == 29:
                self.answer()
            self.sweep()
            self.world.advance()
            minute += 1
        return self


class AWholeDay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.day = Day(Path(cls.folder.name)).run()
        cls.world = cls.day.world
        cls.record = [line.split("\t") for line in (Path(cls.folder.name) / "record.tsv").read_text().splitlines()]

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def said(self, who, key, start=""):
        return [what for _, w, k, what in self.record if w == who and k == key and what.startswith(start)]

    def test_every_ticket_ends_merged_parked_or_waiting_for_a_stated_reason(self):
        units = {u.key: u for u in self.world.units()}
        for key, ticket in self.world.tickets.items():
            if ticket.state == "canceled" or key in self.world.merged or ticket.state == "done":
                continue
            if key in self.world.held:
                kept = self.day.belt.state["units"][key]
                self.assertTrue(kept["parked"] or kept["ask"]["question"], f"{key} is held with no reason")
            else:
                self.assertTrue(self.day.belt.why_waits(units[key]), f"{key} waits with no reason")
                self.assertNotIn(key, self.world.lanes)
        self.assertEqual({"34", "35"}, {k for k, u in units.items() if not u.held})
        self.assertIn("goal", self.day.belt.why_waits(units["34"]))
        self.assertEqual("Waits for #34 to merge", self.day.belt.why_waits(units["35"]))

    def test_most_of_the_day_merges_and_each_ticket_once(self):
        merges = Counter(self.world.merged)
        self.assertEqual([], [k for k, n in merges.items() if n > 1])
        self.assertGreaterEqual(len(merges), 30)
        for key in ("3", "4", "5", "7", "9"):
            self.assertIn(key, merges, f"issue {key} did not merge")
            self.assertEqual("done", self.world.tickets[key].state)

    def test_no_ticket_runs_twice_at_once(self):
        last = {}
        for key, start, end in self.world.runs:
            self.assertTrue(key not in last or last[key] is not None and last[key] <= start, f"{key} ran twice at once")
            last[key] = end

    def test_lanes_and_checks_stay_within_their_limits(self):
        self.assertEqual(LANES, self.day.most_lanes)
        self.assertLessEqual(self.day.most_checks, CHECKS)

    def test_every_start_and_end_is_in_the_record(self):
        for key, runs in Counter(run[0] for run in self.world.runs).items():
            self.assertEqual(runs, len(self.said("runner", key, "started")), key)
            ended = [run for run in self.world.runs if run[0] == key and run[2]]
            self.assertEqual(len(ended), len(self.said("runner", key, "ended: ")) - self.merged_after_a_yes(key), key)

    def merged_after_a_yes(self, key):
        """An approved merge writes its end once more, without a lane."""
        return int(key in self.world.merged and any("waits for approval" in s for s in self.said("runner", key)))

    def test_what_went_wrong_was_handled_by_the_next_step(self):
        self.assertIn("split", self.day.asked)
        self.assertIn("merge", self.day.asked)
        self.assertEqual("done", self.world.tickets["6"].state)
        self.assertNotIn("6", self.world.merged)
        self.assertIn("8", self.world.held)
        self.assertTrue(any("answered park" in s for s in self.said("owner", "8")))

    def test_the_outage_the_sleep_and_the_limit_start_nothing_and_are_recorded(self):
        self.assertTrue(any(w == "offline" for _, w, _, _ in self.record))
        self.assertTrue(any(w == "online" for _, w, _, _ in self.record))
        self.assertTrue(any(w == "slept" and "46" in what for _, w, _, what in self.record))
        for key, start, _ in self.world.runs:
            minute = (start - START).total_seconds() / 60
            self.assertFalse(420 <= minute < 450, f"{key} started while GitHub was silent")
            self.assertFalse(700 <= minute < 759, f"{key} started with the allowance reached")


if __name__ == "__main__":
    unittest.main()
