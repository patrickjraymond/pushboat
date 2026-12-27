"""Clocks and holds: how long a state may last, what counts against a ticket, and what starts and when."""
import unittest
from datetime import timedelta

from pushboat.shapes import Proof, SignedOut
from tests.belt_world import NOW, Case


class TimeLimit(Case):
    def busy(self, key="1", **more):
        """A writer whose tests run, so it is never silent."""
        return self.w.running(key, writing=True, testing=True, **more)

    def write_on(self, key="1"):
        u = self.w.made[key]
        u.writing = u.testing = True

    def test_a_ticket_is_stopped_at_its_limit_though_its_writer_was_replaced(self):
        self.busy()
        self.w.verdict = {"decision": "split", "cause": "It is three changes.", "parts": ["a", "b"]}
        self.sweeps(8)
        self.w.end("1", "died", "hung")
        self.sweep()
        self.write_on()
        self.sweeps(10)
        self.assertEqual(self.did(), (1, 0, 0))
        self.sweep()
        self.assertEqual((self.did(), self.w.made["1"].running), ((1, 1, 1), False))
        self.assertIn("over its time: 90 minutes without a pull request", self.w.stops[0][1])
        body = self.w.asks[0][1]["body"]
        self.assertEqual(body.count("90 minutes"), 1)
        self.sweeps(40)
        self.assertEqual(self.did(), (1, 1, 1))

    def test_with_a_pull_request_it_has_an_hour_more_and_the_stop_says_why(self):
        self.busy(pr={})
        self.sweeps(30)
        self.assertEqual(self.did(), (0, 0, 0))
        self.sweep()
        self.assertEqual(self.did()[1], 1)
        self.assertEqual(self.w.stops, [("1", "over its time: 150 minutes without a merge")])
        self.assertIn("over its time: 150 minutes without a merge", self.w.investigated[0][1])

    def test_a_run_still_finishing_after_its_merge_is_not_stopped(self):
        self.busy(pr={})
        self.sweeps(21)
        self.w.close_pull_request("1", after=0)
        self.w.made["1"].writing = False
        self.sweep()
        self.assertEqual((self.did(), self.w.stops), ((0, 0, 0), []))

    def test_waiting_for_a_check_or_a_review_does_not_count(self):
        self.w.running("1", testing=True, pr={})
        self.sweeps(34)
        self.assertEqual((self.did(), self.w.stops), ((0, 0, 0), []))

    def test_waiting_for_a_lane_does_not_count(self):
        self.w.settings.lanes = 1
        self.w.others = {"x"}
        self.w.taken("1")
        self.sweeps(40)
        self.assertEqual(self.did(), (0, 0, 0))
        self.w.others = set()
        self.sweep()
        self.assertEqual(self.did(), (1, 0, 0))

    def test_waiting_for_a_refused_start_does_not_count(self):
        self.w.taken("1").refusal = "the drive is not there"
        self.w.refuse["1"] = "the drive is not there"
        self.sweeps(60)
        self.assertNotIn("over its time", " ".join(state for _, state in self.w.investigated))

    def test_a_restart_the_investigation_chose_gets_one_more_limit_then_the_owner_decides(self):
        self.busy()
        self.sweeps(19)
        self.assertEqual(self.did(), (1, 1, 0))
        self.write_on()
        self.sweeps(17)
        self.assertEqual(self.did(), (1, 1, 0))
        self.sweep()
        self.assertEqual((self.did(), self.asked()), ((1, 1, 1), [("1", "split")]))
        self.w.press("1", "start")
        self.sweep()
        self.write_on()
        self.sweeps(17)
        self.assertEqual(self.did(), (2, 1, 1))

    def test_an_investigation_that_fails_starts_no_writer_and_then_asks(self):
        self.busy()
        self.w.verdict = ValueError("the answer could not be read")
        self.sweeps(19)
        self.assertEqual((self.did(), self.w.made["1"].running), ((0, 1, 0), False))
        self.sweeps(3)
        self.assertEqual((self.did(), self.asked()), ((0, 1, 1), [("1", "split")]))

    def test_a_ticket_started_by_hand_after_the_owners_answer_has_a_new_limit(self):
        self.busy()
        self.w.verdict = {"decision": "split", "cause": "c", "parts": ["a"]}
        self.sweeps(19)
        self.assertEqual(self.did(), (0, 1, 1))
        self.w.made["1"].held, self.w.made["1"].running = False, True
        self.write_on()
        self.sweeps(17)
        self.assertEqual(self.did(), (0, 1, 1))
        self.sweeps(3)
        self.assertEqual(self.did(), (0, 2, 2))

    def test_a_pause_an_outage_a_blocker_and_waiting_for_the_owner_do_not_count(self):
        def pause(on):
            self.w.pause = on

        def outage(on):
            self.w.down = on

        def owner(on):
            self.w.made["1"].held, self.w.made["1"].running = on, not on
            self.w.made["1"].writing = not on

        def blocker(on):
            self.w.block("1", *(["9"] if on else []))
            self.w.made["1"].running = self.w.made["1"].writing = not on

        for switch in (pause, outage, owner, blocker):
            with self.subTest(switch.__name__):
                self.setUp()
                self.busy()
                self.sweeps(10)
                switch(True)
                self.sweeps(30)
                switch(False)
                self.sweeps(8)
                self.assertEqual(self.did(), (0, 0, 0))
                self.sweeps(3)
                self.assertEqual(self.did()[1], 1)

    def test_sleep_does_not_count_and_is_recorded(self):
        self.busy()
        self.sweeps(10)
        self.sweep(minutes=300)
        self.assertEqual(self.did(), (0, 0, 0))
        self.assertEqual(self.rows("slept"), [("-", "300 minutes")])
        self.sweeps(8)
        self.assertEqual(self.did(), (0, 0, 0))

    def test_the_time_limit_never_outranks_a_writer_that_found_nothing_to_change(self):
        self.busy()
        self.sweeps(18)
        self.w.end("1", "nothing")
        self.sweeps(3)
        self.assertEqual((self.did(), [key for key, _ in self.w.canceled]), ((0, 0, 0), ["1"]))


