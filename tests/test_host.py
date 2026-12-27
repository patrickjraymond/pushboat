import os
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

from pushboat import host
from pushboat.github import App, Owner, Refused
from pushboat.host import Host
from pushboat.settings import Settings
from pushboat.shapes import Offline
from tests.fake_github import REPO, FakeGitHub

OLD, NEW = "a" * 40, "b" * 40
CHECKS = "name: Check\non:\n  push:\n  pull_request:\njobs: {}\n"


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        command = Path(folder.name) / "token"
        command.write_text("#!/bin/sh\necho test-token\n")
        os.chmod(command, 0o700)
        self.github = FakeGitHub()
        self.github.tokens["test-token"] = {}
        self.settings = Settings(repo=REPO, token_command=str(command))
        self.host = Host(self.settings, Owner(self.github), App(self.settings, self.github, key_path=Path(folder.name) / "none"))

    def pr(self, key="7", **more):
        return self.github.add_pull(f"pushboat/{key}", **more)


class Reading(Case):
    def test_whether_everyone_can_read_the_repository(self):
        self.assertFalse(self.host.is_public())
        self.github.data.private = False
        self.assertTrue(self.host.is_public())

    def test_only_this_repositorys_pushboat_branches_are_read(self):
        number = self.pr("7")
        self.pr("8", repo="stranger/birdlist")
        self.github.add_pull("feature/x")
        self.pr("not-a key")
        self.assertEqual({k: p.number for k, p in self.host.pull_requests().items()}, {"7": number})

    def test_a_forks_pull_request_cannot_be_touched_by_number(self):
        number = self.pr("7", repo="stranger/birdlist")
        for call in (lambda: self.host.merge(number, OLD), lambda: self.host.comments(number),
                     lambda: self.host.comment(number, "x"), lambda: self.host.update(number, "t", "b")):
            with self.assertRaises(Refused):
                call()
        self.assertTrue(all(method == "GET" for _, method, _, _ in self.github.asked))

    def test_the_open_one_wins_over_an_earlier_ended_one(self):
        self.github.data.pulls[self.pr()]["state"] = "closed"
        number = self.pr()
        self.assertEqual(self.host.pull_requests()["7"].number, number)

    def checks(self):
        return self.host.pull_requests()["7"].checks

    def test_checks_that_never_started_are_blank_only_when_the_project_has_them(self):
        self.pr()
        self.assertEqual(self.checks(), "pass")
        self.host.checks_known = None
        self.github.workflow("check.yml", "Check", CHECKS)
        self.assertEqual(self.checks(), "")
        self.assertTrue(self.host.has_checks())

    def test_a_project_that_works_from_another_branch_has_the_checks_of_that_one(self):
        self.github.data.branches["beta"] = {".github/workflows/check.yml": CHECKS}
        self.assertFalse(self.host.has_checks())
        beta = self.settings.change(main="beta")
        self.assertTrue(Host(beta, self.host.owner, self.host.app).has_checks())
        self.github.workflow("check.yml", "Check", CHECKS)
        self.github.data.branches["beta"] = {"README.md": "no check here"}
        self.assertFalse(Host(beta, self.host.owner, self.host.app).has_checks())

    def test_a_workflow_that_only_runs_on_push_is_no_check(self):
        self.github.workflow("ship.yml", "Ship", "on:\n  push: {}\n# pull_request\njobs:\n  a:\n    if: pull_request\n")
        self.assertFalse(self.host.has_checks())

    def test_waiting_pass_and_fail(self):
        self.pr()
        self.github.check(OLD, "lint", "skipped")
        self.github.check(OLD, "docs", "neutral")
        self.assertEqual(self.checks(), "skipped")  # nothing ran, which shows nothing
        self.github.check(OLD, "unit")
        self.assertEqual(self.checks(), "pass")
        self.github.check(OLD, "test", status="in_progress")
        self.assertEqual(self.checks(), "waiting")
        self.github.check(OLD, "build", "failure")
        self.assertEqual(self.checks(), "fail")

    def test_a_check_that_did_not_finish_is_no_failure(self):
        self.pr()
        for conclusion in ("cancelled", "timed_out", "startup_failure"):
            self.github.data.checks.clear()
            self.github.check(OLD, "test", conclusion)
            self.assertEqual(self.checks(), "broken", conclusion)
        self.github.check(OLD, "lint", "failure")
        self.assertEqual(self.checks(), "fail")

    def test_a_canceled_run_that_a_newer_one_replaced_does_not_count(self):
        self.pr()
        self.github.check(OLD, "test")
        self.github.data.suites[OLD] = [{"status": "COMPLETED", "conclusion": "CANCELLED", "workflowRun": {"databaseId": 1}}]
        self.assertEqual(self.checks(), "pass")
        self.github.data.suites[OLD][0]["conclusion"] = "STARTUP_FAILURE"
        self.assertEqual(self.checks(), "broken")

    def test_a_workflow_for_other_branches_is_no_check(self):
        for said, has in (("branches: [main]", True), ("branches: [release/**, 'main']", True), ("branches:\n      - main", True), ("branches: [dev]", False),
                          ("branches:\n      - release/*", False), ("branches-ignore: [main]", False), ("branches-ignore:\n      - dev", True), ("types: [opened]", True)):
            self.host.checks_known = None
            self.github.data.files.clear()
            self.github.workflow("check.yml", "Check", f"on:\n  push:\n    branches: [dev]\n  pull_request:\n    {said}\njobs: {{}}\n")
            self.assertEqual(self.host.has_checks(), has, said)

    def test_the_path_filters_of_a_workflow_are_read_as_github_reads_them(self):
        for pattern, path, fits in (("**.md", "docs/a.md", True), ("*.md", "docs/a.md", False), ("docs/**", "docs/x/y.txt", True), ("**/*.js", "b.js", True), ("src/*.js", "src/a/b.js", False)):
            self.assertEqual(host.reaches(pattern, path), fits, (pattern, path))
        starts = lambda lines, *paths: host.runs_on_pull_requests(f"on:\n  pull_request:\n    branches: [main]\n{lines}", "main", paths)
        self.assertTrue(starts("", "a.md"))
        self.assertFalse(starts("    paths-ignore:\n      - '**.md'\n      - 'docs/**'\n", "a.md", "docs/x"))
        self.assertTrue(starts("    paths-ignore: ['**.md']\n", "a.md", "b.js"))
        self.assertFalse(starts("    paths: ['src/**', '!src/doc/**']\n", "src/doc/a"))
        self.assertTrue(starts("    paths:\n      - src/**\n", "src/a"))

    def test_a_rule_that_no_program_can_meet_is_said(self):
        self.assertEqual(self.host.unmet_rules(), [])
        self.host.rules_known = None
        self.github.data.rules = [{"type": "pull_request", "parameters": {"required_approving_review_count": 1}}, {"type": "required_status_checks"}]
        self.assertEqual(len(self.host.unmet_rules()), 1)
        self.assertIn("1 approving review of a person", self.host.unmet_rules()[0])

    def test_checks_are_asked_for_in_small_questions(self):
        for n in range(1, 41):
            self.pr(str(n))
        self.github.add_pull("feature/x")
        self.assertEqual(len(self.host.pull_requests()), 40)
        asked = [body["query"] for _, _, path, body in self.github.asked if path == "graphql" and "query Checks" in body["query"]]
        self.assertEqual([q.count("pullRequest(") for q in asked], [15, 15, 10])

    def test_a_check_that_must_be_approved_by_hand_waits(self):
        self.pr()
        self.github.data.suites[OLD] = [{"status": "COMPLETED", "conclusion": "ACTION_REQUIRED", "workflowRun": {"databaseId": 1}}]
        self.assertEqual(self.checks(), "waiting")

    def test_a_failing_check_comes_with_the_end_of_its_log(self):
        lines = "".join(f"2026-01-01T00:00:00.0000000Z line {i}\n" for i in range(3000))
        self.github.check(OLD, "test", "failure", log=lines + "\x1b[31mAssertionError\x1b[0m\n")
        self.github.check(OLD, "lint")
        (name, log), = self.host.failing_checks(OLD)
        self.assertEqual((name, log.splitlines()[-2:]), ("test", ["line 2999", "AssertionError"]))
        self.assertNotIn("line 100\n", log)
        with self.assertRaises(ValueError):
            self.host.failing_checks("../x")

    def test_a_missing_log_is_said_and_never_left_blank(self):
        self.github.check(OLD, "test", "failure", log="")
        self.assertEqual(self.host.failing_checks(OLD), [("test", "GitHub gave no log of it.")])

    def test_a_check_that_passed_says_what_it_ran_without_what_github_adds_after_it(self):
        self.github.check(OLD, "test", log="2026-01-01T00:00:00.0000000Z PASS SortTests\n2026-01-01T00:00:01.0000000Z Post job cleanup.\n"
                                           "2026-01-01T00:00:02.0000000Z git version 2.56.1\n")
        self.github.check(OLD, "lint", "failure", log="bad")
        self.github.check(OLD, "docs", "skipped", log="nothing ran")
        self.assertEqual(self.host.passing_checks(OLD), [("test", "PASS SortTests")])
        for n in range(4):
            self.github.check(OLD, f"long {n}", log=f"a long line of log {n} {'x' * 80}\n" * 500)
        said = dict(self.host.passing_checks(OLD))
        self.assertEqual(([name for name, log in said.items() if log], len(said)), (["test", "long 0"], 5))  # all named, few read

    def test_what_a_passing_check_said_is_never_what_stops_a_change(self):
        with mock.patch.object(self.host.owner, "call", side_effect=Refused(403, "Resource not accessible")):
            self.assertEqual(self.host.passing_checks(OLD), [])
        self.github.check(OLD, "test", log="fine")
        for wrong in (Refused(410, "The logs are gone"), Offline("GitHub did not answer in a minute")):
            with mock.patch.object(self.host, "log_of", side_effect=wrong):
                self.assertEqual(self.host.passing_checks(OLD), [])

    def test_only_comments_by_people_who_can_write_are_given(self):
        self.github.data.people["helper"] = "write"
        number = self.pr()
        for who in ("stranger", "helper[bot]", "helper"):
            self.github.comment_as(number, who, f"from {who}")
        self.assertEqual(self.host.comments(number), [("helper", "from helper")])


    def test_the_pull_request_of_a_group_is_read_under_the_name_of_its_branch(self):
        self.pr("7")
        number = self.github.add_pull("pushboat-line/3")
        self.github.add_pull("pushboat-line/x")
        self.assertEqual({name: p.number for name, p in self.host.pull_requests().items() if name != "7"}, {"pushboat-line/3": number})

    def test_the_age_of_a_test_counts_from_its_own_start_or_from_when_it_was_queued(self):
        self.pr()
        read = lambda: self.host.pull_requests()["7"].testing
        self.assertIsNone(read())
        queued = self.github.time
        self.github.check(OLD, "test", status="queued")
        self.github.time += timedelta(minutes=20)
        self.assertEqual(read(), queued)
        began = self.github.time
        self.github.check(OLD, "test", status="in_progress")
        self.github.time += timedelta(minutes=20)
        self.assertEqual(read(), began)
        self.github.check(OLD, "test")
        self.assertIsNone(read())

    def test_a_check_that_is_only_expected_is_no_test_that_runs(self):
        self.host.checks_known = (True, self.host.clock())
        self.pr()
        self.github.data.statuses[OLD] = [{"state": "expected", "context": "ci"}]
        self.assertEqual(self.checks(), "")
        self.github.data.statuses[OLD][0]["state"] = "pending"
        self.assertEqual(self.checks(), "waiting")

    def test_a_status_that_nobody_reported_yet_has_not_passed(self):
        self.host.checks_known = (True, self.host.clock())
        self.pr()
        self.github.data.statuses[OLD] = [{"state": "expected", "context": "codecov/patch"}, {"state": "success", "context": "lint"}]
        at = self.github.time
        self.github.check(OLD, "test")
        self.github.data.statuses[OLD].pop()
        pull = self.host.pull_requests()["7"]
        self.assertEqual((pull.checks, pull.expected, pull.tested), ("expected", ("codecov/patch",), at))
        self.github.check(OLD, "test", "failure")
        self.assertEqual(self.checks(), "fail")  # there is nothing to wait for any more

    def test_a_group_needs_a_project_that_takes_merge_commits(self):
        def takes(*rules, **methods):
            self.host.merging_known, self.github.data.rules = None, list(rules)
            self.github.data.merge_methods.update({"allow_merge_commit": True, **methods})
            return "merge" in self.host.merge_rules()[0]
        self.assertTrue(takes({"type": "required_status_checks"}, {"type": "pull_request", "parameters": {"allowed_merge_methods": ["merge", "squash"]}}))
        self.assertFalse(takes(allow_merge_commit=False))
        for rule in ({"type": "required_linear_history"}, {"type": "merge_queue"}, {"type": "pull_request", "parameters": {"allowed_merge_methods": ["squash"]}}):
            self.assertFalse(takes(rule), rule)

    def test_what_github_would_not_merge_by_itself_is_known(self):
        number = self.pr()
        self.assertFalse(self.host.blocked(number))
        self.github.data.pulls[number]["blocked"] = "Changes were requested"
        self.assertTrue(self.host.blocked(number))
        self.github.data.pulls[number].update(blocked="", state="closed")
        self.assertTrue(self.host.blocked(number))


