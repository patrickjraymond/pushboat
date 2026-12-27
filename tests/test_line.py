"""The merge line, through the runner: a finished change leaves its lane, is tested as exactly the tree that main then gets, and merges."""
import unittest
from unittest import mock

from pushboat import agent, lanes, runner, settings
from pushboat.belt import Belt
from tests.test_memory import HOW
from tests.test_runner import Case as RunnerCase
from tests.test_runner import git


class Case(RunnerCase):
    def on_github(self, green=True, **how):
        s = self.scene(check="", **how)
        s.hub.data.rules = [{"type": "required_status_checks"}]
        s.hub.starts, s.hub.green = True, green
        return s

    def finished(self, s, *keys):
        """Until these stand in the line or wait for the owner."""
        s.until(lambda: all((rec := s.world.runner.records.get(key)) and (rec.phase == "merge" or rec.result) for key in keys))

    def group(self, s):
        return s.world.line.group


class OneAtATime(Case):
    def test_when_github_tests_nothing_and_the_project_has_a_command_six_issues_merge_in_two_lanes(self):
        for preview in (False, True):  # whether another service says yes to each commit, which is no test of the project
            with self.subTest(preview):
                s = self.scene(lanes=2)
                s.hub.workflow("ci.yml", "ci", "on:\n  pull_request:\n    paths: ['src/**']\njobs: {}\n")
                follow = s.hub.follow

                def followed(s=s, follow=follow, preview=preview):
                    follow()
                    for pull in s.hub.data.pulls.values() if preview else ():
                        if pull["state"] == "open" and pull["sha"] not in s.hub.data.checks:
                            s.hub.check(pull["sha"], "Preview ready", app="vercel")
                s.hub.follow = followed
                keys = [s.ticket() for _ in range(6)]
                s.until(lambda: all(map(s.done, keys)), steps=150)
                self.assertEqual(([s.runs(key) for key in keys], lanes.holders()), ([1] * 6, {}))

    def test_a_change_that_cannot_be_looked_at_right_before_its_merge_does_not_merge(self):
        """The question of the owner hangs on that look."""
        for many in (1, 2):
            for fails in (0, 1, 2, 3):
                with self.subTest(many=many, fails=fails):
                    s = self.scene(check="true", merge="protected")
                    real, left = s.world.runner.why_ask, [fails]

                    def why_ask(rec, *args, real=real, left=left, **more):
                        if rec.key == "1" and left[0]:
                            left[0] -= 1
                            raise lanes.LaneError("git gave no answer in 3 minutes")
                        return real(rec, *args, **more)
                    with mock.patch.object(s.world.runner, "why_ask", why_ask):
                        key, *others = [s.ticket(write=["package"]), *(s.ticket() for _ in range(many - 1))]
                        s.until(lambda: (s.done(key) or s.asked(key)) and all(map(s.done, others)))
                    self.assertFalse(s.done(key))

    def test_a_change_merges_in_the_way_that_the_rules_of_the_branch_allow(self):
        s = self.on_github()
        s.hub.data.rules.append({"type": "pull_request", "parameters": {"allowed_merge_methods": ["squash"]}})
        key = s.ticket()
        s.until(lambda: s.done(key))
        self.assertEqual((s.runs(key), s.runs(key, "review"), s.runs("investigate", "investigate")), (1, 1, 0))

    def test_a_branch_that_somebody_named_like_a_group_is_left_alone(self):
        s = self.scene()
        git(s.bare, "update-ref", "refs/heads/pushboat-line/ideas", "refs/heads/main")
        key = s.ticket()
        s.until(lambda: s.done(key))
        self.assertTrue(git(s.bare, "for-each-ref", "refs/heads/pushboat-line/ideas"))

    def test_a_finished_change_holds_no_lane_while_it_is_tested_here_and_other_work_goes_on(self):
        s = self.scene(lanes=1, checks=1, check="test ! -f ../../../slow || { touch ../../../hanging-$PPID; while [ ! -f ../../../go ]; do sleep 0.02; done; }")
        first = s.ticket(review=["pass hang"])
        s.until(lambda: s.runs(first, "review") == 1)
        s.commit_main("moved.txt", "on\n")  # so it is tested once more, with this
        (s.tmp / "slow").write_text("")
        (s.tmp / f"go-{first}").write_text("")
        s.until(lambda: self.group(s) and self.group(s)["test"])
        second = s.ticket(write=["commit hang"])
        s.until(lambda: s.runs(second) == 1)
        self.assertEqual((lanes.holders(), s.stands(first)), ({1: second}, "Being tested with the newest main branch, then merged"))
        self.assertEqual(list(s.world.trees()), ["Lane 1", "Check 1"])
        self.assertEqual({key: (one.holds, one.merging) for key, one in s.world.live().items()}, {first: (False, True), second: (True, False)})
        (s.tmp / "go").write_text("")
        s.until(lambda: s.done(first))
        self.assertTrue(s.on_main("moved.txt"))
        (s.tmp / f"go-{second}").write_text("")
        s.until(lambda: s.done(second))

    def test_only_what_was_tested_with_the_newest_main_merges_however_often_main_moves(self):
        s = self.scene(check="cp news.txt ../../../tested 2>/dev/null; true")
        key = s.ticket(review=["pass hang"])
        s.until(lambda: s.runs(key, "review") == 1)
        (s.tmp / f"go-{key}").write_text("")
        for n in range(8):
            s.commit_main("news.txt", f"{n}\n")
            s.step(3)
        self.assertEqual(s.hub.merges, [])
        s.until(lambda: s.done(key))
        self.assertEqual((s.runs(key), (s.tmp / "tested").read_text()), (1, "7\n"))

    def test_the_owner_hears_one_time_that_main_moves_faster_than_the_tests(self):
        s = self.on_github()
        key = s.ticket(review=["pass hang"])
        s.until(lambda: s.runs(key, "review") == 1)
        for _ in range(3):
            s.step()  # its first test passes meanwhile
        s.hub.green = False
        s.commit_main("news.txt", "on\n")
        (s.tmp / f"go-{key}").write_text("")
        s.until(lambda: self.group(s) and self.group(s)["sent"])
        with mock.patch.object(s.world, "notify") as told:
            for n in range(9):
                s.commit_main("news.txt", f"{n}\n")
                s.step(3)
        self.assertEqual([one.args[0] for one in told.call_args_list], ["Your main branch moves faster than your tests"])
        s.hub.green = True
        s.until(lambda: s.done(key))

    def test_a_conflict_that_comes_while_a_change_stands_in_the_line_goes_to_a_writer_in_the_same_sweep(self):
        s = self.on_github()
        first, second = s.ticket(write=["shared"], review=["pass hang"]), s.ticket(write=["shared", "settle"], review=["pass hang", "pass"])
        s.until(lambda: s.runs(first, "review") == s.runs(second, "review") == 1)
        for _ in range(3):
            s.step()  # their first tests pass meanwhile
        s.hub.green = False
        s.commit_main("news.txt", "on\n")
        (s.tmp / f"go-{first}").write_text("")
        s.until(lambda: self.group(s) and self.group(s)["name"] == first)
        (s.tmp / f"go-{second}").write_text("")
        self.finished(s, second)
        self.assertEqual(s.stands(second), "In the merge line, 1 is before it")
        s.hub.green = True
        s.until(lambda: s.done(first))
        s.step()
        self.assertEqual(s.world.runner.records[second].phase, "write")
        s.until(lambda: s.done(second))
        self.assertEqual((s.runs(second), git(s.bare, "show", "main:shared.txt")), (2, "both"))

    def test_what_fails_only_together_with_main_goes_back_to_a_writer_with_the_log(self):
        s = self.scene(check="test ! -f moved.txt || test -f work-1-1.txt || { echo they do not go together; false; }", lanes=1)
        key = s.ticket(review=["pass hang"])
        s.until(lambda: s.runs(key, "review") == 1)
        s.commit_main("moved.txt", "on\n")
        (s.tmp / f"go-{key}").write_text("")
        s.until(lambda: s.done(key))
        self.assertEqual((s.runs(key), s.runs(key, "review")), (2, 2))
        self.assertIn("they do not go together", s.brief(key, n=1))

    def test_a_test_in_the_line_that_this_mac_broke_runs_once_more(self):
        s = self.scene(check='test ! -f moved.txt || { echo x >> ../../../checks; test "$(grep -c x ../../../checks)" -gt 1; } || { echo No space left on device; false; }')
        key = s.ticket(review=["pass hang"])
        s.until(lambda: s.runs(key, "review") == 1)
        s.commit_main("moved.txt", "on\n")
        (s.tmp / f"go-{key}").write_text("")
        s.until(lambda: s.done(key))
        self.assertEqual((s.runs(key), (s.tmp / "checks").read_text().count("x")), (1, 2))

    def test_a_test_in_the_line_that_cannot_run_or_never_ends_ends_in_those_words(self):
        for check, words in (("test ! -f moved.txt || no-such-tool", "check could not run"), ("test ! -f moved.txt || { touch ../../../hanging-$PPID; sleep 30; }", "check not finished after 3 minutes")):
            with self.subTest(words):
                s = self.scene(check=check, check_minutes=3)
                key = s.ticket(review=["pass hang"])
                s.until(lambda: s.runs(key, "review") == 1)
                s.commit_main("moved.txt", "on\n")
                (s.tmp / f"go-{key}").write_text("")
                s.until(lambda: words in s.log(), minutes=2)

    def test_the_test_of_the_line_goes_before_the_first_tests_of_other_changes(self):
        s = self.scene(lanes=2, checks=1, check="echo $(git log -1 --format=%s) >> ../../../order; test ! -f ../../../slow || { touch ../../../hanging-$PPID; while [ ! -f ../../../go ]; do sleep 0.02; done; }")
        first = s.ticket(review=["pass hang"])
        s.until(lambda: s.runs(first, "review") == 1)
        (s.tmp / "slow").write_text("")
        others = [s.ticket(), s.ticket()]
        s.until(lambda: any(rec.phase == "check" and rec.proc for rec in s.world.runner.records.values()))
        s.commit_main("moved.txt", "on\n")
        (s.tmp / f"go-{first}").write_text("")
        s.until(lambda: self.group(s))
        s.step()
        self.assertEqual(s.stands(first), "Waits for a place to test")
        (s.tmp / "slow").unlink()
        (s.tmp / "go").write_text("")
        s.until(lambda: all(map(s.done, [first, *others])))
        self.assertIn(f"Merge main into pushboat/{first}", (s.tmp / "order").read_text().splitlines()[2])

    def test_stop_all_stops_what_only_github_works_on_and_what_the_owner_approved_still_merges(self):
        s = self.on_github(merge="protected", lanes=3)
        approved, plain, tested = s.ticket(write=["package"]), s.ticket(review=["pass hang"]), s.ticket()
        s.until(lambda: s.asked(approved))
        s.until(lambda: s.done(tested))
        waits = s.ticket()
        s.hub.green = False
        s.commit_main("moved.txt", "on\n")
        s.press(approved)
        s.until(lambda: self.group(s) and self.group(s)["name"] == approved and s.world.runner.records[waits].phase == "check")
        s.world.set_pause(True)
        s.hub.offline = True
        Belt(settings.home(), s.world, s.now, settings.project()).stop_all()
        self.assertEqual({key: rec.result for key, rec in s.world.runner.records.items() if key != approved}, {plain: "stopped: stopped by you", waits: "stopped: stopped by you"})
        s.hub.offline, s.hub.green = False, True
        s.until(lambda: s.done(approved), minutes=3)
        for _ in range(4):
            s.step()
        self.assertEqual([s.done(key) for key in (plain, waits)], [False, False])
        s.world.set_pause(False)
        (s.tmp / f"go-{plain}").write_text("")
        s.until(lambda: s.done(plain) and s.done(waits))

    def test_stop_all_stops_a_change_in_the_line_and_its_test(self):
        s = self.scene(check="test ! -f moved.txt || { echo $PPID > ../../../pid; touch ../../../hanging-$PPID; while [ ! -f ../../../go ]; do sleep 0.02; done; }")
        key = s.ticket(review=["pass hang"])
        s.until(lambda: s.runs(key, "review") == 1)
        s.commit_main("moved.txt", "on\n")
        (s.tmp / f"go-{key}").write_text("")
        s.until(lambda: (s.tmp / "pid").exists())
        run = s.world.line.run()
        s.world.set_pause(True)
        Belt(settings.home(), s.world, s.now, settings.project()).stop_all()
        self.assertEqual((agent.running(run), self.group(s), s.result(key)), (False, None, "stopped: stopped by you"))
        (s.tmp / "go").write_text("")
        for _ in range(4):
            s.step()
        self.assertEqual(s.hub.merges, [])
        s.world.set_pause(False)
        s.until(lambda: s.done(key))
        self.assertEqual((s.runs(key), s.runs(key, "review")), (1, 1))

    def test_a_stop_that_is_pressed_as_the_test_of_the_line_passes_comes_in_time(self):
        s = self.on_github()
        key = s.ticket(review=["pass hang"])
        s.until(lambda: s.runs(key, "review") == 1)
        for _ in range(3):
            s.step()  # its first test passes meanwhile
        s.hub.green = False
        s.commit_main("moved.txt", "on\n")
        (s.tmp / f"go-{key}").write_text("")
        s.until(lambda: s.stands(key).startswith("Being tested with"))
        s.hub.check(self.group(s)["commit"], "test")
        s.press(key, "stop")
        s.step(3)
        self.assertEqual((s.hub.merges, s.result(key)), ([], "stopped: stopped by you"))

    def test_a_stop_that_is_pressed_in_the_look_right_before_the_merge_comes_in_time(self):
        s = self.on_github()
        key = s.ticket()
        rules = s.world.runner.advance

        def advance(rec, now):
            if self.group(s) and self.group(s)["passed"] and not s.world.pending():
                s.press(key, "stop")
            return rules(rec, now)
        with mock.patch.object(s.world.runner, "advance", advance):
            s.until(lambda: s.result(key))
        self.assertEqual((s.hub.merges, s.result(key)), ([], "stopped: stopped by you"))

    def test_a_finished_change_that_goes_on_after_a_stop_needs_no_lane(self):
        s = self.on_github(lanes=1, green=False)
        key = s.ticket()
        s.until(lambda: s.hub.data.checks)
        s.hub.follow()
        s.hub.check(s.hub.ref(f"pushboat/{key}"), "test")
        s.commit_main("moved.txt", "on\n")
        s.until(lambda: self.group(s))
        s.press(key, "stop")
        s.until(lambda: s.asked(key))
        other = s.ticket(write=["commit hang"])
        s.until(lambda: s.runs(other) == 1)
        s.press(key, "back")
        s.hub.green = True
        s.until(lambda: s.done(key))
        self.assertEqual((s.runs(key), s.done(other), lanes.holders()), (1, False, {1: other}))

    def test_when_the_file_of_the_line_is_damaged_the_line_goes_on(self):
        for how in HOW:
            with self.subTest(how):
                s = self.on_github(green=False)
                key = s.ticket()
                s.until(lambda: s.hub.data.checks)
                s.hub.follow()
                s.hub.check(s.hub.ref(f"pushboat/{key}"), "test")
                s.commit_main("moved.txt", "on\n")
                s.until(lambda: self.group(s))
                HOW[how](settings.project() / "line.json")
                s.boot()
                s.hub.green = True
                s.until(lambda: s.done(key))
                self.assertEqual((s.runs(key), s.hub.merges), (1, [f"pushboat/{key}"]))


    def test_a_test_that_nobody_remembers_is_ended_before_the_next_one_uses_its_folder(self):
        s = self.scene(check="test ! -f moved.txt || { echo $PPID >> ../../../pids; touch ../../../hanging-$PPID; while [ ! -f ../../../go ]; do sleep 0.02; done; }")
        key = s.ticket(review=["pass hang"])
        s.until(lambda: s.runs(key, "review") == 1)
        s.commit_main("moved.txt", "on\n")
        (s.tmp / f"go-{key}").write_text("")
        s.until(lambda: (s.tmp / "pids").exists())
        old = s.world.line.run()
        (settings.project() / "line.json").unlink()
        s.boot()
        s.until(lambda: len((s.tmp / "pids").read_text().split()) == 2)
        self.assertEqual((agent.running(old), agent.running(s.world.line.run())), (False, True))
        (s.tmp / "go").write_text("")
        s.until(lambda: s.done(key))