class Silence(Case):
    def test_a_silent_writer_is_stopped_and_started_again_after_half_an_hour(self):
        self.w.running("1", writing=True)
        self.sweeps(6)
        self.assertEqual(self.did(), (0, 0, 0))
        self.sweep()
        self.assertEqual((self.did(), [key for key, _ in self.w.stops]), ((1, 0, 0), ["1"]))

    def test_a_writer_that_runs_a_test_or_slept_is_not_silent(self):
        for name, testing, minutes in (("testing", True, 5), ("asleep", False, 60)):
            with self.subTest(name):
                self.setUp()
                self.w.running("1", writing=True, testing=testing)
                self.sweeps(12, minutes)
                self.assertEqual(self.w.starts, [])

    def test_a_silent_writer_is_restarted_investigated_and_restarted_before_the_owner_hears(self):
        self.w.settings.limit_minutes = 120
        self.w.running("1", writing=True)
        seen = []
        for _ in range(60):
            self.sweep()
            self.w.made["1"].writing = self.w.made["1"].running
            if self.did() not in seen:
                seen.append(self.did())
        self.assertEqual(seen[:4], [(0, 0, 0), (1, 0, 0), (2, 1, 0), (3, 1, 0)])
        self.assertEqual(self.asked()[:1], [("1", "stuck")])

    def test_a_frozen_writer_is_not_taken_for_a_large_issue(self):
        self.w.settings.limit_minutes = 90
        self.w.running("1", writing=True)
        for _ in range(60):
            self.sweep()
            self.w.made["1"].writing = self.w.made["1"].running
        self.assertNotIn("split", [kind for _, kind in self.asked()])

    def test_what_waits_for_something_that_comes_by_itself_is_left_alone(self):
        self.w.running("1", pr={"checks": "waiting", "opened": NOW - timedelta(hours=3)})
        self.w.proven["1"] = Proof("test", "Being tested on GitHub")
        self.sweeps(40)
        self.assertEqual((self.w.stops, self.did()), ([], (0, 0, 0)))

    def test_a_review_that_works_goes_on_however_old_its_change_is(self):
        u = self.w.running("1", pr={"opened": NOW - timedelta(hours=2)})
        u.run.started = NOW - timedelta(hours=2)
        for minute in range(30):  # two and a half hours more, and it writes all the time
            u.written = minute
            self.sweep()
        self.assertEqual((self.w.stops, self.did()), ([], (0, 0, 0)))

    def test_with_its_change_open_a_silent_run_gets_its_next_step_after_half_an_hour_too(self):
        self.w.running("1", pr={"opened": NOW - timedelta(hours=3)})
        self.sweeps(6)
        self.assertEqual(self.did(), (0, 0, 0))
        self.sweep()
        self.assertEqual((self.did(), [key for key, _ in self.w.stops]), ((1, 0, 0), ["1"]))

    def test_a_pushed_version_with_no_check_is_acted_on_after_ten_minutes(self):
        self.w.running("1", pr={"checks": ""})
        self.sweeps(2)
        self.assertEqual(self.w.starts, [])
        self.sweep()
        self.assertEqual(self.w.starts, ["1"])