class Writing(Case):
    def test_a_group_merges_with_a_merge_commit_or_not_at_all(self):
        number = self.github.add_pull("pushboat-line/3")
        self.github.data.merge_methods["allow_merge_commit"] = False
        self.assertEqual(self.host.merge(number, OLD, whole=True)[0], "refused")
        self.github.data.merge_methods["allow_merge_commit"] = True
        self.assertEqual(self.host.merge(number, OLD, whole=True), ("merged", ""))

    def test_what_a_group_left_is_closed_and_its_branch_goes(self):
        number = self.host.open_pull_request("pushboat-line/3", "Merge #1 and #2", "both")
        for _ in range(2):  # also when it is gone already
            self.host.drop("pushboat-line/3")
        pull = self.github.data.pulls[number]
        self.assertEqual((pull["state"], pull["merged"], self.github.data.deleted), ("closed", False, ["pushboat-line/3"]))

    def test_opening_twice_keeps_one_pull_request_with_the_new_text(self):
        number = self.host.open_pull_request("7", "Sort", "first")
        self.assertEqual(self.host.open_pull_request("7", "Sort birds", "second"), number)
        self.assertEqual([p["body"] for p in self.github.data.pulls.values()], ["second"])
        writers = {who for who, method, path, _ in self.github.asked if method != "GET" and path != "graphql"}
        self.assertEqual(writers, {"app"})

    def test_a_merge_at_an_old_head_is_refused(self):
        number = self.pr()
        self.github.push("pushboat/7", NEW)
        result, why = self.host.merge(number, OLD)
        self.assertEqual(result, "refused")
        self.assertIn("Head branch was modified", why)
        self.assertFalse(self.github.data.pulls[number]["merged"])

    def test_merging_again_says_it_was_already_merged(self):
        number = self.pr()
        self.assertEqual(self.host.merge(number, OLD), ("merged", ""))
        self.assertEqual(self.host.merge(number, OLD), ("already merged", ""))
        self.assertEqual(self.host.merge(number, NEW), ("refused", "it was merged at another commit"))
        self.assertEqual(self.host.pull_requests()["7"].state, "MERGED")

    def test_a_merge_uses_a_method_the_repository_allows(self):
        self.github.data.merge_methods["allow_merge_commit"] = False
        self.assertEqual(self.host.merge(self.pr(), OLD), ("merged", ""))

    def test_a_merge_uses_a_method_that_the_rules_of_the_branch_allow(self):
        for rules in ([{"type": "pull_request", "parameters": {"allowed_merge_methods": ["squash"]}}], [{"type": "required_linear_history"}],
                      [{"type": "pull_request", "parameters": {"allowed_merge_methods": ["merge", "rebase"]}}, {"type": "pull_request", "parameters": {"allowed_merge_methods": ["squash", "rebase"]}}]):
            self.github.data.rules = rules
            self.assertEqual(self.host.merge(self.pr(), OLD), ("merged", ""), rules)

    def test_a_merge_that_cannot_be_sent_raises_offline(self):
        number = self.pr()
        self.github.offline = True
        with self.assertRaises(Offline):
            self.host.merge(number, OLD)

    def test_a_key_that_is_not_a_key_never_reaches_a_path(self):
        with self.assertRaises(ValueError):
            self.host.open_pull_request("../../x", "t", "b")
        self.assertEqual(self.github.asked, [])


class Releases(Case):
    def test_the_release_workflows_runs_are_shown_and_a_failed_one_runs_again(self):
        self.github.workflow("ship.yml", "Ship", "on: workflow_dispatch\n")
        self.settings.release_workflow = "ship.yml"
        run = self.github.run_of(1, "1.0", conclusion="failure",
                                 steps=[("Set up job", "success"), ("Build", "success"), ("Upload", "failure"), ("Tag", "skipped")])
        build, = self.host.builds()
        self.assertEqual((build["name"], build["words"]), ("1.0", "Failed at Upload"))
        self.assertEqual([(s["t"], s["k"], s["do"]) for s in build["steps"]],
                         [("Build", "yes", None), ("Upload", "no", {"rerun": str(run)}), ("Tag", "off", None)])
        self.assertEqual((build["when"], build["steps"][0]["took"]), ("Jan 1", "2 min"))
        self.host.rerun(build["id"])
        self.assertEqual(self.github.data.reruns, [run])

    def test_no_release_workflow_means_no_builds(self):
        self.assertEqual(self.host.builds(), [])


if __name__ == "__main__":
    unittest.main()
