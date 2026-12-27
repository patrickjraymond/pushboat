"""No issue waits without a proof that what it waits for is happening: an agent that shows a sign of life, a test for exactly its commit,
a question to the owner, another issue that moves, a hold, or something that Pushboat did a moment ago."""
import os
import time
import unittest
from dataclasses import replace
from pathlib import Path

from pushboat.belt import Belt, new_unit
from pushboat.shapes import Proof
from tests import belt_world
from tests.test_runner import Case


class OfARun(Case):
    def on_github(self, **how):
        s = self.scene(check="", **how)
        s.hub.data.rules = [{"type": "required_status_checks"}]
        return s

    def writes(self, s, key, at):
        """The last sign of life of its agent. The transcript is a real file, and the clock of the scene is not."""
        os.utime(Path(s.world.runner.records[key].run.transcript), (at.timestamp(),) * 2)

    def test_an_agent_that_shows_no_sign_of_life_for_half_an_hour_is_stopped_and_a_fresh_one_goes_on(self):
        s = self.scene()
        key = s.ticket(write=["uncommitted hang", "commit"])
        s.until(lambda: s.runs(key) == 1)
        began = s.now
        self.writes(s, key, began)
        while s.runs(key) == 1 and (s.now - began).total_seconds() < 3600:
            s.step(4)
        self.assertEqual((s.runs(key), 30 <= (s.now - began).total_seconds() / 60 <= 44), (2, True), s.now - began)
        s.until(lambda: s.done(key))
        self.assertTrue(s.on_main(f"half-{key}.txt"))  # what the first one had is kept

    def test_a_review_that_works_is_not_stopped_however_long_its_change_is_open(self):
        s = self.scene()
        key = s.ticket(review=["hang pass"])
        s.until(lambda: s.runs(key, "review") == 1)
        for _ in range(20):  # an hour and twenty minutes, in which it writes all the time
            self.writes(s, key, s.now)
            s.step(4)
        self.assertEqual((s.runs(key, "review"), s.stands(key)), (1, "In review in lane 1"))
        (s.tmp / f"go-{key}").write_text("")
        s.until(lambda: s.done(key))
        self.assertEqual((s.runs(key), s.runs(key, "review")), (1, 1))

    def test_being_tested_on_github_is_only_said_while_github_shows_a_test_for_that_commit(self):
        s = self.on_github()
        key = s.ticket()
        s.until(lambda: s.world.runner.records.get(key) and s.world.runner.records[key].phase == "check")
        s.step()
        self.assertEqual(s.stands(key), "Its test starts in a moment")
        s.hub.check(s.hub.ref(f"pushboat/{key}"), "test", status="queued")
        s.step(3)
        self.assertEqual(s.stands(key), "Being tested on GitHub")
        s.hub.data.checks.clear()  # it is gone again, which no label of ours may hide
        s.step(3)
        self.assertNotEqual(s.stands(key), "Being tested on GitHub")
        s.hub.green = True
        s.until(lambda: s.done(key))

    def test_a_test_on_github_is_too_old_when_it_ran_too_long_and_not_when_its_change_is(self):
        s = self.on_github(check_minutes=60)
        key = s.ticket(review=["hang pass"])
        s.until(lambda: s.runs(key, "review") == 1)
        for _ in range(18):
            self.writes(s, key, s.now)
            s.step(4)
        s.hub.check(s.hub.ref(f"pushboat/{key}"), "test", status="in_progress")  # after more than an hour
        (s.tmp / f"go-{key}").write_text("")
        s.until(lambda: s.stands(key) == "Being tested on GitHub")
        for _ in range(10):
            s.step(4)
        self.assertEqual((s.stands(key), s.result(key)), ("Being tested on GitHub", ""))
        s.until(lambda: "check not finished after 60 minutes" in s.log(), minutes=4, steps=8)


