"""How a stopped ticket moves on: the table, the investigation, the owner's questions and answers."""
import unittest
from dataclasses import replace

from pushboat.belt import ROWS, Belt, row_for, state_of
from pushboat.settings import Rules
from pushboat.shapes import ENDINGS, Later, Offline, Run, Ticket, Unit, ending
from tests.belt_world import NOW, Case


class Table(unittest.TestCase):
    def test_every_ending_the_runner_writes_has_a_row_of_its_own(self):
        for name in ENDINGS:
            with self.subTest(name):
                unit = Unit(Ticket("1", "t"), run=Run(started=NOW, result=ending(name, "x")))
                state = state_of(unit)
                self.assertEqual(state, "ended: " + unit.result)
                self.assertIsNot(row_for(state), ROWS[-1])


class Stops(Case):
    def test_an_ending_that_one_more_run_can_settle_gets_one(self):
        for name, detail in (("no verdict", ""), ("died", "hung"), ("stopped", "you answered"), ("check late", 120),
                             ("check broken", "no disk"), ("lost", "push"), ("handoffs", ""),
                             ("conflict", "a.py"), ("base", "a.py")):
            with self.subTest(name):
                self.setUp()
                self.w.taken("1")
                self.w.end("1", name, detail)
                self.sweep()
                self.assertEqual(self.did(), (1, 1 if name == "handoffs" else 0, 0))

    def test_a_run_that_was_cut_off_is_started_again(self):
        self.w.taken("1")
        self.sweep()
        self.assertEqual(self.did(), (1, 0, 0))
        self.assertEqual(self.rows("code"), [("1", "stopped without a word -> started it again")])

    def test_a_conflict_is_settled_by_a_writer_told_to_merge_the_base_first(self):
        self.w.running("1", pr={"mergeable": "CONFLICTING", "checks": "", "base": "release"})
        self.sweep()
        self.assertEqual(self.did()[0], 0)
        self.sweep()
        self.assertEqual((self.w.starts, [key for key, _ in self.w.stops]), (["1"], ["1"]))
        self.assertIn("Merge release into the branch first", self.w.notes[0][1])

    def test_a_conflict_on_a_ticket_that_stopped_is_settled_at_once(self):
        self.w.taken("1", "review gave no verdict", pr={"mergeable": "CONFLICTING"})
        self.sweep()
        self.assertEqual(self.w.starts, ["1"])
        self.assertIn("Merge main into the branch first", self.w.notes[0][1])

    def test_a_merge_the_runner_did_not_see_is_marked_and_nothing_starts(self):
        self.w.taken("1", "stopped: the check was canceled", pr={})
        self.w.close_pull_request("1")
        self.sweep()
        self.assertEqual((self.w.merged, self.w.starts), (["1"], []))
        self.assertEqual(self.rows("code"), [("1", "merged without the runner -> told the tracker it merged")])

    def test_an_issue_whose_blocker_was_canceled_asks_once_and_does_what_the_owner_says(self):
        for word, starts in (("pick", ["2"]), ("park", [])):
            with self.subTest(word):
                self.setUp()
                self.w.ready("2", dropped=("1",))
                self.sweeps(6)
                self.assertEqual((self.w.starts, self.asked()), ([], [("2", "dropped")]))
                self.assertIn("#1 was canceled, and #2 waited for it.", self.w.asks[0][1]["body"])
                self.w.press("2", word)
                self.sweeps(3)
                self.assertEqual((self.w.starts, len(self.w.asks)), (starts, 1))

    def test_the_question_names_a_review_only_when_there_was_one(self):
        for reviews, words in (("every change", "#1 passed its check and review."), ("none", "#1 passed its check. ")):
            self.setUp()
            self.w.rules = Rules(reviews=reviews)
            self.w.taken("1", "waits for approval to merge: You approve every merge.", pr={})
            self.sweeps(2)
            self.assertIn(words, self.w.asks[0][1]["body"])

    def test_a_merge_with_a_part_missing_asks_and_the_rest_is_built_or_not_as_the_owner_says(self):
        for word, expected in (("start", (["1"], [])), ("pick", (["1"], ["1"])), ("park", ([], []))):
            with self.subTest(word):
                self.setUp()
                self.w.taken("1", "waits for approval to merge a part: Not built yet: the docs.", pr={})
                self.sweeps(3)
                self.assertEqual((self.asked(), self.w.starts), ([("1", "part")], []))
                self.assertTrue(self.w.asks[0][1]["body"].startswith("Not built yet: the docs."), self.w.asks[0][1]["body"])
                self.w.press("1", word)
                self.sweeps(2)
                self.assertEqual((self.w.starts, self.w.approved), expected)

    def test_nothing_to_change_closes_the_ticket_and_says_why(self):
        self.w.taken("1", "nothing to change")
        self.sweep()
        self.assertEqual((self.w.canceled, self.w.made["1"].ticket.state), ([("1", "The writer found nothing to change.")], "done"))  # so what waits for it goes on
        self.assertEqual(self.w.starts, [])

    def test_a_writer_that_could_not_do_it_is_looked_into_and_what_is_behind_it_waits(self):
        self.w.taken("1", "writer could not do it: Every write was refused.")
        self.w.ready("2", blockers=("1",))
        self.w.verdict = {"decision": "ask", "cause": "No file can be written.", "question": "Try again?", "pick": "Yes"}
        self.sweeps(3)
        self.assertEqual((self.did(), self.w.canceled, self.w.starts), ((0, 1, 1), [], []))

    def test_a_merge_only_the_owner_may_make_asks_once_and_goes_on_their_yes(self):
        self.w.taken("1", "waits for approval to merge: protected files", pr={})
        self.sweeps(12)
        self.assertEqual((self.did(), self.asked()), ((0, 0, 1), [("1", "merge")]))
        self.assertEqual(self.w.asks[0][1]["question"], "Merge “The work of 1”?")
        self.w.press("1", "pick")
        self.sweep()
        self.assertEqual((self.w.approved, self.w.starts, self.w.rounds, self.w.due), (["1"], ["1"], [], []))

    def test_merges_that_the_owner_approved_need_no_lane(self):
        self.w.others = {"8", "9"}
        self.w.settings.lanes = 2
        for key in ("1", "2"):
            self.w.taken(key, "waits for approval to merge: protected files", pr={})
        self.w.ready("3")
        self.sweep()
        self.w.press("1", "pick")
        self.w.press("2", "pick")
        self.sweep()
        self.assertEqual(self.w.starts, ["1", "2"])  # both go to the merge line, and no new work starts for it

    def test_a_change_to_what_the_host_runs_is_pushed_only_on_the_owners_yes(self):
        self.w.taken("1", "waits for approval to push: .github/workflows/ci.yml")
        self.sweep()
        self.assertEqual(self.asked(), [("1", "push")])
        self.assertIn(".github/workflows/ci.yml", self.w.asks[0][1]["body"])
        self.w.press("1", "pick")
        self.sweep()
        self.assertEqual((self.w.approved, self.w.starts), (["1"], ["1"]))

    def test_a_report_is_closed_on_the_owners_yes(self):
        self.w.taken("1", "report posted")
        self.sweep()
        self.assertEqual(self.asked(), [("1", "report")])
        self.w.press("1", "pick")
        self.sweep()
        self.assertEqual((self.w.merged, self.w.starts), (["1"], []))

    def test_a_pull_request_closed_unmerged_asks_whether_to_drop_the_ticket_and_starts_nothing(self):
        self.w.taken("1", "stopped: by hand", pr={})
        self.w.close_pull_request("1", "CLOSED")
        self.sweeps(20)
        self.assertEqual((self.did(), self.asked()), ((0, 0, 1), [("1", "closed")]))
        self.w.press("1", "pick")
        self.sweep()
        self.assertEqual(self.w.canceled, [("1", "Its pull request was closed.")])

    def test_an_investigation_that_asks_the_owner_waits_until_they_answer(self):
        self.w.taken("1", "merge refused: branch rules")
        self.w.verdict = {"decision": "ask", "cause": "The branch is locked.", "question": "Is the lock meant?",
                          "pick": "Unlock it."}
        self.sweeps(12)
        self.assertEqual(self.did(), (0, 1, 1))
        self.assertIn("The branch is locked.", self.w.asks[0][1]["body"])
        self.w.made["1"].held = False  # the owner took the label off in the tracker
        self.w.end("1", "merge refused", "branch rules")
        self.sweeps(3)
        self.assertEqual(self.w.starts, ["1"])

    def test_a_result_nobody_planned_for_is_investigated_once_and_its_kind_recorded_once(self):
        for key in ("1", "2"):
            self.w.taken(key)
            self.w.made[key].run.result = f"blown up on {key}"
        self.sweeps(3)
        self.assertEqual([key for key, _ in self.w.investigated], ["1", "2"])
        self.assertEqual(self.w.notes, [("1", "fix the typo"), ("2", "fix the typo")])
        self.assertEqual(self.rows("kind"), [("1", "ended: blown up on N")])
        self.assertEqual((self.w.filed, self.w.asks), ([], []))

    def test_an_investigation_that_fails_goes_to_the_owner_after_one_more_round(self):
        self.w.taken("1", "merge refused: branch rules")
        self.w.verdict = ValueError("the answer could not be read")
        self.w.next_ends = [("merge refused", "branch rules")] * 9
        self.sweeps(30)
        self.assertEqual((self.did(), self.asked()), ((1, 2, 1), [("1", "stuck")]))
        self.assertIn("failed: the answer could not be read", self.rows("investigation")[0][1])

    def test_a_filed_fix_is_never_given_a_fix_of_its_own(self):
        self.w.taken("1", "merge refused: branch rules", body="Filed by Pushboat. 2 waits for it.")
        self.w.verdict = {"decision": "fix", "cause": "c", "title": "t", "body": "b"}
        self.w.next_ends = [("merge refused", "branch rules")] * 9
        self.sweeps(30)
        self.assertEqual((self.w.filed, self.asked()), ([], [("1", "stuck")]))

    def test_a_filed_fix_blocks_the_ticket_until_it_merges(self):
        self.w.taken("1", "merge refused: branch rules")
        self.w.verdict = {"decision": "fix", "cause": "a fault here", "title": "Mend it", "body": "The evidence"}
        self.w.at_work("900")
        self.sweeps(12)
        self.assertEqual(([f["title"] for f in self.w.filed], self.w.made["1"].ticket.blockers), (["Mend it"], ("900",)))
        self.assertIn("#1 waits for it.", self.w.filed[0]["body"])
        self.assertEqual(self.w.starts, ["900"])
        self.w.finish("900")
        self.sweep()
        self.assertEqual(self.w.starts, ["900", "1"])

    def test_a_refused_start_is_tried_twelve_times_then_investigated_then_asked(self):
        self.w.ready("1").refusal = "no folder is free"
        self.w.refuse["1"] = "no folder is free"
        self.sweeps(100)
        self.assertEqual((self.did(), self.asked()), ((27, 2, 1), [("1", "stuck")]))