class Together(Case):
    def together(self, s, *tickets, reviews=(), **how):
        """Changes that all stand in the line when it takes its next step."""
        keys = [s.ticket(review=["pass", *reviews], **{**how, **one}) for one in tickets]
        with mock.patch.object(s.world.line, "step"):  # they come while the line is at something else
            self.finished(s, *keys)
        return keys

    def merged(self, s, *keys):
        """Whether GitHub shows the pull request of each as merged, and each issue is closed."""
        shown = {p["ref"] for p in s.hub.data.pulls.values() if p["merged"]}
        return all(s.done(key) and f"pushboat/{key}" in shown for key in keys)

    def line_pulls(self, s):
        return [p for p in s.hub.data.pulls.values() if p["ref"].startswith("pushboat-line/")]

    def spent(self, s, *keys):
        """The agents that each of these had, as (writers, reviewers), and the investigations."""
        return {(s.runs(key), s.runs(key, "review")) for key in keys}, s.runs("investigate", "investigate")


class Groups(Together):
    def test_changes_that_wait_together_are_tested_one_time_and_merge_together(self):
        s = self.on_github()
        keys = self.together(s, {}, {}, {})
        heads = {key: s.hub.ref(f"pushboat/{key}") for key in keys}
        first, second, third = keys
        s.until(lambda: s.stands(keys[0]).startswith("Being tested with"))
        self.assertEqual([s.stands(key) for key in keys], [f"Being tested with #{second} and #{third}, then merged", f"Being tested with #{first} and #{third}, then merged",
                                                           f"Being tested with #{first} and #{second}, then merged"])
        self.assertEqual({key: s.hub.ref(f"pushboat/{key}") for key in keys}, heads)  # nobody touched the branches of the changes
        s.until(lambda: self.merged(s, *keys))
        self.assertEqual(s.hub.groups, [[f"pushboat/{key}" for key in keys]])
        self.assertEqual(len(s.hub.data.checks), 4)  # one for each change alone, and one for all of them
        pull, = self.line_pulls(s)
        self.assertEqual((pull["title"], pull["merged"]), ("Merge #4, #5 and #6", True))
        for number in (4, 5, 6):  # a title is quoted: "Fix #12" in it would close that issue
            self.assertIn(f"- #{number} `Thing {number - 3}`", pull["body"])
        s.step()
        self.assertEqual(git(s.bare, "for-each-ref", "--format=%(refname)", "refs/heads/pushboat", "refs/heads/pushboat-line"), "")
        rows = s.world.history.all("SELECT ticket, result, fixes FROM tickets ORDER BY ticket")
        self.assertEqual(rows, [{"ticket": key, "result": "merged", "fixes": 0} for key in keys])
        self.assertEqual({row["note"] for row in s.world.history.all("SELECT note FROM spans WHERE ticket = ? AND kind = 'c'", first)}, {"", f"In the merge line, with #{second} and #{third}"})

    def test_a_project_that_tests_on_this_mac_tests_them_together_in_a_folder_of_its_own(self):
        s = self.scene(check="ls | grep -c work- >> ../../../tested; test ! -f broken")
        keys = self.together(s, {}, {}, {})
        s.until(lambda: self.merged(s, *keys))
        self.assertEqual((sorted((s.tmp / "tested").read_text().split()), lanes.holders()), (["1", "1", "1", "3"], {}))
        self.assertEqual(s.hub.groups, [[f"pushboat/{key}" for key in keys]])

    def test_when_a_group_fails_each_is_tested_alone_and_only_the_one_that_fails_goes_back(self):
        s = self.scene(check="test ! -f one.txt || test ! -f two.txt || { echo one and two do not go together; false; }")
        good, one, two = self.together(s, {}, {"write": ["file=one.txt=1"]}, {"write": ["file=two.txt=2", "mend"]}, reviews=["pass"])
        s.behave[two]["write"] = ["file=two.txt=2", "file=one.txt=gone"]
        s.until(lambda: self.group(s))
        s.commit_main(".pushboat/check.md", "Before a merge: `test ! -f one.txt || test ! -f two.txt || grep -q gone one.txt || { echo one and two do not go together; false; }`\n")
        s.save_behave()
        s.until(lambda: self.merged(s, good, one, two), steps=90)
        self.assertEqual([s.runs(key) for key in (good, one, two)], [1, 1, 2])
        self.assertIn("one and two do not go together", s.brief(two, n=1))
        self.assertIn(f"the test of #{good}, #{one} and #{two} in the merge line is over: its test failed", s.log())

    def test_a_change_that_does_not_fit_onto_the_others_waits_for_the_next_group(self):
        s = self.on_github()
        first, other, last = self.together(s, {"write": ["shared"]}, {"write": ["shared", "settle"]}, {}, reviews=["pass"])
        s.until(lambda: self.group(s))
        self.assertEqual((sorted(self.group(s)["keys"]), s.stands(other)), ([first, last], "In the merge line, 2 are before it"))
        s.until(lambda: self.merged(s, first, other, last))
        self.assertEqual((s.hub.groups, s.runs(other)), ([[f"pushboat/{first}", f"pushboat/{last}"]], 2))

    def test_five_at_most_go_together(self):
        s = self.on_github(lanes=6)
        keys = self.together(s, *[{}] * 6)
        s.until(lambda: self.merged(s, *keys), steps=90)
        self.assertEqual([len(one) for one in s.hub.groups], [5])

    def test_a_change_that_leaves_its_group_ends_it_and_the_others_form_a_new_one(self):
        for what in ("a stop", "a commit", "a mark taken off"):
            with self.subTest(what):
                s = self.on_github(green=True)
                keys = self.together(s, {}, {}, {}, reviews=["pass"])
                s.hub.green = False
                s.until(lambda: self.group(s) and self.group(s)["sent"])
                old, leaves = self.group(s)["name"], keys[1]
                if what == "a stop":
                    s.press(leaves, "stop")
                elif what == "a commit":
                    s.commit_main("by-hand.txt", "mine\n", branch=f"pushboat/{leaves}")
                else:
                    s.issue(leaves)["labels"].remove("ready")
                    s.world.look_again()
                s.until(lambda: self.group(s) and self.group(s)["name"] != old)
                self.assertEqual(sorted(self.group(s)["keys"]), [keys[0], keys[2]])
                s.step()
                gone = next(p for p in self.line_pulls(s) if p["ref"] == old)
                self.assertEqual((gone["state"], gone["merged"], s.hub.ref(old)), ("closed", False, ""))
                s.hub.green = True
                s.until(lambda: self.merged(s, keys[0], keys[2]))
                if what == "a commit":
                    s.until(lambda: self.merged(s, leaves))
                    self.assertEqual((s.runs(leaves, "review"), s.on_main("by-hand.txt")), (2, True))
                else:
                    self.assertFalse(s.done(leaves))

    def test_a_project_that_allows_no_merge_commits_has_no_groups(self):
        s = self.on_github()
        s.hub.data.merge_methods["allow_merge_commit"] = False
        keys = self.together(s, {}, {})
        s.until(lambda: self.merged(s, *keys))
        self.assertEqual((s.hub.groups, self.line_pulls(s)), ([], []))

    def test_after_github_refused_a_group_they_go_one_at_a_time_until_the_rules_change(self):
        s = self.on_github()
        s.hub.data.refuses["pushboat-line/"] = "Changes must be made through the merge queue"
        keys = self.together(s, {}, {})
        s.until(lambda: self.merged(s, *keys))
        self.assertEqual((len(self.line_pulls(s)), s.hub.groups), (1, []))
        s.boot()
        more = self.together(s, {}, {})
        s.until(lambda: self.merged(s, *more))
        self.assertEqual(len(self.line_pulls(s)), 1)  # it is not tried again
        s.hub.data.refuses.clear()
        s.hub.data.rules = [{"type": "required_status_checks"}, {"type": "deletion"}]
        s.boot()
        last = self.together(s, {}, {})
        s.until(lambda: self.merged(s, *last))
        self.assertEqual(s.hub.groups, [[f"pushboat/{key}" for key in last]])

    def test_a_group_never_carries_a_change_past_what_github_has_against_it(self):
        for when in ("before the group", "while it is tested"):
            with self.subTest(when):
                s = self.on_github()
                s.behave["investigate"] = {"decision": "ask", "cause": "A person asked for a change.", "question": "Is it done?", "pick": "Yes"}
                keys = self.together(s, {}, {}, {})
                pull = next(p for p in s.hub.data.pulls.values() if p["ref"] == f"pushboat/{keys[0]}")
                if when == "while it is tested":
                    s.hub.green = False
                    s.until(lambda: self.group(s) and self.group(s)["sent"])
                pull["blocked"] = "Changes were requested by a person with write access"
                s.hub.green = True
                s.until(lambda: self.merged(s, *keys[1:]) and s.asked(keys[0]))
                self.assertFalse(pull["merged"])
                self.assertIn("merge refused: Changes were requested", s.log())

    def test_a_pull_request_that_a_person_closes_in_the_last_moment_is_not_carried_in_by_its_group(self):
        s = self.on_github()
        keys = self.together(s, {}, {}, {})
        pull, merge = next(p for p in s.hub.data.pulls.values() if p["ref"] == f"pushboat/{keys[1]}"), s.world.line.merge

        def closed_first(now):
            if pull["state"] == "open" and self.group(s)["passed"]:
                s.world.owner.call("PATCH", f"repos/larkspur/birdlist/pulls/{pull['number']}", {"state": "closed"})
            return merge(now)
        with mock.patch.object(s.world.line, "merge", closed_first):
            s.until(lambda: self.merged(s, keys[0], keys[2]) and s.asked(keys[1]))
        self.assertEqual((pull["merged"], s.on_main(f"work-{keys[1]}-0.txt"), s.runs("investigate", "investigate")), (False, False, 0))

    def test_a_change_whose_commit_is_in_main_is_merged_also_when_its_issue_closed_first(self):
        """As with "Closes #12" in a commit: GitHub closes the issue in the second of the merge, and marks the pull request later."""
        s = self.on_github()
        keys = self.together(s, {}, {}, {})
        s.hub.late = 2
        s.until(lambda: s.hub.groups)
        for key in keys:
            s.issue(key).update(state="CLOSED", reason="COMPLETED")
        s.until(lambda: self.merged(s, *keys))
        for _ in range(3):
            s.step()
        self.assertEqual(s.world.history.all("SELECT ticket, result FROM tickets ORDER BY ticket"), [{"ticket": key, "result": "merged"} for key in keys])
        self.assertEqual(s.world.runner.records, {})

    def test_a_change_to_what_github_runs_goes_alone(self):
        s = self.on_github()
        flow = s.ticket(write=["workflow"])
        s.until(lambda: s.asked(flow))
        s.press(flow)
        s.until(lambda: s.result(flow).startswith("waits for approval to merge"))
        with mock.patch.object(s.world.line, "step"):
            s.press(flow)
            plain, other = s.ticket(), s.ticket()
            self.finished(s, plain, other)
        self.assertEqual(s.world.runner.records[flow].phase, "merge")
        s.until(lambda: self.merged(s, plain, other, flow))
        self.assertEqual(s.hub.groups, [[f"pushboat/{plain}", f"pushboat/{other}"]])

    def test_when_somebody_closes_the_pull_request_of_a_group_they_go_one_at_a_time(self):
        s = self.on_github()
        keys = self.together(s, {}, {})
        s.hub.green = False
        s.until(lambda: self.group(s) and self.group(s)["sent"])
        s.world.owner.call("PATCH", f"repos/larkspur/birdlist/pulls/{self.group(s)['pr']}", {"state": "closed"})
        s.hub.green = True
        s.until(lambda: self.merged(s, *keys))
        self.assertEqual(s.hub.groups, [])

    def test_what_the_owner_approved_goes_first(self):
        s = self.on_github(merge="protected")
        s.hub.data.merge_methods["allow_merge_commit"] = False  # one at a time, to see the order
        asks = s.ticket(write=["package"])
        s.until(lambda: s.asked(asks))
        first, second = self.together(s, {}, {})
        s.hub.green = False
        s.commit_main("moved.txt", "on\n")
        s.until(lambda: self.group(s) and self.group(s)["name"] == first)
        s.press(asks)
        s.step()
        s.commit_main("again.txt", "on\n")  # so the line forms its group anew
        s.until(lambda: self.group(s) and self.group(s)["name"] == asks)
        self.assertEqual(s.stands(second), "In the merge line, 2 are before it")
        s.hub.green = True
        s.until(lambda: self.merged(s, asks, first, second))
        self.assertEqual(s.hub.merges[0], f"pushboat/{asks}")

    def test_a_group_that_nobody_remembers_is_taken_away_from_github(self):
        s = self.on_github()
        keys = self.together(s, {}, {})
        s.hub.green = False
        s.until(lambda: self.group(s) and self.group(s)["sent"])
        old = self.group(s)["name"]
        (settings.project() / "line.json").unlink()
        s.boot()
        s.hub.green = True
        s.until(lambda: self.merged(s, *keys))
        self.assertEqual((s.hub.ref(old), [p["state"] for p in self.line_pulls(s) if p["ref"] == old]), ("", ["closed"]))
        self.assertEqual([s.runs(key) for key in keys], [1, 1])

    def test_a_member_ends_when_github_marks_its_pull_request_and_its_branch_stays_until_then(self):
        s = self.on_github()
        keys = self.together(s, {}, {})
        s.hub.late = 3  # steps until GitHub marks what a merge brought in
        s.until(lambda: s.hub.groups)
        s.step()
        self.assertEqual([s.stands(key) for key in keys], ["Merged, and GitHub closes its pull request"] * 2)
        self.assertTrue(all(s.hub.ref(f"pushboat/{key}") for key in keys))
        s.until(lambda: self.merged(s, *keys))


