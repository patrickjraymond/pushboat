"""What can stop or fool a run that nobody watches: things that wait for each other, leftovers, sleep, kills and answers that come late."""
import json
import threading
import time
import unittest
from unittest import mock

from pushboat import agent, lanes, settings
from pushboat.belt import Belt
from pushboat.github import Refused
from pushboat.shapes import Later
from tests.test_runner import Case, git


class Killed(BaseException):
    pass


class NobodyWatches(Case):
    def on_github(self, **how):
        s = self.scene(check="", **how)
        s.hub.data.rules = [{"type": "required_status_checks"}]
        return s

    def rebase(self, s, key):
        seed = s.tmp / f"seed-{key}"
        git(s.tmp, "clone", "-q", str(s.bare), str(seed))
        git(seed, "checkout", "-q", f"pushboat/{key}")
        git(seed, "commit", "-q", "--amend", "-m", "rebased on GitHub")
        git(seed, "push", "-q", "-f", "origin", f"pushboat/{key}")

    def test_a_leftover_that_git_cannot_take_or_clean_holds_no_lane(self):
        for words in ({"write": ["commit nested"]}, {"write": ["commit locked"]}, {"review": ["shut"]}):
            with self.subTest(words):
                s = self.scene(lanes=1)
                first, second = s.ticket(**words), s.ticket()
                s.until(lambda: s.done(first) and s.done(second))
                self.assertEqual((s.runs(first), s.runs(second), lanes.holders()), (1, 1, {}))

    def test_a_change_that_waits_for_mains_result_holds_up_no_check(self):
        s = self.scene(lanes=2, checks=1)
        s.behave |= {str(n): {"write": ["mend"], "review": []} for n in range(3, 9)}  # pull requests take numbers too
        s.commit_main("broken", "yes\n")
        first, second = s.ticket(), s.ticket()
        s.until(lambda: s.done(first) and s.done(second))
        self.assertEqual([one["title"] for one in s.hub.data.issues.values() if one["title"].startswith("Repair")], ["Repair main: `test ! -f broken`"])

    def test_a_filed_fix_does_not_wait_for_the_issue_that_waits_for_it(self):
        s = self.scene(lanes=2, fix_rounds=0)
        s.behave["investigate"] = {"decision": "fix", "cause": "c", "title": "Mend the setup", "body": "### Goal\n\nIt works.\n\n### Where\n\nlist.py, line 3\n"}
        first = s.ticket(body="### Goal\nThe list.\n\n### Where\nlist.py\n", review=["block"])
        fix = lambda: next((str(n) for n, one in s.hub.data.issues.items() if one["title"] == "Mend the setup"), "")
        s.until(fix)
        s.until(lambda: s.done(fix()) and s.done(first))

    def test_a_branch_that_is_rebased_during_its_check_goes_on(self):
        s = self.on_github(lanes=2)
        key = s.ticket()
        s.until(lambda: s.runs(key, "review") == 1 and s.world.runner.records[key].phase == "check")
        self.rebase(s, key)
        s.hub.green = True
        s.until(lambda: s.done(key))

    def test_an_empty_commit_that_never_went_out_is_sent(self):
        s = self.on_github()
        key = s.ticket()
        s.until(lambda: s.world.runner.records.get(key) and s.world.runner.records[key].phase == "check")
        s.hub.check(s.hub.ref(f"pushboat/{key}"), "test", "cancelled")
        real = lanes.nudge

        def nudge(*given):
            real(*given)
            raise Killed
        with mock.patch.object(lanes, "nudge", nudge), self.assertRaises(Killed):
            for _ in range(5):
                s.step()
        s.boot()
        s.hub.green = True
        s.until(lambda: s.done(key))

    def test_a_yes_from_another_service_is_not_the_projects_check(self):
        s = self.scene()
        s.hub.workflow("ci.yml", "ci", "on:\n  pull_request:\n    paths: ['src/**']\njobs: {}\n")
        key = s.ticket(write=["break", "mend"])
        s.until(lambda: s.hub.data.pulls)
        s.hub.follow()
        s.hub.check(s.hub.ref(f"pushboat/{key}"), "Preview ready", app="vercel")
        s.until(lambda: s.runs(key) == 2)
        self.assertFalse(s.on_main("broken"))

    def test_a_repair_that_takes_the_whole_change_away_closes_nothing(self):
        s = self.scene()
        s.behave["investigate"] = {"decision": "ask", "cause": "c", "question": "q", "pick": "p"}
        key = s.ticket(write=["file=broken=yes", "mend"])
        s.until(lambda: s.asked(key))
        self.assertEqual((s.done(key), s.result(key)), (False, "writer could not do it: the last repair took the whole change away"))

    def test_an_issue_that_was_taken_back_is_no_work_until_it_is_marked_again(self):
        for word in ("take", "throw"):
            with self.subTest(word):
                s = self.on_github()
                s.behave["investigate"] = {"decision": "restart", "cause": "c", "tell": "t"}
                key = s.ticket()
                s.until(lambda: s.world.runner.records.get(key) and s.world.runner.records[key].phase == "check")
                s.press(key, word)
                for _ in range(20):
                    s.step(4)
                self.assertEqual((s.runs(key), s.runs("investigate", "investigate"), s.issue(key)["labels"], s.world.last_units), (1, 0, [], []))
                s.issue(key)["labels"].append("in-progress")  # a person goes on with it by hand
                for _ in range(10):
                    s.step(4)
                self.assertEqual((s.runs(key), s.runs("investigate", "investigate")), (1, 0))
                s.press(key, "ready")
                s.hub.starts = s.hub.green = True
                s.until(lambda: s.done(key))

    def test_a_question_is_taken_back_two_times_at_most_and_costs_no_model(self):
        s = self.scene(check="no-such-command-here")
        s.behave["investigate"] = {"decision": "restart", "cause": "c", "tell": "try again"}
        key = s.ticket()
        s.until(lambda: s.asked(key))
        spent = s.runs(key), s.runs("investigate", "investigate")
        for _ in range(300):
            s.step(5)
        self.assertEqual((s.runs(key), s.runs("investigate", "investigate")), spent)
        self.assertEqual(s.log().count("the question is taken back"), 2)
        self.assertTrue(s.asked(key))

    def test_a_repair_that_took_two_writers_is_checked(self):
        s = self.scene()
        key = s.ticket(write=["commit break", "mend handoff", "silent"])
        s.until(lambda: s.done(key))
        self.assertEqual(s.runs(key), 3)

    def test_sleep_counts_against_no_review(self):
        s = self.scene()
        key = s.ticket(review=["busy"])
        s.until(lambda: s.runs(key, "review") == 1)
        s.step()
        s.step(8 * 60)
        s.step()
        self.assertEqual((s.result(key), s.runs(key, "review")), ("", 1))
        (s.tmp / f"go-{key}").write_text("")
        s.until(lambda: s.done(key))

    def test_an_answer_that_the_tracker_refuses_holds_up_no_other(self):
        s = self.scene(lanes=2, merge="ask")
        first, second = s.ticket(), s.ticket()
        s.until(lambda: s.asked(first) and s.asked(second))
        real = s.world.tracker.set_state

        def set_state(ticket, state):
            if ticket.key == first and state == "backlog":
                raise Refused(403, "This issue is locked")
            return real(ticket, state)
        with mock.patch.object(s.world.tracker, "set_state", set_state):
            s.press(first, "throw")
            s.step()
            s.press(second)
            s.until(lambda: s.done(second))
            for _ in range(6):
                s.step()
        self.assertEqual(s.world.pending(), [])

    def test_a_question_is_kept_before_the_label_is_put_on(self):
        s = self.scene(merge="ask")
        key = s.ticket()
        s.until(lambda: s.world.runner.records.get(key) and s.world.runner.records[key].phase == "review")
        with mock.patch.object(s.world, "call_owner", side_effect=Killed), self.assertRaises(Killed):
            for _ in range(5):
                s.step()
        s.boot()
        s.step()
        kept = Belt(settings.home(), s.world, s.now, settings.project()).state["units"][key]
        self.assertEqual((s.asked(key), kept["ask"]["kind"]), (True, "merge"))

    def test_what_a_model_said_about_an_earlier_stop_is_not_used(self):
        s = self.scene()
        s.world.aside, said, may_end = True, [], threading.Event()

        def think(chosen, prompt, text, **how):
            said.append(text)
            may_end.wait(10)
            return {"about": text}
        ask = lambda about: s.world.ask_model("investigation", "investigation.md", about, "1", about)

        def ended():
            for thread, _ in list(s.world.thinking.values()):
                thread.join(10)
        with mock.patch.object(agent, "ask", think):
            with self.assertRaises(Later):
                ask("one stop")
            with self.assertRaises(Later):
                ask("another stop")
            may_end.set()
            ended()
            self.assertEqual(ask("another stop"), {"about": "another stop"})
        self.assertEqual((sorted(said), s.world.thinking), (["another stop", "one stop"], {}))

    def test_one_repair_of_main_and_no_writer_for_what_it_repaired(self):
        s = self.scene(lanes=3, check="head -c 6 /dev/urandom | xxd -p; test ! -f broken")
        s.behave |= {str(n): {"write": ["mend"], "review": []} for n in range(4, 9)}
        s.commit_main("broken", "yes\n")
        keys = [s.ticket() for _ in range(3)]
        s.until(lambda: all(map(s.done, keys)))
        self.assertEqual(sum(one["title"].startswith("Repair main") for one in s.hub.data.issues.values()), 1)
        self.assertEqual(sorted(s.runs(key) for key in keys), [1, 1, 2])  # the first failure alone looks like the change's own fault

    def test_the_run_on_main_has_the_projects_commands_and_a_late_one_says_nothing(self):
        s = self.scene(check_minutes=20)
        s.commit_main(".pushboat/check.md", "Before a merge: `true`\nBefore a lane: `touch made-ready`\n")
        s.until(lambda: s.world.rules.before_lane)
        s.world.runner.fetch()
        main, head = s.world.mainline, lanes.head("refs/heads/main")

        def ran(command, minutes):
            main.ask(head, command)
            for _ in range(200):
                s.step(minutes)
                if main.result(head, command) is not None:
                    return main.result(head, command), main.unknown(head, command)
                time.sleep(0.02)
        self.assertEqual(ran("test -f made-ready", 0.1), (True, False))
        self.assertEqual(ran("false", 0.1), (False, False))
        s.settle = lambda: None  # which waits for a run to end
        self.assertEqual(ran("sleep 1000", 4), (True, True))  # over the limit two times: nobody is sent to repair main for that

    def test_a_second_break_of_main_gets_a_repair_of_its_own(self):
        s = self.scene(lanes=2)
        s.behave |= {str(n): {"write": ["mend"], "review": []} for n in range(1, 30)}
        for round in (1, 2):
            s.commit_main("broken", f"yes {round}\n")
            for n in range(2):
                key = s.ticket()
                s.behave[key] = {"write": ["commit", "commit"], "review": []}
                s.save_behave()
            s.until(lambda: all(one["state"] == "CLOSED" for one in s.hub.data.issues.values()))
            self.assertEqual(sum(one["title"].startswith("Repair main") for one in s.hub.data.issues.values()), round)
            s.commit_main("later.txt", f"{round}\n")

    def test_work_that_git_cannot_store_is_never_dropped_in_silence(self):
        s = self.scene()
        key = s.ticket(write=["commit locked"])
        s.until(lambda: s.done(key))
        self.assertIn("these could not be saved", s.log())
        self.assertIn("locked.txt", s.log())

    def test_after_a_question_was_taken_back_another_kind_of_stop_is_tried_first(self):
        s = self.scene(check="test -f ready")
        s.commit_main(".pushboat/check.md", "Before a merge: `no-such-command`\n")
        s.behave["investigate"] = {"decision": "restart", "cause": "c", "tell": "try again"}
        key = s.ticket(review=["silent", "pass"])
        s.until(lambda: s.asked(key), steps=200)
        s.commit_main(".pushboat/check.md", "Before a merge: `true`\n")
        s.until(lambda: s.done(key), steps=300, minutes=4)
        self.assertEqual(s.log().count("-> asked: "), 1)

    def test_only_another_service_said_yes_and_no_command_is_known(self):
        s = self.scene(check="")
        s.hub.workflow("ci.yml", "ci", "on:\n  pull_request:\n    paths: ['src/**']\njobs: {}\n")
        key = s.ticket()
        s.until(lambda: s.hub.data.pulls)
        s.hub.follow()
        s.hub.check(s.hub.ref(f"pushboat/{key}"), "ci/circleci", app="circleci")
        s.until(lambda: s.done(key))
        self.assertIn("Only another service said yes", next(iter(s.hub.data.pulls.values()))["body"])

    def filtered(self, check="", more="", only="    paths-ignore: ['**.md']\n"):
        s = self.scene(check=check)
        s.hub.workflow("ci.yml", "ci", f"on:\n  pull_request:\n{only}jobs: {{}}\n")
        if more:
            s.commit_main(".pushboat/check.md", f"Before a merge: `{check}`\n{more}")
        return s

    def test_a_change_for_which_github_starts_no_check_goes_on(self):
        s = self.filtered()
        key = s.ticket(write=["file=guide.md=x"])
        s.until(lambda: s.done(key))
        self.assertEqual((s.runs(key), s.runs(key, "review")), (1, 1))
        self.assertIn("GitHub starts no check for these files", next(iter(s.hub.data.pulls.values()))["body"])

    def test_with_a_command_that_change_is_checked_here_unless_the_project_says_no(self):
        for more, ran in (("", True), ("No check: *.md\n", False)):
            s = self.filtered("echo ran >> ../../../ran", more)
            key = s.ticket(write=["file=guide.md=x"])
            s.until(lambda: s.done(key))
            self.assertEqual((s.tmp / "ran").exists() or any(s.tmp.rglob("ran")), ran)

    def test_a_check_that_should_come_and_does_not_is_waited_for_and_the_owner_hears_of_it_one_time(self):
        s = self.filtered(only="")
        key = s.ticket(write=["file=guide.md=x"] + ["silent"] * 9)
        with mock.patch.object(s.world, "notify") as told:
            for _ in range(220):  # more than half a day
                s.step(4)
        self.assertEqual((s.stands(key), s.runs(key), s.runs(key, "review")), ("GitHub has started no test yet", 1, 1))
        self.assertEqual([one.args[0] for one in told.call_args_list], ["GitHub starts no tests"])

    def test_the_reason_is_what_the_first_command_said(self):
        s = self.scene()
        s.commit_main(".pushboat/check.md", "Before a merge: `true`\nBefore a lane: `echo no docker >&2; false`\nAfter a lane: `echo nothing to clean >&2`\n")
        key = s.ticket()
        s.until(lambda: s.asked(key))
        self.assertIn("command failed: no docker", s.result(key))

    def test_the_run_on_main_has_a_port_of_its_own(self):
        s = self.scene()
        s.commit_main(".pushboat/check.md", 'Before a merge: `true`\nBefore a lane: `test -n "$PUSHBOAT_PORT" && test -d "$TMPDIR"`\n')
        s.until(lambda: s.world.rules.before_lane)
        s.world.runner.fetch()
        main, head = s.world.mainline, lanes.head("refs/heads/main")
        main.ask(head, "true")
        s.until(lambda: main.result(head, "true") is not None)
        self.assertFalse(main.unknown(head, "true"))

    def test_a_merge_by_a_person_counts_as_help(self):
        s = self.scene()
        key = s.ticket(review=["busy"])
        s.until(lambda: s.runs(key, "review") == 1)
        given = json.dumps({"sha": s.hub.ref(f"pushboat/{key}"), "merge_method": "merge"}).encode()
        s.hub("PUT", f"repos/larkspur/birdlist/pulls/{next(iter(s.hub.data.pulls))}/merge", given, None)
        s.until(lambda: s.done(key))
        self.assertEqual({name: n for name, n in s.world.history.last_merges().items() if name in ("merged", "alone")}, {"merged": 1, "alone": 0})

    def test_words_are_not_taken_for_files(self):
        from pushboat.belt import files_named
        for text, found in (("e.g. the Next.js pages, see https://github.com/o/r/a.js", set()), ("src/list.js and `menu.py`", {"src/list.js", "menu.py"}), ("package.json", set())):
            self.assertEqual(files_named(f"## Goal\nx\n\n## Where\n{text}\n"), found)


if __name__ == "__main__":
    unittest.main()