class Answers(Case):
    def asked_choice(self, **more):
        self.w.taken("1", "merge refused: branch rules", **more)
        self.w.verdict = {"decision": "ask", "cause": "Two readings.", "question": "Should it say comma?",
                          "pick": "Keep the word."}
        self.sweeps(2)
        self.assertEqual(self.did(), (0, 1, 1))

    def test_the_question_is_kept_with_its_pick_and_cause_and_the_queue_leaves_it_to_the_questions(self):
        self.asked_choice()
        ask = self.w.asks[0][1]
        self.assertEqual((ask["kind"], ask["question"], ask["pick"]), ("choice", "Should it say comma?", "Keep the word."))
        self.assertIn("Two readings.", ask["body"])
        self.assertEqual(self.queue(), [[], [], []])

    def test_start_runs_it_again_and_clears_the_question(self):
        self.asked_choice(pr={})
        self.w.press("1", "start")
        self.sweep()
        self.assertEqual((self.w.starts, self.w.made["1"].held, self.w.rounds, self.w.due), (["1"], False, [], []))
        self.assertIn(("1", "answered start"), self.rows("owner"))

    def test_the_recommended_answer_reaches_the_writer_with_one_more_fix_round(self):
        self.asked_choice(pr={})
        self.w.press("1", "pick")
        self.sweep()
        self.assertIn("Their choice: Keep the word.", self.w.notes[-1][1])
        self.assertEqual((self.w.starts, self.w.rounds), (["1"], ["1"]))

    def test_an_answer_cut_off_by_an_outage_is_tried_again_and_grants_one_round(self):
        self.asked_choice(pr={})
        self.w.press("1", "pick")
        self.w.fail["unpark"] = Offline("the tracker does not answer")
        self.sweep()
        self.assertEqual((self.w.rounds, self.w.starts, len(self.w.due)), ([], [], 1))
        self.sweeps(2)
        self.assertEqual((self.w.rounds, self.w.starts, self.w.due), (["1"], ["1"], []))

    def test_park_on_one_that_began_since_the_page_showed_it_stops_it(self):
        self.w.running("1", writing=True)
        self.w.press("1", "park")
        self.sweeps(3)
        self.assertEqual((self.w.stops, self.w.starts, self.w.parked), ([("1", "stopped by you")], [], ["1"]))
        self.assertEqual(self.queue()[2], [("1", "Stopped by you, work saved")])

    def test_park_leaves_it_alone_until_start_is_pressed(self):
        self.asked_choice()
        self.w.press("1", "park")
        self.sweeps(24)
        self.assertEqual((self.did(), self.w.made["1"].held), ((0, 1, 1), True))
        self.assertEqual(self.queue()[2], [("1", "Parked by you on Mar 2")])
        self.w.press("1", "start")
        self.sweep()
        self.assertEqual((self.w.starts, self.queue()[2]), (["1"], []))

    def test_holding_a_merge_leaves_its_pull_request_open(self):
        self.w.taken("1", "waits for approval to merge: protected files", pr={})
        self.sweep()
        self.w.press("1", "park")
        self.sweep()
        self.assertEqual(self.queue()[2], [("1", "Held by you. Continue asks about the merge again")])
        self.assertEqual(self.w.approved, [])

    def test_a_merge_that_is_sent_back_gets_a_writer_with_a_note_and_one_that_is_continued_does_not(self):
        for word, notes in (("start", 1), ("back", 0)):
            with self.subTest(word):
                self.setUp()
                self.w.taken("1", "waits for approval to merge: protected files", pr={})
                self.sweep()
                self.w.press("1", word)
                self.sweep()
                self.assertEqual((self.w.starts, sum(key == "1" for key, *_ in self.w.notes)), (["1"], notes))

    def test_when_every_lane_is_taken_a_held_merge_that_is_continued_goes_on_and_one_that_is_sent_back_waits(self):
        for word, starts in (("back", ["1"]), ("start", [])):
            with self.subTest(word):
                self.setUp()
                self.w.taken("1", "waits for approval to merge: protected files", pr={})
                self.sweep()
                if word == "back":  # the page has Continue only for what is held
                    self.w.press("1", "park")
                    self.sweep()
                for n in range(self.w.settings.lanes):
                    self.w.running(f"2{n}", writing=True)
                self.w.press("1", word)
                self.sweeps(2)
                self.assertEqual(self.w.starts, starts)

    def test_a_finished_change_that_conflicts_waits_for_a_lane_since_it_needs_a_writer(self):
        self.w.taken("1", "waits for approval to merge: protected files", pr={"mergeable": "CONFLICTING"})
        for n in range(self.w.settings.lanes):
            self.w.running(f"2{n}", writing=True)
        self.sweeps(2)
        self.assertEqual(self.w.starts, [])
        del self.w.made["20"]
        self.sweeps(2)
        self.assertEqual(self.w.starts, ["1"])

    def test_stop_ends_a_running_ticket_saves_its_work_and_parks_it(self):
        self.w.running("1", writing=True)
        self.w.press("1", "stop")
        self.sweeps(3)
        self.assertEqual((self.w.stops, self.w.starts), ([("1", "stopped by you")], []))
        self.assertEqual(self.queue()[2], [("1", "Stopped by you, work saved")])

    def test_stop_all_is_not_one_of_an_issues_tries_however_often_it_is_pressed(self):
        self.w.running("1", writing=True)
        self.sweep()
        for _ in range(4):
            self.w.pause = True
            Belt(self.home, self.w, self.now).stop_all()
            self.sweeps(2)
            self.assertFalse(self.w.made["1"].running)
            self.w.pause = False
            self.sweep()
            self.assertTrue(self.w.made["1"].running)
        self.assertEqual((self.did(), self.w.stops), ((4, 0, 0), [("1", "stopped by you")] * 4))

    def test_an_answer_on_a_ticket_that_runs_stops_that_run_first(self):
        self.w.running("1", writing=True)
        self.w.press("1", "start")
        self.sweep()
        self.assertEqual((self.w.stops, self.w.starts), ([("1", "you answered")], ["1"]))

    def test_first_puts_a_ticket_at_the_head_of_the_line(self):
        self.w.settings.lanes = 1
        self.w.others = {"x"}
        self.w.ready("1", priority=1)
        self.w.ready("2", priority=4)
        self.w.press("2", "first")
        self.sweep()
        self.assertEqual([key for key, _ in self.queue()[0]], ["2", "1"])
        self.w.others = set()
        self.sweep()
        self.assertEqual(self.w.starts, ["2"])

    def test_a_word_it_does_not_know_changes_nothing(self):
        self.asked_choice()
        self.w.press("1", "rm -rf")
        self.sweeps(3)
        self.assertEqual((self.did(), self.w.parked, self.w.due), ((0, 1, 1), [], []))

    def test_an_answer_for_a_ticket_that_is_gone_is_dropped(self):
        self.w.press("77", "start")
        self.sweep()
        self.assertEqual((self.w.due, self.w.starts, self.rows("owner")), ([], [], []))