class WhatNoAgentCanEnd(Together):
    """GitHub that starts no test, and a status that nobody reports: the changes hold, the owner hears of it, and no agent is spent."""
    RESTART = {"decision": "restart", "cause": "nothing is wrong", "tell": "nothing"}

    def test_when_github_starts_no_test_the_changes_hold_until_it_does(self):
        for where in ("before the first test", "in the merge line"):
            with self.subTest(where):
                s = self.on_github()
                s.behave["investigate"] = self.RESTART
                if where == "in the merge line":
                    keys = self.together(s, {}, {}, {})
                    s.hub.starts = s.hub.green = False
                    s.commit_main("moved.txt", "on\n")
                else:
                    s.hub.starts = s.hub.green = False
                    keys = [s.ticket() for _ in range(3)]
                    s.until(lambda s=s, keys=keys: all(s.runs(key, "review") for key in keys))
                with mock.patch.object(s.world, "notify") as told:
                    for _ in range(25):
                        s.step(2)
                hold, behind = "GitHub has started no test yet", "GitHub keeps it waiting, so the others go first"
                self.assertEqual(sorted(s.stands(key) for key in keys), [hold] * 3 if where == "before the first test" else [hold, behind, behind])
                self.assertEqual([one.args[0] for one in told.call_args_list], ["GitHub starts no tests"])
                s.hub.starts = s.hub.green = True
                s.until(lambda s=s, keys=keys: self.merged(s, *keys))
                self.assertEqual(self.spent(s, *keys), ({(1, 1)}, 0))

    def test_when_only_this_change_gets_no_test_github_is_asked_again_and_no_agent_is_spent(self):
        for why in ("GitHub lost it", "its commit says so"):
            with self.subTest(why):
                s = self.on_github()
                s.behave["investigate"] = self.RESTART
                key = s.ticket(write=["skips" if why == "its commit says so" else "commit"], review=["pass hang"])
                s.hub.starts = s.hub.green = False
                s.until(lambda s=s: s.hub.data.pulls)
                if why == "GitHub lost it":
                    s.hub.lost.add(s.hub.ref(f"pushboat/{key}"))
                s.hub.starts = s.hub.green = True
                s.until(lambda s=s, key=key: s.runs(key, "review") == 1)
                (s.tmp / f"go-{key}").write_text("")
                other = s.ticket()
                s.until(lambda s=s, key=key: s.done(key))
                self.assertEqual(self.spent(s, key, other), ({(1, 1)}, 0))

    def test_when_the_owner_stops_a_change_that_holds_and_continues_it_github_is_asked_again(self):
        for where in ("before the first test", "in the merge line"):
            with self.subTest(where):
                s = self.on_github()
                s.behave["investigate"] = self.RESTART
                if where == "in the merge line":
                    key, = self.together(s, {})
                    s.commit_main("moved.txt", "on\n")
                    s.hub.starts = s.hub.green = False
                    s.until(lambda s=s: self.group(s) and self.group(s)["sent"])
                    s.hub.lost.add(self.group(s)["commit"])
                else:
                    s.hub.starts = s.hub.green = False
                    key = s.ticket()
                    s.until(lambda s=s: s.hub.data.pulls)
                    s.hub.lost.add(s.hub.ref(f"pushboat/{key}"))
                s.hub.starts = s.hub.green = True
                s.until(lambda s=s, key=key: s.stands(key) == "GitHub has started no test yet")
                s.press(key, "stop")
                s.until(lambda s=s, key=key: s.asked(key))
                s.press(key, "back")
                s.until(lambda s=s, key=key: s.done(key))
                self.assertEqual(self.spent(s, key), ({(1, 1)}, 0))

    def reported_late(self, s, minutes, shown=True):
        """One more status that the rules ask for, some minutes after the tests ended. shown: whether GitHub lists it before that, or only refuses the merge."""
        follow, passed = s.hub.follow, {}

        def followed():
            follow()
            for pull in s.hub.data.pulls.values():
                sha = pull["sha"]
                if pull["state"] == "open" and any(one["conclusion"] == "success" for one in s.hub.data.checks.get(sha, ())):
                    there = (s.now - passed.setdefault(sha, s.now)).total_seconds() >= 60 * minutes()
                    s.hub.data.statuses[sha] = [{"state": "success" if there else "expected", "context": "codecov/patch"}] if there or shown else []
                    pull["blocked"] = "" if there else 'Required status check "codecov/patch" is expected.'
        s.hub.follow = followed

    def test_a_status_that_comes_some_minutes_after_the_tests_is_waited_for(self):
        for shown in (True, False):
            with self.subTest(shown):
                s = self.on_github()
                s.behave["investigate"] = self.RESTART
                self.reported_late(s, lambda: 6, shown)
                keys = [s.ticket() for _ in range(3)]
                s.until(lambda s=s, keys=keys: self.merged(s, *keys), steps=120)
                self.assertEqual((self.spent(s, *keys), s.world.line.may_group()), (({(1, 1)}, 0), True))

    def test_a_status_that_nobody_reports_is_a_hold_with_its_name(self):
        for shown in (True, False):
            with self.subTest(shown):
                s, minutes = self.on_github(), [10 ** 6]
                s.behave["investigate"] = self.RESTART
                self.reported_late(s, lambda minutes=minutes: minutes[0], shown)
                key = s.ticket()
                s.until(lambda s=s, key=key: s.stands(key) == "GitHub waits for “codecov/patch”")
                with mock.patch.object(s.world, "notify") as told:
                    for _ in range(25):
                        s.step(2)
                        self.assertEqual(s.stands(key), "GitHub waits for “codecov/patch”")
                self.assertEqual([one.args[0] for one in told.call_args_list], ["GitHub waits for “codecov/patch”"])
                minutes[0] = 0
                s.until(lambda s=s, key=key: s.done(key))
                self.assertEqual(self.spent(s, key), ({(1, 1)}, 0))

    def test_a_change_that_github_keeps_waiting_holds_up_no_other_one(self):
        for shown in (True, False):  # whether GitHub lists the status before it comes, or only refuses the merge
            with self.subTest(shown):
                s, there = self.on_github(), []
                s.behave["investigate"] = self.RESTART
                first, = self.together(s, {})
                s.commit_main("moved.txt", "on\n")
                follow = s.hub.follow

                def followed(s=s, follow=follow, there=there, shown=shown):
                    follow()
                    for pull in s.hub.data.pulls.values():
                        if pull["ref"] == "pushboat/1" and pull["state"] == "open" and any(one["conclusion"] == "success" for one in s.hub.data.checks.get(pull["sha"], ())):
                            s.hub.data.statuses[pull["sha"]] = [{"state": "success" if there else "expected", "context": "codecov/patch"}] if there or shown else []
                            pull["blocked"] = "" if there else 'Required status check "codecov/patch" is expected.'
                s.hub.follow = followed
                with mock.patch.object(s.world, "notify") as told:
                    s.until(lambda s=s, first=first: s.stands(first) == "GitHub waits for “codecov/patch”")
                    others = [s.ticket() for _ in range(3)]
                    s.until(lambda s=s, first=first: s.stands(first) == "GitHub keeps it waiting, so the others go first", minutes=3)
                    s.until(lambda s=s, others=others: self.merged(s, *others), minutes=2)
                    self.assertFalse(s.done(first))
                self.assertEqual([one.args[0] for one in told.call_args_list], ["GitHub waits for “codecov/patch”"])
                there.append(True)
                s.until(lambda s=s, first=first: s.done(first))
                self.assertEqual(self.spent(s, first, *others), ({(1, 1)}, 0))

    def test_when_github_lost_what_it_was_sent_the_changes_merge_with_nobody_there(self):
        s = self.on_github()
        s.behave["investigate"] = self.RESTART
        keys = self.together(s, {}, {}, {})
        s.hub.starts = s.hub.green = False
        s.commit_main("moved.txt", "on\n")
        for _ in range(25):  # an outage, in which it forgets every commit
            s.step()
            s.hub.lost |= {pull["sha"] for pull in s.hub.data.pulls.values()}
        s.hub.starts = s.hub.green = True
        s.until(lambda: self.merged(s, *keys), steps=150)
        self.assertEqual(self.spent(s, *keys), ({(1, 1)}, 0))

    def test_a_change_that_never_gets_its_status_is_sent_again_five_times_at_most(self):
        s = self.on_github()
        self.reported_late(s, lambda: 10 ** 6)
        key = s.ticket()
        with mock.patch.object(runner, "ASK_AFTER", 300), mock.patch.object(runner, "REPORTED", 120):
            for _ in range(75):  # it is sent again after 5, 10, 20, 40 and 80 minutes, and would be after 160
                s.step(5)
        sent = [line for line in s.log().splitlines() if "GitHub keeps it waiting, so its check is asked for again" in line]
        self.assertEqual((len(sent), s.stands(key), self.spent(s, key)), (5, "GitHub waits for “codecov/patch”", ({(1, 1)}, 0)))

    def test_a_second_wait_for_github_on_one_day_has_a_notice_of_its_own(self):
        s = self.on_github()
        with mock.patch.object(s.world, "notify") as told:
            for times in (1, 2):
                s.hub.starts = s.hub.green = False
                key = s.ticket()
                s.until(lambda key=key: s.stands(key) == "GitHub has started no test yet")
                for _ in range(5):
                    s.step(5)
                self.assertEqual([one.args[0] for one in told.call_args_list], ["GitHub starts no tests"] * times)
                s.hub.starts = s.hub.green = True
                s.until(lambda key=key: s.done(key))
                s.step(150)

    def test_a_status_that_comes_too_late_for_groups_does_not_turn_groups_off(self):
        s, late = self.on_github(), True
        follow = s.hub.follow

        def followed():
            follow()
            for pull in self.line_pulls(s):
                pull["blocked"] = 'Required status check "codecov/patch" is expected.' if late else ""
        s.hub.follow = followed
        for late in (True, True, False):
            keys = self.together(s, {}, {})
            s.until(lambda keys=keys: self.merged(s, *keys), minutes=2)
        self.assertEqual((len(self.line_pulls(s)), s.hub.groups), (3, [[f"pushboat/{key}" for key in keys]]))

    def test_after_two_groups_that_failed_for_nothing_there_are_none_until_the_rules_change(self):
        """As with a check that reads the title of the pull request, or one that never starts for the branch of a group."""
        for how in ("fails", "gets no test"):
            with self.subTest(how):
                s = self.on_github()
                follow = s.hub.follow

                def followed(s=s, follow=follow, how=how):
                    for pull in self.line_pulls(s) if how == "gets no test" else ():
                        s.hub.lost.add(s.hub.ref(pull["ref"]))
                    follow()
                    for pull in self.line_pulls(s):
                        for one in s.hub.data.checks.get(pull["sha"], ()):
                            one["conclusion"] = one["conclusion"] and "failure"
                s.hub.follow = followed
                every = []
                for tried in (1, 2, 2):
                    keys = self.together(s, {}, {})
                    s.until(lambda s=s, keys=keys: self.merged(s, *keys))
                    self.assertEqual(len(self.line_pulls(s)), tried)
                    every += keys
                self.assertEqual(self.spent(s, *every), ({(1, 1)}, 0))
                s.hub.data.rules = [{"type": "required_status_checks"}, {"type": "deletion"}]
                s.boot()
                keys = self.together(s, {}, {})
                s.until(lambda s=s, keys=keys: self.merged(s, *keys))
                self.assertEqual(len(self.line_pulls(s)), 3)


