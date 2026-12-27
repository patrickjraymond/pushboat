"""A branch other than the default one: tickets start from it, are checked by its rules and merge into it."""
import unittest

from pushboat import lanes
from pushboat import settings as places
from pushboat.tracker.github_issues import FORM_PATH
from tests import test_setup
from tests.fake_github import REPO
from tests.test_runner import Case, git


class InSetup(test_setup.Case):
    def setUp(self):
        super().setUp()
        self.github.data.branches = {"develop": dict(self.github.data.files), "Alpha": {}, "pushboat/7": {}, "a#b": {}}
        self.press(repo=REPO)

    def test_the_branches_are_offered_the_default_one_first(self):
        page = self.program.setup()
        self.assertEqual((page["main"], page["branches"]), ("main", ["main", "Alpha", "develop"]))

    def test_one_from_the_list_is_taken_and_another_repository_starts_at_its_default(self):
        self.assertEqual(self.press(branch="develop")["main"], "develop")
        self.assertEqual(places.load().main, "develop")
        for name in ("nowhere", "pushboat/7", "a#b", ""):
            with self.assertRaisesRegex(ValueError, "from the list", msg=name):
                self.press(branch=name)
        self.program.change(repo="larkspur/website")
        self.press(repo=REPO)
        self.assertEqual(places.load().main, "main")

    def test_it_does_not_change_while_a_lane_is_held(self):
        with lanes.held() as record:
            record["1"] = "7"
        with self.assertRaisesRegex(ValueError, "Stop the running issues first"):
            self.press(branch="develop")
        self.assertEqual(places.load().main, "main")

    def test_the_project_is_read_and_the_check_written_on_the_chosen_branch(self):
        self.github.data.branches["develop"] = {"Makefile": "test:\n\ttrue\n"}
        self.press(branch="develop")
        self.assertEqual(self.program.setup()["test"]["command"], "make test")
        self.try_command("make test")
        self.assertIn(".pushboat/check.md", self.github.data.branches["develop"])
        self.assertNotIn(".pushboat/check.md", self.github.data.files)

    def test_the_ticket_form_goes_where_github_reads_it_which_is_the_default_branch(self):
        self.press(branch="develop")
        self.assertIn("main", self.button("The ready label and an issue form")["text"])
        page = self.press(prepare=True)
        self.assertIn(FORM_PATH, self.github.data.files)
        self.assertNotIn(FORM_PATH, self.github.data.branches["develop"])
        self.assertEqual(self.button("The ready label and an issue form")["k"], "yes")
        self.assertNotIn("add the ready label", page["needs"])


class TheRun(Case):
    def on_develop(self, **how):
        s = self.scene(**how)
        git(s.bare, "branch", "develop", "main")
        s.settings = s.settings.change(main="develop")
        places.save(s.settings)
        s.world.settings = s.settings
        return s

    def test_a_ticket_is_checked_by_that_branchs_rules_merged_into_it_and_closed(self):
        s = self.on_develop(check="false")  # main's check would fail every change
        s.commit_main(".pushboat/check.md", "Before a merge: `test -f only-here`\n", branch="develop")
        s.commit_main("only-here", "yes\n", branch="develop")
        before = git(s.bare, "rev-parse", "main")
        key = s.ticket()
        s.until(lambda: s.done(key))
        self.assertIn(f"work-{key}-0.txt", git(s.bare, "ls-tree", "--name-only", "develop").split())
        self.assertEqual(git(s.bare, "rev-parse", "main"), before)
        self.assertEqual([p["base"] for p in s.hub.data.pulls.values()], ["develop"])
        self.assertEqual((s.runs(key), s.issue(key)["reason"]), (1, "COMPLETED"))
        self.assertIn("It goes into develop", s.brief(key))

    def test_the_branch_rules_and_workflows_asked_about_are_that_branchs(self):
        s = self.on_develop(check="")
        s.hub.data.rules = [{"type": "required_status_checks"}]
        self.assertTrue(s.world.host.has_checks())
        self.assertIn("repos/larkspur/birdlist/rules/branches/develop", [path for _, _, path, _ in s.hub.asked])

    def test_a_pull_request_into_another_branch_is_not_merged(self):
        s = self.scene()
        number = s.hub.add_pull("pushboat/1")
        s.settings = s.settings.change(main="develop")
        s.world.settings = s.settings
        said = s.world.host.merge(number, s.hub.data.pulls[number]["sha"])
        self.assertEqual(said, ("refused", "it goes into main, not develop"))


if __name__ == "__main__":
    unittest.main()