class SharedCause(Case):
    def both_refused(self, since=("", "")):
        for key, at in zip(("1", "2"), since):
            self.w.taken(key, ready_since=at)
            self.w.end(key, "check broken", "claude")
        self.w.verdict = {"decision": "ask", "cause": "Signed out.", "question": "Sign in again?", "pick": "Sign in."}
        self.w.next_ends = [("check broken", "claude")] * 20
        self.sweeps(40)

    def test_tickets_stopped_by_one_cause_share_one_question(self):
        self.both_refused()
        self.assertEqual(len(self.w.asks), 1)
        self.assertEqual(sorted(self.w.parked), ["2"])
        self.assertTrue(self.w.made["1"].held and self.w.made["2"].held)
        self.assertIn(("2", "ended: check could not run: claude -> waits for the same answer as #1"),
                      self.rows("investigation") + self.rows("owner") + self.rows("code"))

    def test_a_shared_question_is_not_answered_by_a_mark_that_was_there_before_it(self):
        self.both_refused(since=("2026-03-02T13:00:00Z", "2026-03-02T13:30:00Z"))
        self.assertTrue(self.w.made["1"].held and self.w.made["2"].held)
        self.assertNotIn(("2", "put it back in ready, which answers the question"), self.rows("owner"))

    def test_one_answer_moves_every_ticket_that_shared_the_question(self):
        self.both_refused()
        self.w.next_ends, before = [], len(self.w.starts)
        self.w.press(self.w.asks[0][0], "start")
        self.sweep()
        self.assertEqual(sorted(self.w.starts[before:]), ["1", "2"])

    def test_tickets_stopped_by_their_own_causes_are_asked_about_one_each(self):
        for key in ("1", "2"):
            self.w.taken(key, "merge refused: branch rules")
        self.w.verdict = {"decision": "ask", "cause": "c", "question": "q", "pick": "p"}
        self.sweeps(3)
        self.assertEqual(sorted(key for key, _ in self.w.asks), ["1", "2"])


