"""Lining up work: which tickets a plan may cover, what of the model's answer is filed, and how often it is asked."""
import unittest

from pushboat.belt import FILED
from pushboat.ticket import not_ready, parts
from tests.belt_world import Case


class LineUp(Case):
    def setUp(self):
        super().setUp()
        self.w.settings.line_up = True

    def planned(self, *covers, **more):
        return {"title": "Capitals are right", "covers": list(covers), "note": "One cause.", "lines": 300, "files": 8, **more}

    def says(self, *tickets, why="The rest needs you.", decide=()):
        self.w.answer_of_plan = {"tickets": list(tickets), "decide": list(decide), "why": why}

    def offered(self):
        return set(self.w.plans[-1]) if self.w.plans else set()

    def blockers(self, key):
        return self.w.made[key].ticket.blockers

    def covers(self, key):
        body = next(f["body"] for f in self.w.filed if f["key"] == key)
        return [line.split()[1].strip("#:") for line in body.splitlines() if line.startswith("#### ")]

    def test_work_left_in_the_backlog_becomes_a_ticket_that_starts_at_the_next_sweep(self):
        for key in ("1", "2"):
            self.w.idea(key)
        self.says(self.planned("1", "2"))
        self.sweep()
        body = self.w.filed[0]["body"]
        said = parts(body)
        self.assertEqual((said["goal"], said["where"]), ("Capitals are right", "One cause."))
        self.assertTrue(said["done"] and said["check"])
        self.assertEqual(not_ready(self.w.made["900"].ticket, self.w.settings), "")
        for part in ("Expected size: 300 lines, 8 files", "#### #2: The work of 2\n\n> What is wrong in 2."):
            self.assertIn(part, body)
        self.assertFalse(body.startswith(FILED))
        self.assertEqual(self.w.loose, {})
        self.assertEqual(self.rows("plan"), [("-", "lined up #900; left: The rest needs you.")])
        self.sweep()
        self.assertEqual(self.w.starts, ["900"])

    def test_it_is_off_until_the_owner_switches_it_on(self):
        self.w.settings.line_up = False
        self.w.idea("1")
        self.says(self.planned("1"))
        self.sweeps(3)
        self.assertEqual((self.w.plans, self.w.filed), ([], []))

    def test_a_ready_ticket_that_may_not_start_is_offered_too(self):
        self.w.ready("1", unfit="too big to start")
        self.says(self.planned("1"))
        self.sweeps(2)
        self.assertEqual(self.w.starts, ["900"])

    def test_a_ticket_not_yet_sorted_is_offered(self):
        self.w.idea("1", state="unsorted")
        self.says()
        self.sweep()
        self.assertEqual(self.offered(), {"1"})

    def test_a_ticket_gets_the_highest_priority_of_those_it_covers_and_none_counts_as_medium(self):
        for key, priority in zip("12345", (4, 2, 0, 4, 0)):
            self.w.idea(key, priority=priority)
        self.says(self.planned("1", "2"), self.planned("3", "4"), self.planned("5"))
        self.sweep()
        self.assertEqual([f["priority"] for f in self.w.filed], [2, 3, 3])

    def test_a_ticket_with_a_hold_label_is_not_offered(self):
        self.w.settings.hold_labels = ["needs-you", "Needs design"]
        self.w.idea("1")
        self.w.idea("2", labels=frozenset({"needs design"}))
        self.w.idea("3", labels=frozenset({"Needs-You"}))
        self.says()
        self.sweep()
        self.assertEqual(self.offered(), {"1"})

    def test_a_ticket_that_waits_for_another_is_not_offered(self):
        self.w.idea("1")
        self.w.idea("2", blockers=("30",))
        self.says()
        self.sweep()
        self.assertEqual(self.offered(), {"1"})

    def test_a_ticket_someone_works_on_or_a_plan_took_or_an_agent_may_not_read_is_not_offered(self):
        self.w.idea("1")
        self.w.running("2", state="backlog")
        self.w.taken("3", "stopped: by hand", state="backlog")
        self.w.taken("4", state="backlog", pr={}).run = None
        self.w.idea("5")
        self.w.covered = {"5"}
        self.w.idea("6", distrust="someone without write access edited it")
        self.says()
        self.sweep()
        self.assertEqual(self.offered(), {"1"})

    def test_tickets_that_need_a_decision_first_are_named_and_not_filed(self):
        for key in ("1", "2", "3"):
            self.w.idea(key)
        self.says(self.planned("1"), decide=["2", "#3", "404"])
        self.sweep()
        self.assertEqual(len(self.w.filed), 1)
        self.assertEqual(set(self.w.loose), {"2", "3"})
        self.assertIn("need a decision first: #2, #3", self.rows("plan")[0][1])

    def test_when_nothing_is_lined_up_the_record_counts_what_was_left_out(self):
        self.w.idea("1")
        self.w.idea("2", labels=frozenset({"needs-you"}))
        self.w.idea("3", blockers=("30",))
        self.says()
        self.sweep()
        self.assertIn("(left out: 1 carries a hold label, 1 waits for another issue)", self.rows("plan")[0][1])

    def test_a_ticket_the_code_may_not_start_is_not_filed(self):
        for bad in ({"covers": ["77"]}, {"covers": []}, {"lines": 601}, {"files": 26}, {"lines": 0}, {"files": 0}):
            with self.subTest(bad):
                self.setUp()
                self.w.idea("1")
                self.says({**self.planned("1"), **bad})
                self.sweep()
                self.assertEqual((self.w.filed, set(self.w.loose)), ([], {"1"}))

    def test_a_plan_is_offered_80_tickets_at_most_and_files_6_at_most(self):
        for number in range(1, 91):
            self.w.idea(str(number))
        self.says(*(self.planned(str(n)) for n in range(1, 9)))
        self.sweep()
        self.assertEqual((len(self.w.plans[0]), len(self.w.filed)), (80, 6))

    def test_a_ticket_goes_in_one_new_ticket_and_one_waits_for_the_one_it_names(self):
        self.w.idea("1")
        self.w.idea("2")
        self.says(self.planned("1"), self.planned("1", "2", after=["#1", "404"]))
        self.sweep()
        self.assertEqual((self.covers("900"), self.covers("901"), self.blockers("901")), (["1"], ["2"], ("900",)))

    def test_the_numbers_in_after_still_name_the_same_tickets_when_one_is_dropped(self):
        for key in ("1", "2", "3"):
            self.w.idea(key)
        self.says(self.planned("1", lines=601), self.planned("1"), self.planned("2", after=["#2"]),
                  self.planned("3", after=["#1", "#4"]))
        self.sweep()
        self.assertEqual([self.blockers(k) for k in ("900", "901", "902")], [(), ("900",), ()])

    def test_an_answer_with_a_field_missing_files_nothing(self):
        for field in ("title", "covers", "note", "lines", "files"):
            with self.subTest(field):
                self.setUp()
                self.w.idea("1")
                self.w.idea("2")
                second = self.planned("2")
                del second[field]
                self.says(self.planned("1"), second)
                self.sweep()
                self.assertEqual((self.w.filed, set(self.w.loose)), ([], {"1", "2"}))
                self.assertIn(f"the plan gave no readable {field}", self.rows("plan")[0][1])

    def test_nothing_is_made_to_wait_for_a_ticket_that_may_never_end(self):
        self.w.idea("1")
        self.w.taken("20", "stopped: by hand").held = True
        self.w.ready("21", held=True)
        self.w.ready("22")
        self.w.ready("23", blockers=("21",))
        self.w.ready("24", blockers=("22",))
        self.says(self.planned("1", after=["20", "21", "22", "23", "24"]))
        self.sweep()
        self.assertEqual(self.blockers("900"), ("22", "24"))

    def test_three_tickets_in_line_need_no_plan(self):
        self.w.others = {"x"}
        self.w.settings.lanes = 1
        for key in "1234":
            self.w.ready(key)
        self.w.idea("9")
        self.says(self.planned("9"))
        self.sweeps(2)
        self.assertEqual((self.w.plans, self.w.filed), ([], []))
        self.w.others, self.w.settings.lanes = set(), 2
        self.sweeps(2)
        self.assertEqual(len(self.w.filed), 1)

    def test_when_nothing_fits_it_asks_again_only_when_the_waiting_tickets_change(self):
        self.w.idea("1")
        self.says()
        self.sweeps(30)
        self.assertEqual(len(self.w.plans), 1)
        self.w.idea("2")
        self.sweep()
        self.assertEqual(len(self.w.plans), 2)

    def test_a_plan_that_fails_is_tried_again_after_half_an_hour(self):
        self.w.idea("1")
        self.w.answer_of_plan = {}
        self.sweeps(6)
        self.assertEqual((len(self.w.plans), self.w.filed), (1, []))
        self.assertIn("lining up work failed", self.rows("plan")[0][1])
        self.says(self.planned("1"))
        self.sweep()
        self.assertEqual(len(self.w.filed), 1)

    def test_a_backlog_that_cannot_be_read_is_recorded_once_in_half_an_hour(self):
        self.w.idea("1")
        for _ in range(3):
            self.w.fail["backlog"] = ValueError("no")
            self.sweep()
        self.assertEqual(len(self.rows("plan")), 1)

    def test_a_pause_lines_nothing_up(self):
        self.w.idea("1")
        self.w.pause = True
        self.says(self.planned("1"))
        self.sweeps(3)
        self.assertEqual(self.w.plans, [])


if __name__ == "__main__":
    unittest.main()
