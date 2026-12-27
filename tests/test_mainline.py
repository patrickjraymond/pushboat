"""The main branch and its own result: a change is not blamed for what main fails, and the night's tests find the merge that broke them."""
import unittest
from datetime import timedelta

from pushboat import lanes
from pushboat.github import offline
from tests.test_runner import Case, git


class MainIsBroken(Case):
    def test_one_issue_repairs_it_and_every_other_waits(self):
        s = self.scene(lanes=3)
        first, second = s.ticket(), s.ticket()
        s.behave |= {str(n): {"write": ["mend"], "review": []} for n in range(3, 20)}  # whatever number the repair gets
        s.save_behave()
        s.commit_main("broken", "yes\n")
        s.until(lambda: len(s.hub.data.issues) > 2)
        mend = str(max(n for n, one in s.hub.data.issues.items() if one["title"].startswith("Repair main")))
        s.until(lambda: s.done(mend) and s.done(first) and s.done(second), steps=120)
        self.assertEqual(len([one for one in s.hub.data.issues.values() if one["title"].startswith("Repair main")]), 1)
        self.assertEqual((s.said(first), s.said(second)), ([], []))
        self.assertIn("The branch main fails its own check", s.hub.data.issues[int(mend)]["body"])

    def test_a_change_that_is_at_fault_is_repaired_as_before(self):
        s = self.scene()
        key = s.ticket(write=["commit break", "commit", "mend"])
        s.until(lambda: s.done(key))
        self.assertEqual((s.runs(key), len(s.hub.data.issues)), (3, 1))


class WaitsForMain(Case):
    def test_a_change_that_waits_for_the_test_of_main_is_not_touched_while_other_tests_go_first(self):
        s = self.scene(lanes=3, checks=1, check="touch ../../../hanging-$PPID; while [ -f ../../../hold-$(ls broken 2>/dev/null || echo fine) ]; do sleep 0.02; done; test ! -f broken")
        first = s.ticket(write=["break", "commit", "mend"])
        others = [s.ticket(write=["commit hang"]) for _ in range(2)]
        at = lambda key: s.world.runner.records[key]
        s.until(lambda: s.runs(first) == 2)
        for name in ("hold-broken", "hold-fine"):
            (s.tmp / name).write_text("")
        s.until(lambda: at(first).phase == "check" and at(first).proc)
        for key in others:
            (s.tmp / f"go-{key}").write_text("")
        s.until(lambda: all(at(key).phase == "check" for key in others))
        (s.tmp / "hold-broken").unlink()  # it fails a second time, so main is tested too. Its turn comes after the two others
        s.until(lambda: at(first).local_failed)
        for _ in range(12):
            s.step(2)
        self.assertEqual((s.stands(first), s.runs(first), "started it again" in s.log()),
                         ("Waits for its turn to test the main branch", 2, False))
        (s.tmp / "hold-fine").unlink()
        s.until(lambda: all(map(s.done, [first, *others])))
        self.assertEqual((s.runs(first), s.runs("investigate", "investigate")), (3, 0))


class EveryNight(Case):
    CHECK = "Before a merge: `true`\nEvery night: `echo looks at it; test ! -f slow-broken`\n"

    def night(self, s, steps=40):
        """One night: from the hour on until its result is there."""
        s.now += timedelta(days=1)
        last = s.world.mainline.box["last_night"]
        s.until(lambda: s.world.mainline.box["last_night"] != last, steps=steps)
        return s.world.mainline.box["last_night"]

    def scene_with_nights(self):
        s = self.scene(night_hour=0)
        s.commit_main(".pushboat/check.md", self.CHECK)
        return s

    def test_the_merge_that_broke_it_is_found_and_one_issue_is_filed(self):
        s = self.scene_with_nights()
        self.assertTrue(self.night(s)["passed"])
        for n in range(5):
            s.commit_main(f"news-{n}.txt" if n != 2 else "slow-broken", "x\n")
        s.step(3)
        self.assertFalse(self.night(s)["passed"])
        filed = [one for one in s.hub.data.issues.values() if one["title"].startswith("The night's tests fail")]
        self.assertEqual(len(filed), 1)
        self.assertIn("It passed before this merge: slow-broken", filed[0]["body"])
        self.assertIn("ready", filed[0]["labels"])
        self.assertIn("looks at it", filed[0]["body"])

    def test_a_first_night_that_fails_blames_no_merge(self):
        s = self.scene_with_nights()
        s.commit_main("slow-broken", "x\n")
        s.step(3)
        self.assertFalse(self.night(s)["passed"])
        self.assertIn("It is not known since when", next(iter(s.hub.data.issues.values()))["body"])

    def test_nothing_runs_when_main_did_not_move(self):
        s = self.scene_with_nights()
        self.night(s)
        s.now += timedelta(days=1)
        for _ in range(5):
            s.step()
        self.assertIsNone(s.world.mainline.box["night"])
        self.assertEqual(lanes.holders(), {})


class SmallFaults(Case):
    def test_a_proven_fault_that_blocks_nothing_becomes_one_issue_in_the_backlog(self):
        s = self.scene()
        first, second = s.ticket(review=["small"]), s.ticket(review=["small"])
        s.until(lambda: s.done(first) and s.done(second))
        filed = [one for one in s.hub.data.issues.values() if one["title"] == "the list is empty"]
        self.assertEqual(len(filed), 1)
        self.assertNotIn("ready", filed[0]["labels"])
        self.assertIn("cat a.txt", filed[0]["body"])
        self.assertEqual(filed[0]["state"], "OPEN")

    def test_an_outage_right_after_the_merge_loses_no_fault(self):
        s = self.scene()
        key, real, left = s.ticket(review=["small"]), s.world.tracker.file, [offline("GitHub is not answering: connection reset")] * 2

        def file(*args, **more):
            if left:
                raise left.pop()
            return real(*args, **more)
        s.world.tracker.file = file
        s.until(lambda: s.done(key))
        self.assertEqual(([one["title"] for one in s.hub.data.issues.values()][1:], len(s.hub.merges), left), (["the list is empty"], 1, []))

    def test_the_owner_can_switch_it_off(self):
        s = self.scene(file_faults=False)
        key = s.ticket(review=["small"])
        s.until(lambda: s.done(key))
        self.assertEqual(len(s.hub.data.issues), 1)


if __name__ == "__main__":
    unittest.main()