class SignedOut(Case):
    def test_one_issue_tries_again_every_ten_minutes_and_the_rest_waits(self):
        for key in ("1", "2", "3"):
            self.w.ready(key)
        self.w.settings.lanes = 3
        self.w.next_ends = [("signed out", "claude")] * 20
        self.sweep()
        self.assertEqual(len(self.w.starts), 3)  # nobody knew yet
        for _ in range(12):
            self.sweep(1)
        self.assertEqual(len(self.w.starts), 4)
        self.sweeps(8)
        self.assertLessEqual(len(self.w.starts), 8)
        self.assertEqual((self.w.asks, self.w.investigated), ([], []))
        self.assertEqual([title for title, _ in self.w.notified], ["Claude is signed out"])

    def test_the_first_that_works_again_lets_all_go_on(self):
        for key in ("1", "2"):
            self.w.taken(key)
            self.w.end(key, "signed out", "claude")
        self.sweeps(3)
        first = self.w.starts[0]
        self.w.made[first].writing = True
        self.sweeps(2)
        self.assertEqual(sorted(set(self.w.starts)), ["1", "2"])


class QuestionsThatAnswerThemselves(Case):
    def asked_together(self):
        for key in ("1", "2"):
            self.w.taken(key)
            self.w.end(key, "check broken", "no disk")
        self.w.next_ends = [("check broken", "no disk")] * 20
        self.sweeps(40)
        self.w.next_ends = []
        self.assertTrue(self.w.made["1"].held and self.w.made["2"].held)

    def test_when_the_cause_is_gone_everything_it_stopped_goes_on(self):
        self.asked_together()
        before = len(self.w.starts)
        self.w.cause_gone = lambda u, cause, since: True
        self.sweep()
        self.assertEqual(sorted(self.w.starts[before:]), ["1", "2"])

    def test_an_issue_that_the_owner_put_back_in_ready_is_an_answer(self):
        self.w.taken("1", "merge refused: branch rules")
        self.w.verdict = {"decision": "ask", "cause": "c", "question": "q", "pick": "p"}
        self.sweeps(3)
        self.assertEqual(len(self.w.asks), 1)
        u = self.w.made["1"]
        u.ticket = replace(u.ticket, state="ready", ready_since="2026-03-02T15:00:00Z")
        self.sweep()
        self.assertEqual(self.w.starts, ["1"])