class Outages(Case):
    def test_two_hours_offline_starts_nothing_and_costs_no_ticket_a_try(self):
        self.w.settings.lanes = 3
        for key in ("1", "2", "3"):
            self.w.running(key)
        self.sweeps(3)
        self.w.down = True
        self.sweeps(12)
        self.w.end("2", "lost", "push")
        self.w.end("3", "check late", 120)
        saves = self.w.saves
        self.sweeps(12)
        self.assertEqual((self.w.starts, self.w.saves), ([], saves))
        self.w.down = False
        self.sweep()
        self.assertEqual(sorted(self.w.starts), ["2", "3"])
        self.assertGreater(self.w.saves, saves)
        self.assertEqual((len(self.rows("offline")), len(self.rows("online"))), (1, 1))
        self.w.end("2", "lost", "push")  # the free step after the outage was not a try
        self.sweep()
        self.assertEqual((self.w.starts.count("2"), self.w.investigated), (2, []))

    def test_after_an_outage_a_writer_has_half_an_hour_again_to_give_a_sign_of_life(self):
        self.w.running("1", writing=True)
        self.sweeps(3)
        for self.w.down in (True, False, True, False):
            self.sweep()
        self.assertEqual(len(self.rows("offline")), 2)
        self.sweeps(5)
        self.assertEqual(self.w.starts, [])
        self.sweeps(1)
        self.assertEqual(self.w.starts, ["1"])

    def test_a_step_cut_off_by_an_outage_is_not_a_try(self):
        self.w.taken("1", "stopped: by hand")
        self.w.cut = True
        self.sweep()
        self.assertEqual((self.rows("code"), self.w.starts), ([], []))
        self.w.cut = False
        self.sweep()
        self.assertEqual(self.did(), (1, 0, 0))

    def test_a_pause_pressed_while_offline_outlives_the_outage(self):
        self.w.ready("1")
        self.w.down = True
        self.sweep()
        self.w.pause, self.w.down = True, False
        self.sweeps(2)
        self.assertEqual((self.w.starts, self.w.pause), ([], True))

    def test_a_refused_sign_in_is_not_an_outage_so_the_beat_stops(self):
        self.w.signed_out = True
        with self.assertRaises(SignedOut):
            self.sweep()
        self.assertEqual((self.rows("offline"), (self.home / "beat").exists()), ([], False))

    def test_an_outage_still_writes_the_beat(self):
        self.w.down = True
        self.sweep()
        self.assertEqual((self.home / "beat").read_text(), self.now.isoformat())


