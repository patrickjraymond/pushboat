"""The one sentence at the top of the page, case by case. The first case that fits wins."""
import unittest

from pushboat.page.state import headline


def says(asks=0, paused=False, hold="", running=5, limit=6, ready=4, waiting=4):
    found = headline(asks, paused, hold, running, limit, ready, waiting)
    return found["case"], f"{found['lead']} {found['rest']}"


class Headline(unittest.TestCase):
    def test_a_question_comes_before_everything(self):
        self.assertEqual(("needs", "5 lanes running. 2 questions for you."), says(asks=2))
        self.assertEqual(("needs", "Paused. 1 question for you."), says(asks=1, paused=True, hold="offline"))

    def test_then_the_pause_the_owner_set(self):
        self.assertEqual(("held", "Paused. 5 lanes finish their issues, then nothing new starts."),
                         says(paused=True, hold="offline"))
        self.assertEqual(("held", "Paused. Nothing new starts."), says(paused=True, running=0))

    def test_then_an_outage_then_the_allowance_then_the_disk(self):
        self.assertEqual(("offline", "5 lanes holding. GitHub is not answering."), says(hold="offline"))
        self.assertEqual(("limit", "5 lanes holding. Claude’s 5-hour limit is reached."), says(hold="limit"))
        self.assertEqual(("weekly", "Holding. Claude’s weekly limit is reached."), says(hold="weekly", running=0))

    def test_what_stops_new_work_only_leaves_the_running_lanes_running(self):
        self.assertEqual(("disk", "1 lane running. The disk is nearly full."), says(hold="disk", running=1))

    def test_then_a_free_lane_that_nothing_may_take(self):
        self.assertEqual(("blocked", "2 lanes running. 4 lanes are free and nothing can start."), says(running=2, ready=0))
        self.assertEqual(("running", "5 lanes running. Nothing needs you."), says(ready=0, waiting=0))  # nothing wants to start
        self.assertEqual(("blocked", "Nothing to do. All 6 lanes are free and nothing can start."),
                         says(running=0, ready=0))

    def test_then_running(self):
        self.assertEqual(("running", "6 lanes running. Nothing needs you."), says(running=6, ready=0))
        self.assertEqual(("running", "5 lanes running. Nothing needs you."), says())

    def test_what_only_github_works_on_is_something_to_do(self):
        found = headline(0, False, "", 0, 4, 0, 0, 1)
        self.assertEqual(("running", "1 change is on the way to merge.", "Nothing needs you."), (found["case"], found["lead"], found["rest"]))

    def test_and_last_idle(self):
        self.assertEqual(("idle", "Nothing to do. All 6 lanes are free."), says(running=0, ready=0, waiting=0))


if __name__ == "__main__":
    unittest.main()