class StopsOfOneKind(Case):
    def test_three_in_two_hours_are_told_once(self):
        for key in ("1", "2", "3"):
            self.w.taken(key)
            self.w.end(key, "no verdict")
        self.w.next_ends = [("no verdict",)] * 20
        self.sweeps(6)
        told = [title for title, _ in self.w.notified if "same way" in title]
        self.assertEqual(told, ["3 issues stopped in the same way"])


class SameFiles(Case):
    BODY = "## Goal\nx\n\n## Where\n{}\n"

    def test_two_issues_that_name_one_file_run_one_after_the_other(self):
        self.w.settings.lanes = 3
        self.w.ready("1", body=self.BODY.format("src/list.js and package.json"))
        self.w.ready("2", body=self.BODY.format("`src/list.js`, src/menu.js"))
        self.w.ready("3", body=self.BODY.format("src/other.js, package.json"))
        self.sweep()
        self.sweep()
        self.assertEqual(sorted(self.w.starts), ["1", "3"])
        self.assertEqual(self.queue()[1], [("2", "Waits for #1, which changes the same files")])
        self.sweeps(5)
        self.assertEqual([title for title, _ in self.w.notified], [])  # it goes on by itself, so it is no news
        self.w.finish("1")
        self.sweep()
        self.assertIn("2", self.w.starts)