class Holds(Case):
    def test_a_pause_stops_every_start_and_the_beat_goes_on(self):
        self.w.ready("1")
        self.w.taken("2", "stopped: by hand")
        self.w.pause = True
        self.sweeps(12)
        self.assertEqual((self.did(), self.w.pause, (self.home / "beat").read_text()), ((0, 0, 0), True, self.now.isoformat()))
        self.w.pause = False
        self.sweep()
        self.assertEqual(sorted(self.w.starts), ["1", "2"])

    def test_the_allowance_hold_stops_starts_until_it_lifts(self):
        self.w.ready("1")
        self.w.until = NOW + timedelta(minutes=12)
        self.sweeps(2)
        self.assertEqual(self.w.starts, [])
        self.sweep()
        self.assertEqual(self.w.starts, ["1"])

    def test_answers_questions_and_merges_still_happen_during_a_pause(self):
        self.w.taken("1", "waits for approval to merge: protected files", pr={})
        self.w.taken("2", "report posted")
        self.w.taken("3", "merged", pr={})
        self.w.close_pull_request("3")
        self.w.pause = True
        self.sweep()
        self.assertEqual((self.asked(), self.w.merged), ([("1", "merge"), ("2", "report")], ["3"]))
        self.w.press("1", "pick")
        self.sweep()
        self.assertEqual((self.w.approved, self.w.starts), (["1"], ["1"]))


class Starting(Case):
    def test_the_highest_priority_then_the_oldest_starts_first_up_to_the_free_lanes(self):
        self.w.ready("1", priority=3)
        self.w.ready("2", priority=2, created="2026-01-05")
        self.w.ready("3", priority=2, created="2026-01-04")
        self.sweep()
        self.assertEqual(self.w.starts, ["3", "2"])

    def test_every_free_lane_is_filled_in_one_sweep_and_none_past_the_limit(self):
        self.w.settings.lanes = 3
        for key in "12345":
            self.w.ready(key)
        self.sweep()
        self.assertEqual(self.w.starts, ["1", "2", "3"])
        self.sweeps(2)
        self.assertEqual(len(self.w.starts), 3)

    def test_no_lane_free_means_no_start(self):
        self.w.others = {"x", "y"}
        self.w.ready("1")
        self.sweeps(3)
        self.assertEqual(self.w.starts, [])

    def test_a_ticket_that_holds_a_lane_carries_on_in_it(self):
        self.w.others = {"1", "x"}
        self.w.taken("1", "review gave no verdict", pr={})
        self.sweep()
        self.assertEqual(self.w.starts, ["1"])

    def test_tickets_waiting_for_the_owner_hold_no_lane(self):
        for key in ("1", "2"):
            self.w.taken(key, "waits for approval to merge", pr={})
        self.w.ready("3")
        self.w.ready("4")
        self.sweep()
        self.assertEqual(self.w.starts, ["3", "4"])

    def test_work_already_begun_starts_before_new_work(self):
        self.w.settings.lanes = 1
        self.w.ready("1", priority=1)
        self.w.taken("2", "review gave no verdict", pr={}, priority=4)
        self.sweep()
        self.assertEqual(self.w.starts, ["2"])

    def test_a_ticket_that_may_not_start_is_left_where_it_is_and_the_queue_says_why(self):
        self.w.ready("1", unfit="no Done-when line")
        self.w.ready("2", held=True)
        self.w.ready("3", blockers=("9",))
        self.w.idea("9")
        self.w.ready("9")
        self.w.made["9"].held = True
        self.sweeps(12)
        self.assertEqual(self.did(), (0, 0, 0))
        ready, waiting, parked = self.queue()
        self.assertEqual((ready, waiting), ([], [("1", "no Done-when line"), ("3", "Waits for #9 to merge")]))
        self.assertEqual(parked, [("2", "Carries the needs-you label"), ("9", "Carries the needs-you label")])

    def test_a_ticket_with_work_already_open_carries_on(self):
        self.w.taken("1", pr={}, body="")
        self.sweep()
        self.assertEqual(self.w.starts, ["1"])

    def test_a_ticket_run_ten_days_ago_gets_its_next_step(self):
        self.w.taken("1", "stopped: by hand").run.started = NOW - timedelta(days=10)
        self.sweep()
        self.assertEqual(self.w.starts, ["1"])

    def test_a_refused_ticket_does_not_hold_back_another(self):
        self.w.ready("1", priority=1)
        self.w.ready("2")
        self.w.refuse["1"] = "no check command"
        self.sweep()
        self.assertEqual(self.w.starts, ["1", "2"])

    def test_a_held_or_blocked_ticket_that_stopped_only_waits(self):
        self.w.taken("1", "stopped: by hand").held = True
        self.w.taken("2", "stopped: by hand", blockers=("9",))
        self.w.ready("9").held = True
        self.sweeps(5)
        self.assertEqual(self.did(), (0, 0, 0))

    def test_the_queue_lists_what_starts_next_and_changes_nothing(self):
        self.w.ready("1", unfit="too big")
        self.w.ready("2")
        self.w.taken("3", "stopped: by hand")
        self.w.pause = True
        self.sweep()
        before = {p.name: p.read_bytes() for p in self.home.iterdir()}
        ready, waiting, parked = self.queue()
        self.assertEqual(({p.name: p.read_bytes() for p in self.home.iterdir()}, self.w.starts), (before, []))
        self.assertEqual((ready, parked), ([("2", "")], []))
        self.assertEqual(waiting, [("3", "Stopped: stopped: by hand"), ("1", "too big")])
        self.w.pause = False
        self.sweep()
        self.assertEqual(self.w.starts, ["3", "2"])

    def test_a_step_that_fails_is_one_line_and_the_rest_of_the_sweep_goes_on(self):
        self.w.ready("1")
        self.w.fail["save_left_work"] = OSError("the disk is full")
        self.sweep()
        self.assertEqual(self.w.starts, ["1"])
        self.assertIn(("-", "the saving left work step failed: the disk is full"), self.rows("code"))