class AStepThatFails(Together):
    def ask(self, s):
        s.behave["investigate"] = {"decision": "ask", "cause": "It cannot go on.", "question": "What now?", "pick": "Wait"}

    def test_a_push_that_github_refuses_again_and_again_ends_with_a_question(self):
        """The look at each change works in between, which says nothing of the push."""
        s = self.on_github()
        self.ask(s)
        keys = self.together(s, {}, {})
        s.commit_main("moved.txt", "on\n")
        hook = s.bare / "hooks/pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho 'GH013: Repository rule violations found' >&2; exit 1\n")
        hook.chmod(0o755)
        s.until(lambda: all(map(s.asked, keys)), steps=40)
        self.assertEqual(self.spent(s, *keys)[0], {(1, 1)})
        self.assertIn("the push step failed", s.log())

    def test_when_the_folder_for_the_test_cannot_be_made_a_group_goes_apart_and_each_ends_with_a_question(self):
        s = self.scene()
        self.ask(s)
        keys, real, said = self.together(s, {}, {}), lanes.at_commit, []

        def at_commit(path, commit):
            if path.name == "line":
                raise lanes.LaneError("error: unable to create file a/b.txt: File name too long")
            return real(path, commit)
        s.commit_main("moved.txt", "on\n")
        with mock.patch.object(lanes, "at_commit", at_commit):
            for _ in range(40):
                s.step()
                said += [s.stands(key) for key in keys]
        self.assertEqual(([s.asked(key) for key in keys], [one for one in said if one.startswith("Being tested")]), ([True, True], []))
        self.assertEqual(self.spent(s, *keys), ({(1, 1)}, 1))  # one question for both

    def test_when_only_a_group_cannot_go_on_its_changes_merge_alone(self):
        s = self.scene()
        keys, real = self.together(s, {}, {}), lanes.at_commit

        def at_commit(path, commit):
            if path.name == "line" and s.world.line.many:
                raise lanes.LaneError("error: unable to create file a/b.txt: File name too long")
            return real(path, commit)
        with mock.patch.object(lanes, "at_commit", at_commit):
            s.until(lambda: self.merged(s, *keys))
        self.assertEqual((s.hub.groups, self.spent(s, *keys)), ([], ({(1, 1)}, 0)))


if __name__ == "__main__":
    unittest.main()