class Thinking(Case):
    def test_an_issue_that_a_model_thinks_about_holds_up_no_other(self):
        self.w.settings.lanes = 2
        self.w.taken("1", "fix rounds used up: x")
        self.w.ready("2")
        self.w.verdict = Later("one minute")
        self.sweeps(3)
        self.assertEqual((self.w.starts, self.w.asks), (["2"], []))
        self.w.verdict = {"decision": "restart", "cause": "a typo", "tell": "fix it"}
        self.sweep()
        self.assertEqual(self.w.starts, ["2", "1"])


class NoRoom(Case):
    def test_a_full_disk_holds_everything_and_costs_no_try(self):
        self.w.ready("1")
        self.w.full = True
        self.sweeps(30)
        self.assertEqual((self.did(), [title for title, _ in self.w.notified]), ((0, 0, 0), ["There is no room on the disk"]))
        self.w.full = False
        self.sweep()
        self.assertEqual(self.w.starts, ["1"])


class Split(Case):
    def over(self):
        self.w.running("1", writing=True, testing=True)  # busy, so only the time limit stops it
        self.w.verdict = {"decision": "split", "cause": "It is three changes.", "parts": ["The parking", "The rest"]}
        self.sweeps(20)

    def test_the_owners_yes_files_the_parts_and_closes_the_ticket(self):
        self.over()
        self.assertEqual(self.asked(), [("1", "split")])
        self.w.press("1", "pick")
        self.sweep()
        self.assertEqual(self.w.splits, [("1", ["The parking", "The rest"])])
        self.assertIn(("1", "split into #11 and #12"), self.rows("code"))

    def test_a_split_with_no_parts_closes_nothing(self):
        self.w.running("1", writing=True, testing=True)
        self.w.verdict = ValueError("the answer could not be read")
        self.sweeps(22)
        self.assertEqual(self.asked(), [("1", "split")])
        self.w.verdict = {"decision": "restart", "cause": "c", "tell": "t"}
        self.w.press("1", "pick")
        self.sweep()
        self.assertEqual((self.w.splits, self.w.due), ([], []))
        self.assertIn(("1", "could not split it: no parts came back"), self.rows("code"))


if __name__ == "__main__":
    unittest.main()