class TheDay(Case):
    def test_one_notice_a_day_at_the_chosen_hour(self):
        told = []
        self.w.settings.day_hour = 18
        self.w.the_day = told.append
        self.now = self.now.astimezone().replace(hour=16, minute=50)
        self.sweeps(12 * 27)
        self.assertEqual(told, [0, 0])


class NothingShipping(Case):
    def test_after_three_working_hours_with_no_merge_a_stopped_ticket_is_run_again(self):
        self.w.ready("2", held=True)  # something waits all along, so the clock runs on
        self.sweep()
        self.w.taken("1").refusal = "no folder is free"
        self.w.refuse["1"] = "no folder is free"
        self.sweeps(35)
        said = [what for _, what in self.rows("code") if what.startswith("nothing merged")]
        self.assertEqual(said, [])
        self.sweeps(2)
        said = [what for _, what in self.rows("code") if what.startswith("nothing merged")]
        self.assertEqual(said, ["nothing merged in 3 working hours -> started it again"])

    def test_a_merge_starts_the_three_hours_again_also_when_the_tracker_closed_the_issue_itself(self):
        self.w.ready("1", held=True)
        self.sweeps(30)
        self.w.running("2")
        self.w.finish("2")
        self.w.merged_at = self.w.now.timestamp()
        self.sweeps(30)
        self.assertEqual([what for _, what in self.rows("code") if what.startswith("nothing merged")], [])
        self.sweeps(8)
        self.assertEqual(len([what for _, what in self.rows("code") if what.startswith("nothing merged")]), 1)

    def test_when_none_can_run_it_says_why_each_waits(self):
        self.w.ready("1", held=True)
        self.sweeps(38)
        self.assertIn(("-", "nothing merged in 3 working hours -> nothing to start again: #1: Carries the needs-you label"),
                      self.rows("code"))


