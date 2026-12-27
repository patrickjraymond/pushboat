"""Only tickets with one label: the others appear nowhere and are never written to. Another program may take those."""
import unittest

from pushboat import settings as places
from pushboat.tracker.linear import Linear
from tests import test_linear, test_setup
from tests.fake_linear import KEY, FakeLinear
from tests.test_runner import BODY, Case


class TheTracker(test_linear.Case):
    def setUp(self):
        super().setUp()
        self.settings.linear_label = "Pushboat"

    def test_only_tickets_with_the_label_are_given_whatever_its_case(self):
        ours = self.linear.add_issue("ours", state="Ready", labels=("PUSHboat",), release="1.0")
        self.linear.add_issue("theirs", state="Ready", release="1.0")
        self.linear.add_issue("theirs too", labels=("pushboat-not",))
        self.assertEqual([t.key for t in self.tracker.open_tickets()], [ours])
        self.assertEqual([t.key for t in self.tracker.release_tickets("1.0")], [ours])
        self.assertEqual(self.tracker.ready_state()[2], 1)

    def test_with_no_label_set_every_ticket_is_given(self):
        self.settings.linear_label = ""
        for labels in ((), ("pushboat",)):
            self.linear.add_issue("a", state="Ready", labels=labels)
        self.assertEqual((len(self.tracker.open_tickets()), self.tracker.ready_state()[2]), (2, 2))

    def test_a_ticket_it_files_carries_the_label_from_the_start_and_is_found_again(self):
        key = self.tracker.file("Fix", "Goal: fix it", 2)
        self.assertEqual([self.linear.labels[i] for i in self.linear.find(key)["labels"]], ["Pushboat"])
        self.assertEqual(self.tracker.file("Fix", "Goal: fix it", 2), key)
        self.assertEqual(len(self.linear.issues), 1)


class TheRun(Case):
    def linear_scene(self, label="pushboat"):
        s = self.scene()
        s.linear = FakeLinear()
        s.settings = s.settings.change(tracker="linear", linear={"team": "BIR"}, linear_label=label)
        places.save(s.settings)
        s.world.settings = s.settings
        s.world.tracker = Linear(s.world.settings, s.linear, key=lambda: KEY)
        return s

    def issue(self, s, labels=("pushboat",), write=()):
        key = s.linear.add_issue("Thing", BODY, "Ready", labels=labels)
        s.behave[key] = {"write": list(write), "review": []}
        s.save_behave()
        return key

    def state(self, s, key):
        return s.linear.states[s.linear.find(key)["state"]]["name"]

    def test_a_ticket_taken_back_while_it_runs_is_not_started_again_when_that_run_stops(self):
        for take_back in ("label", "state"):
            with self.subTest(take_back):
                s = self.linear_scene()
                key = self.issue(s, write=["die", "die", "hang die", "commit"])
                s.until(lambda: s.runs(key) == 3)
                if take_back == "label":
                    s.linear.find(key)["labels"].clear()
                else:
                    s.linear.move(key, "Backlog")
                s.world.look_again()  # else it can be a sweep or two before Linear is read again
                (s.tmp / f"go-{key}").write_text("")
                for _ in range(8):
                    s.step()
                self.assertEqual(s.runs(key), 3)
                self.assertEqual([why for u, why in s.queue()[1] if u.key == key], ["Taken out of ready"])

    def test_the_other_programs_ready_tickets_are_never_shown_or_written_to(self):
        s = self.linear_scene()
        theirs, ours = self.issue(s, labels=()), self.issue(s)
        s.until(lambda: self.state(s, ours) == "Done")
        for _ in range(3):
            s.step()
        self.assertEqual(s.runs(theirs), 0)
        self.assertNotIn(theirs, [t.key for t in s.world.open_tickets()])
        self.assertNotIn(theirs, [u.key for u in s.world.last_units])
        written = [v["id"] if "id" in v else v.get("input", {}).get("issueId") for name, v in s.linear.asked
                   if name in ("Update", "Comment")]
        self.assertNotIn(s.linear.find(theirs)["id"], written)

    def test_a_merged_status_that_linear_does_not_count_as_completed_ends_an_issue_and_frees_what_waits(self):
        s = self.linear_scene()
        s.linear.states["merged"] = {"id": "merged", "name": "Merged", "type": "started", "position": 8}
        s.world.tracker.prepare()
        self.assertEqual(s.world.tracker.settings.linear["done"], "Merged")
        first, later = self.issue(s), self.issue(s)
        s.linear.relations.append((s.linear.find(first)["id"], s.linear.find(later)["id"]))
        s.until(lambda: self.state(s, first) == self.state(s, later) == "Merged")
        self.assertEqual((s.runs(first), s.runs(later)), (1, 1))

    def carries_on(self, take_out):
        s = self.linear_scene()
        key = self.issue(s, write=["commit hang"])
        s.until(lambda: s.runs(key) == 1)
        take_out(s, key)
        for _ in range(4):
            s.step()
        self.assertEqual((s.result(key), [u.key for u in s.world.last_units]), ("", [key]))
        (s.tmp / f"go-{key}").write_text("")
        s.until(lambda: s.result(key).startswith("waits for approval to merge"))
        self.assertEqual(s.hub.merges, [])
        s.step()
        s.press(key, "pick")
        s.until(lambda: self.state(s, key) == "Done")

    def test_a_running_ticket_that_loses_the_label_carries_on_and_asks_before_it_merges(self):
        self.carries_on(lambda s, key: s.linear.find(key)["labels"].clear())

    def test_as_does_one_moved_out_of_ready(self):
        self.carries_on(lambda s, key: s.linear.move(key, "Backlog"))


class InSetup(test_setup.Case):
    def test_setup_offers_every_ready_ticket_or_only_those_with_the_label(self):
        self.linear.add_issue("a", state="Ready")
        self.linear.add_issue("b", state="Ready", labels=("pushboat",))
        self.press(tracker="linear")
        page = self.press(linear_key=KEY)
        self.assertEqual(page["linear"]["label"], "")
        self.assertIn("2 issues are in it now", self.button("The status Ready")["text"])
        page = self.press(label="pushboat")
        self.assertEqual((page["linear"]["label"], places.load().linear_label), ("pushboat", "pushboat"))
        self.assertIn("1 issue is in it now", self.button("The status Ready")["text"])
        self.press(label="")
        self.assertEqual(places.load().linear_label, "")
        with self.assertRaises(ValueError):
            self.press(label="something else")


if __name__ == "__main__":
    unittest.main()