class OfTheWholeProject(belt_world.Case):
    def proof(self, key):
        return Belt(self.home, self.w, self.now).state["units"][key]["proof"]

    def test_when_nothing_shows_that_an_issue_moves_the_belt_acts_on_it_and_on_nothing_behind_it(self):
        self.w.running("1", writing=True)
        self.w.at_work("1")
        self.w.ready("2", blockers=("1",))
        self.w.ready("3", blockers=("2",))
        self.sweeps(2)
        self.assertEqual([self.proof(key)[:2] for key in "123"], [["agent", "At work"], ["other", "Waits for #1 to merge"], ["other", "Waits for #2 to merge"]])
        self.w.running("4").proof = None
        self.w.proven["4"] = Proof("other", "In the merge line, 1 is before it", on=("1",))
        self.w.proven["1"] = Proof("test", "Being tested on GitHub", self.now.timestamp())  # which is over
        self.sweep()
        self.assertEqual([self.proof(key) and self.proof(key)[0] for key in "1234"], [None, "other", "other", "other"])
        self.sweeps(8)
        self.assertEqual((set(self.w.starts), {key for key, _ in self.w.investigated}, self.w.notified), ({"1"}, {"1"}, []))

    def test_many_links_between_issues_cost_no_time(self):
        for n in range(1, 20):
            self.w.ready(str(n), blockers=tuple(map(str, range(1, n))), body="### Goal\nIt works.\n\n### Where\nlist.py\n")
        began = time.monotonic()
        self.sweeps(3)
        self.assertLess(time.monotonic() - began, 5)
        self.assertEqual(self.proof("19")[0], "other")

    def test_an_issue_that_a_person_works_on_is_not_one_that_nobody_works_on(self):
        self.w.idea("99", state="started")
        self.w.ready("2", blockers=("99",))
        self.sweeps(8)
        self.assertEqual((self.w.notified, self.proof("2")[:2], self.queue()[1]), ([], ["other", "Waits for #99 to merge"], [("2", "Waits for #99 to merge")]))
        self.w.loose["99"] = replace(self.w.loose["99"], state="backlog")
        self.sweeps(3)
        self.assertEqual(len(self.w.notified), 1)

    def test_the_owner_hears_one_time_of_an_issue_that_waits_for_one_that_nobody_marked_ready(self):
        for key in ("2", "3"):
            self.w.ready(key, blockers=("99",))
        self.sweep()
        self.assertEqual(self.w.notified, [])  # it can be marked in the next moment
        self.sweeps(8)
        self.assertEqual(self.w.notified, [("#2 and #3 wait for #99, and nobody works on #99.", "Mark #99 ready, or take the link between them off.")])
        self.assertEqual((self.proof("2"), self.queue()[1]), (None, [(key, "Waits for #99, which nobody marked ready") for key in "23"]))

    def test_a_circle_is_no_proof_and_the_owner_hears_of_it(self):
        self.w.ready("1", blockers=("2",))
        self.w.ready("2", blockers=("1",))
        self.sweeps(4)
        self.assertEqual((self.proof("1"), self.proof("2")), (None, None))
        self.assertEqual(sorted(self.w.notified), [(f"#{one} waits for #{other}, and nobody works on #{other}.", "Take one of the links between them off.") for one, other in ("12", "21")])

    def test_what_runs_and_shows_nothing_gets_its_next_step_at_the_second_look_and_no_clock_decides(self):
        for minutes in (0.1, 5):
            self.setUp()
            self.w.running("1", pr={"checks": "waiting"})
            self.w.proven["1"] = Proof("test", "Being tested on GitHub", 1)  # which ended long ago
            self.sweep(minutes)
            self.assertEqual(self.did(), (0, 0, 0))
            self.sweep(minutes)
            self.assertEqual(self.did(), (1, 0, 0))

    def test_an_issue_that_waits_for_a_lane_is_not_touched_while_the_belt_acts_on_the_one_that_has_it(self):
        self.w.settings.lanes = 1
        self.w.running("1", writing=True)
        self.w.at_work("1")
        self.w.ready("2")
        self.sweep()
        self.assertEqual(self.proof("2")[:2], ["other", "Waits for a lane"])
        self.w.proven["1"] = Proof("moment", "Its test starts in a moment", 1)
        self.sweep()
        self.assertEqual((self.proof("1"), self.proof("2")[0]), (None, "other"))

    def test_a_pause_a_question_and_a_rest_are_proofs(self):
        self.w.taken("1", "waits for approval to merge: protected files", pr={})
        self.w.ready("2").refusal = "no folder is free"
        self.w.refuse["2"] = "no folder is free"
        self.sweep()
        self.assertEqual((self.proof("1")[:2], self.proof("2")[:2]), (["owner", "Merge “The work of 1”?"], ["moment", "Could not start: no folder is free"]))
        self.w.pause = True
        self.sweep()
        self.assertEqual(self.proof("2")[:2], ["hold", "Paused"])

    def test_an_older_belt_is_read(self):
        """The notes of a version before 0.3.0 have no proof and no count of looks."""
        self.w.running("1", writing=True)
        belt = Belt(self.home, self.w, self.now)
        belt.state["units"]["1"] = {name: value for name, value in new_unit().items() if name not in ("proof", "bare", "told")}
        belt.save()
        self.sweep()
        self.assertEqual(self.proof("1")[1], "At work")


if __name__ == "__main__":
    unittest.main()