class NothingMayStart(Case):
    def stuck(self):
        for key in ("1", "2", "3"):
            self.w.ready(key, unfit="too big")

    def test_it_says_once_how_many_wait_and_why(self):
        self.stuck()
        self.sweeps(12)
        self.assertEqual(self.w.notified, [("Waiting issues need something first.",
                                            "Issues marked ready that cannot start: 3. The queue says why.")])
        self.assertEqual([what.split(" -> ")[1] for _, what in self.rows("owner")],
                         ["said so; ready issues waiting: 3: #1 too big; #2 too big; #3 too big"])

    def test_it_is_not_said_again_while_the_same_tickets_wait_for_the_same_reasons(self):
        self.stuck()
        self.sweep()
        self.w.made["1"].unfit = ""
        self.w.next_ends = [("merged",)]
        self.sweeps(3)
        self.assertEqual((self.w.starts, len(self.w.notified)), (["1"], 1))

    def test_it_is_said_again_when_another_ticket_waits_or_the_reason_changed(self):
        self.stuck()
        self.sweep()
        self.w.made["2"].unfit = "no goal"
        self.sweeps(2)
        self.assertEqual(len(self.w.notified), 2)
        self.w.ready("4", unfit="too big")
        self.sweeps(2)
        self.assertEqual(len(self.w.notified), 3)

    def test_a_ticket_the_owner_was_already_asked_about_is_not_said_a_second_time(self):
        self.w.taken("1", "waits for approval to merge: You approve every merge.", pr={})
        self.sweeps(12)
        self.assertEqual(([key for key, _ in self.w.asks], self.w.notified), (["1"], []))

    def test_it_is_silent_when_all_of_it_goes_on_after_what_is_in_work(self):
        self.w.running("1", writing=True, testing=True)
        self.w.ready("2", blockers=("1",))
        self.w.ready("3", blockers=("1", "2"))
        self.sweeps(4)
        self.assertEqual((self.w.notified, self.w.starts), ([], []))
        self.w.finish("1")
        self.sweep()
        self.assertEqual((self.w.notified, self.w.starts), ([], ["2"]))

    def test_it_is_silent_when_all_of_it_waits_for_an_answer_the_owner_was_asked_for(self):
        self.w.taken("1", "waits for approval to merge: You approve every merge.", pr={})
        self.w.ready("2", blockers=("1",))
        self.sweeps(12)
        self.assertEqual(([key for key, _ in self.w.asks], self.w.notified), (["1"], []))

    def test_only_what_does_not_go_on_by_itself_is_said(self):
        self.w.running("1", writing=True)
        self.w.ready("2", blockers=("1",))
        self.w.ready("3", unfit="no goal")
        self.w.ready("4", blockers=("1", "3"))  # behind one that does not go on
        self.w.ready("5", blockers=("99",))  # nobody works on that one
        self.sweeps(6)
        self.assertEqual(self.w.notified, [("Waiting issues need something first.", "Issues marked ready that cannot start: 2. The queue says why."),
                                           ("#5 waits for #99, and nobody works on #99.", "Mark #99 ready, or take the link between them off.")])

    def test_two_that_wait_for_each_other_are_said(self):
        self.w.ready("1", blockers=("2",))
        self.w.ready("2", blockers=("1",))
        self.sweeps(5)
        self.assertEqual([title for title, _ in self.w.notified], ["#1 waits for #2, and nobody works on #2.", "#2 waits for #1, and nobody works on #1."])

    def test_it_is_silent_while_something_may_start_or_no_lane_is_free_or_nothing_is_ready(self):
        for name in ("one is due to start again", "no lane is free", "nothing is ready"):
            with self.subTest(name):
                self.setUp()
                if name != "nothing is ready":
                    self.stuck()
                if name == "one is due to start again":
                    self.w.taken("4").refusal = "no folder is free"
                if name == "no lane is free":
                    self.w.others = {"x", "y"}
                self.sweeps(2)
                self.assertEqual(self.w.notified, [])


if __name__ == "__main__":
    unittest.main()
