"""The list of open points through the whole runner: what an agent says in a form that nobody foresaw loses nothing, settles nothing that is not its own to settle,
and holds up no other issue."""
import json
import unittest

from pushboat import settings
from tests.test_runner import Case

NUMBERED = "### Goal\nExport the list.\n\n### Done when\nPoint 1: the CSV export works.\nPoint 2: an empty list has a text.\n"


def report(*lines, done="none", checked="none"):
    return "\n".join(("Changed: the menu", "Ran: npm test, passed", "Cause: a typo", *lines, f"Not done: {done}", f"Not checked: {checked}"))


def fault(title="the list is empty", severity="S2", line=1, file="a.txt", **proof):
    return {"title": title, "severity": severity, "file": file, "line": line, "proof": {"command": "cat a.txt", "output": "nothing", **proof}}


def review(*points, **more):
    """points: (number, state, why)."""
    return {"points": [dict(zip(("n", "state", "why"), one)) for one in points], "parts": [{"n": n, "state": "done", "where": "a.txt:1"} for n in (1, 2)],
            "needs_yes": [], "not_asked": [], "findings": [], **more}


OFFER = "Say `not so` with the reason, and a reviewer looks again."  # in the brief of a writer
KNOWN = [{"n": 1, "state": "done", "where": "a.txt:1"}, {"n": 2, "state": "known"}]


class OpenPoints(Case):
    def over(self, s, key):
        s.until(lambda: s.done(key) or s.asked(key))
        return s.done(key)

    def agents(self, s, key):
        return s.runs(key), s.runs(key, "review")

    def pull(self, s):
        return next(iter(s.hub.data.pulls.values()))["body"]

    def filed(self, s):
        """The issues that Pushboat filed itself."""
        return [one for one in s.hub.data.issues.values() if one["body"].startswith("Filed by")]

    def test_a_file_that_lies_outside_the_lane_is_taken_along_through_no_link(self):
        for link in ("ln -sfn {out} review-proof", "mkdir -p review-proof; ln -sfn {out} review-proof/more", "mkdir -p review-proof; ln -sf {out}/diary.txt review-proof/diary.txt"):
            with self.subTest(link):
                s = self.scene(file_faults=True, check="true")
                (out := s.tmp / "outside").mkdir()
                (out / "diary.txt").write_text("made-up private words\n")
                s.commit_main(".pushboat/check.md", f"Before a merge: `true`\nBefore a lane: `{link.format(out=out)}`\n")
                key = s.ticket(write=["commit", "commit"])
                s.says(key, "review", 0, review(findings=[fault("the list is empty", "S2", 1), fault("the date is wrong", "S3", 90)]))
                s.says(key, "review", 1, review((1, "fixed", "it has a text"), (2, "open", "still 1970")))
                self.assertTrue(self.over(s, key))
                filed, = self.filed(s)
                for text in (s.brief(key, n=1), s.brief(key, "review", n=1), filed["body"]):
                    self.assertNotIn("made-up private words", text)

    def test_a_filed_fault_calls_nobody(self):
        s = self.scene(file_faults=True)
        key = s.ticket()
        s.says(key, "review", 0, review(findings=[fault("the types of @wren/list are wrong", "S3", 1, command="npx @wren/list --types")]))
        self.assertTrue(self.over(s, key))
        filed, = self.filed(s)
        self.assertEqual(filed["title"], "the types of @\u200bwren/list are wrong")
        self.assertIn("This is gone: the types of @\u200bwren/list are wrong.", filed["body"])
        self.assertIn("```\nnpx @wren/list --types\n```", filed["body"])

    def test_a_missing_part_that_stands_under_a_point_is_not_lost(self):
        lost = "- The text of the empty list: no time"
        for rule in ("Reviews: none\n", "Reviews: every change\n"):
            s = self.scene()
            s.commit_main(".pushboat/review.md", rule)
            key = s.ticket(write=["commit", "commit"])
            s.says(key, "write", 0, report(done="the CSV export"))
            s.says(key, "write", 1, report(done=f"\n- Point 1: fixed, the export writes a file now\n{lost}"))
            s.says(key, "review", 0, review((1, "fixed", "it writes a file"), (2, "open", "there is no text")))
            self.assertFalse(self.over(s, key))
            self.assertIn("Not built yet: The text of the empty list: no time (the last review: there is no text)." if "every" in rule else "Not built yet: The text of the empty list: no time.", s.result(key))

    def test_the_numbers_of_the_issue_itself_are_no_answers(self):
        s = self.scene()
        s.commit_main(".pushboat/review.md", "Reviews: none\n")
        key = s.ticket(write=["commit", "commit"], body=NUMBERED)
        s.says(key, "write", 0, report(done="\n- Point 1: the CSV export, it needs a library\n- Point 2: the text of the empty list, no time"))
        s.says(key, "write", 1, report("Point 1: open, there is no library", "Point 2: fixed, I saw the text"))
        self.assertFalse(self.over(s, key))
        self.assertIn("Point 2 (part, by the writer): Point 2: the text of the empty list, no time", s.brief(key, n=1))
        self.assertIn("Not built yet: Point 1: the CSV export, it needs a library, there is no library.", s.result(key))

    def test_the_owner_is_asked_about_what_needs_a_yes_whatever_a_writer_says_of_it(self):
        s = self.scene(check="true")
        s.commit_main(".pushboat/review.md", "Reviews: every change\nBlocks: S1, S2\nNo review: *.md, *.txt\n")
        key = s.ticket(write=["file=notes.md=the-new-server break", "mend"])
        s.says(key, "review", 0, review(findings=[fault()], needs_yes=["It sends the address to a new server"]))
        s.says(key, "write", 1, report("Point 1: fixed, I took it out", "Point 2: not so, the issue implies it"))
        self.assertFalse(self.over(s, key))
        self.assertIn("This needs your yes, because the issue did not ask for it: It sends the address to a new server.", s.result(key))
        self.assertEqual(self.agents(s, key), (2, 1))

    def test_none_beyond_an_open_point_is_no_new_part(self):
        s = self.scene()
        key = s.ticket(write=["commit", "commit"])
        s.says(key, "write", 0, report(done="the CSV export, it needs a library"))
        s.says(key, "write", 1, report("Point 1: open, the library is not there", done="none beyond point 1", checked="nothing beyond the open points"))
        s.says(key, "review", 0, review((1, "open", "not there")))
        self.assertFalse(self.over(s, key))
        self.assertEqual(s.result(key), "waits for approval to merge a part: Not built yet: the CSV export, it needs a library, the library is not there (the last review: not there).")

    def test_a_part_that_the_owner_did_without_is_not_asked_about_again_when_they_send_something_else_back(self):
        s = self.scene()
        key = s.ticket(write=["shared notdone", "commit notdone", "settle", "commit"], review=["pass", "extra"])
        s.until(lambda: s.asked(key))
        s.commit_main("shared.txt", "meanwhile\n")
        s.press(key)
        s.until(lambda: len(s.said(key)) == 2)
        self.assertNotIn("second half", s.result(key))
        s.hub.comment_as(int(key), "owner", "Take the script out.")
        s.press(key, "start")
        s.until(lambda: s.runs(key, "review") == 3 and s.asked(key))
        self.assertNotIn("second half", s.result(key))
        for given in (s.brief(key, n=3), s.brief(key, "review", n=2)):
            self.assertIn("- the second half", given[given.index("What the owner does without"):])
            self.assertIn("Take the script out.", given)

    def test_a_change_that_was_sent_back_leaves_the_small_faults_for_the_backlog(self):
        s = self.scene()
        key = s.ticket(write=["commit", "commit"], review=["extra small", "pass"])
        s.until(lambda: s.asked(key))
        s.hub.comment_as(int(key), "owner", "Take the script out.")
        s.says(key, "write", 1, report("Point 1: open, that is for the backlog", "Point 2: fixed, the script is out"))
        s.press(key, "start")
        s.until(lambda: s.runs(key, "review") == 2 and s.asked(key))
        given = s.brief(key, n=1)
        self.assertIn("(wrong, by the review): the list is empty", given)
        self.assertIn("The owner read this change and sent it back.", given)
        self.assertNotIn("the small ones too", given)
        s.press(key)
        s.until(lambda: s.done(key))
        self.assertEqual([one["title"] for one in self.filed(s)], ["the list is empty"])

    def denies(self, *answers, why=", the issue asks for an empty list", **how):
        """A review blocks what is right, and the writer changes nothing and says so. answers: what the reviews after that say."""
        s = self.scene(**how)
        s.hub.data.rules = [] if s.world.rules.check else [{"type": "required_status_checks"}]
        s.hub.green = True
        s.behave["investigate"] = {"decision": "ask", "cause": "c", "question": "Which?", "pick": "The first"}
        key = s.ticket(write=["commit"] + ["none"] * 9)
        s.says(key, "review", 0, review(findings=[fault()]))
        for n, state in enumerate(answers, 1):
            s.says(key, "review", n, review((1, state, "I read the issue again")))
        for n in range(1, 10):
            s.says(key, "write", n, report(f"Point 1: not so{why}"))
        self.over(s, key)
        return s, key

    def test_a_writer_who_says_that_the_review_is_wrong_is_heard_by_one_more_review(self):
        for how in ({}, {"check": ""}):
            s, key = self.denies("not so", **how)
            self.assertEqual((s.done(key), self.agents(s, key)), (True, (2, 2)), s.result(key))
            self.assertIn("The last writer says: not so, the issue asks for an empty list", s.brief(key, "review", n=1))

    def test_when_that_review_still_says_so_the_run_goes_on_as_after_any_repair_that_changed_nothing(self):
        s, key = self.denies("open", "not so")
        self.assertEqual((s.done(key), *self.agents(s, key), s.runs(key, "cause")), (False, 3, 2, 1))  # one time, and nobody looks for the same cause again
        self.assertTrue(s.result(key).startswith("writer could not do it: two repairs changed nothing. The last one said: not so, the issue asks"), s.result(key))
        self.assertIn(OFFER, s.brief(key, n=1))
        self.assertNotIn(OFFER, s.brief(key, n=2))
        self.assertIn("What stops the merge needs a change of the code now.", s.brief(key, n=2))
        self.assertIn("The last review left it open: I read the issue again. A writer had said: not so, the issue asks for an empty list", s.brief(key, n=2))

    def test_when_the_owner_says_something_new_a_reviewer_would_look_again(self):
        s, key = self.denies("open", "open")
        for n in range(3, 10):
            s.says(key, "write", n, report("Point 1: open, no idea"))
        s.press(key, "pick")  # their choice goes to the next writer
        s.until(lambda: s.runs(key) > 3)
        self.assertIn(OFFER, s.brief(key, n=3))

    def test_a_writer_and_a_reviewer_who_never_agree_take_no_more_agents_than_before(self):
        s = self.scene()
        s.behave["investigate"] = {"decision": "restart", "cause": "c", "tell": "look again"}
        key = s.ticket(write=["commit"] + ["none", "commit"] * 12)
        s.says(key, "review", 0, review(findings=[fault()]))
        for n in range(1, 25):
            s.says(key, "write", n, report("Point 1: not so, the issue asks for an empty list"))
            s.says(key, "review", n, review((1, "open", "still empty")))
        s.until(lambda: s.asked(key), steps=300)
        self.assertLessEqual(sum(self.agents(s, key)) + s.runs(key, "cause") + s.runs("investigate", "investigate"), 21)  # as many as in version 0.2.9

    def test_without_a_reason_no_review_follows(self):
        s, key = self.denies("not so", why="")
        self.assertEqual((s.done(key), self.agents(s, key)), (False, (3, 1)))

    def test_one_merge_files_five_faults_at_most_and_the_pull_request_names_the_others(self):
        s = self.scene()
        key = s.ticket()
        s.says(key, "review", 0, review(findings=[fault(f"old name number {n} is shown", "S3" if n > 37 else "S4", line=n * 100) for n in range(1, 41)]))
        s.until(lambda: s.done(key))
        self.assertEqual([one["title"] for one in self.filed(s)], [f"old name number {n} is shown" for n in (38, 39, 40, 1, 2)])
        for n in range(1, 41):
            self.assertIn(f"old name number {n} is shown", self.pull(s))
        self.assertEqual(self.pull(s).count("(now #"), 5)

    def files(self, s, title, severity, line, file="a.txt", **more):
        """How many issues become of this fault, which the review of a new change proves."""
        key, there = s.ticket(), len(self.filed(s))
        s.says(key, "review", 0, review(findings=[{**fault(title, severity, line, file), **more}]))
        s.until(lambda: s.done(key))
        return len(self.filed(s)) - there

    def test_a_fault_that_has_an_open_issue_gets_no_second_one_and_a_different_one_beside_it_does(self):
        s, before = self.scene(), {"already_there": True, "before": {"output": "nothing"}}
        self.assertEqual(self.files(s, "the word Total has a typo", "S3", 40), 1)
        kept = self.filed(s)[0]
        for title, severity, line, file, more in (("a typo is in the word Total", "S3", 44, "a.txt", 0), ("the word Total has a typo", "S4", 50, "a.txt", 0),
                                                  ("Notes of a person are deleted when two windows are open", "S1", 47, "a.txt", 1), ("the word Total has a typo", "S1", 40, "a.txt", 1),
                                                  ("the word Total has a typo", "S3", 80, "a.txt", 1), ("the word Total has a typo", "S3", 44, "b.txt", 1)):
            self.assertEqual(self.files(s, title, severity, line, file, **before), more, (title, severity, line, file))
        self.assertIn("Notes of a person are deleted when two windows are open", [one["title"] for one in self.filed(s)])
        for one in self.filed(s):
            one.update(state="CLOSED", reason="COMPLETED")  # they are repaired, so what is there now is a new one
        self.assertEqual(kept["title"], "the word Total has a typo")
        for _ in range(3):
            s.step()
        self.assertEqual(self.files(s, "the word Total has a typo", "S3", 41), 1)

    def test_the_faults_that_an_older_version_filed_are_known(self):
        for form, more in (("{name} {key}", 0), ("{name} {key} {pull} {line} {file}", 1)):  # the second one does not say what the fault is, so nobody can tell if it is the same
            with self.subTest(form):
                s = self.scene()
                self.assertEqual(self.files(s, "the word Total has a typo", "S3", 40), 1)
                path = settings.project() / "filed.json"
                box = json.loads(path.read_text())
                name, key, pull, line, file = box["faults"][0].split("\t")[0].split(" ", 4)
                path.write_text(json.dumps({**box, "faults": [form.format(name=name, key=key, pull=pull, line=line, file=file)]}))
                self.assertEqual(self.files(s, "the word Total has a typo", "S3", 44), more)

    def test_a_part_that_was_built_only_in_part_goes_back_to_a_writer(self):
        s = self.scene()
        key = s.ticket(write=["commit"] * 3)
        s.says(key, "write", 0, report(done="the CSV export, no time in this run"))
        s.says(key, "write", 1, report("Point 1: fixed, the export writes a file"))
        s.says(key, "review", 0, review((1, "open", "the file has no header row"), parts=KNOWN))
        s.says(key, "write", 2, report("Point 1: fixed, the header row is there"))
        s.says(key, "review", 1, review((1, "fixed", "all of it is there")))
        self.assertTrue(self.over(s, key), s.result(key))
        self.assertEqual((self.agents(s, key), s.said(key)), ((3, 2), []))
        self.assertIn("The last review left it open: the file has no header row", s.brief(key, n=2))

    def test_when_no_repair_is_left_the_question_about_a_part_says_what_the_review_saw(self):
        s = self.scene(fix_rounds=0)
        key = s.ticket(write=["commit"] * 3)
        s.says(key, "write", 0, report(done="the CSV export, no time in this run"))
        s.says(key, "write", 1, report("Point 1: fixed, the export writes a file"))
        s.says(key, "review", 0, review((1, "open", "the file has no header row"), parts=KNOWN))
        self.assertFalse(self.over(s, key))
        self.assertIn("Not built yet: the CSV export, no time in this run (the last review: the file has no header row).", s.said(key)[-1])

    def test_a_part_that_a_writer_cannot_build_is_the_owners_to_decide_at_once(self):
        s = self.scene()
        key = s.ticket(write=["commit", "none"])
        s.says(key, "review", 0, review(parts=[KNOWN[0], {"n": 2, "state": "missing", "what": "The export to the cloud"}]))
        s.says(key, "write", 1, report("Point 1: open, it needs a key that only the owner has"))
        self.assertFalse(self.over(s, key))
        self.assertEqual((self.agents(s, key), s.runs(key, "cause")), ((2, 1), 1))  # the review saw this same commit, and nobody can do more
        self.assertIn("Not built yet: The export to the cloud (under “Done when”), it needs a key that only the owner has.", s.said(key)[-1])

    def test_a_writer_who_is_sent_for_the_rest_and_cannot_build_it_sends_no_second_one(self):
        s = self.scene()
        key = s.ticket(write=["commit"] * 4)
        s.says(key, "write", 0, report(done="the CSV export"))
        for n in (1, 2, 3):
            s.says(key, "write", n, report("Point 1: open, it needs a key"))
            s.says(key, "review", n - 1, review((1, "open", "it is not there"), parts=KNOWN))
        self.assertFalse(self.over(s, key))
        s.press(key, "start")  # build the rest
        s.until(lambda: s.runs(key, "review") == 2 and s.asked(key))
        self.assertEqual(s.runs(key), 3)

    def test_a_question_about_a_yes_says_what_the_change_does_now(self):
        s = self.scene()
        key = s.ticket(write=["commit", "commit"])
        s.says(key, "review", 0, review(needs_yes=["It sends the address of a visitor to a weather service"]))
        self.assertFalse(self.over(s, key))
        s.hub.comment_as(int(key), "owner", "Send only the city.")
        s.says(key, "write", 1, report("Point 1: open, only the city goes out now"))
        s.says(key, "review", 1, review((1, "open", "it calls the service with the city only")))
        s.press(key, "start")
        s.until(lambda: s.runs(key, "review") == 2 and s.asked(key))
        said = "It sends the address of a visitor to a weather service (the last review: it calls the service with the city only)"
        self.assertIn(f"This needs your yes, because the issue did not ask for it: {said}.", s.said(key)[-1])
        self.assertIn("A `yes` is `not so` when the issue or a comment of the owner asks for it", s.brief(key, "review", n=1))
        s.press(key)
        s.until(lambda: s.done(key))
        self.assertIn(f"The owner said yes to this: {said}.", self.pull(s))

    def test_a_yes_goes_away_only_with_a_reason(self):
        s = self.scene()
        key = s.ticket(write=["commit", "commit"])
        s.says(key, "review", 0, review(findings=[fault()], needs_yes=["It sends the address to a new server"]))
        s.says(key, "write", 1, report("Point 1: fixed, the list shows", "Point 2: open, the owner has to agree"))
        s.says(key, "review", 1, review((1, "fixed", "it shows"), (2, "fixed", "")))
        self.assertFalse(self.over(s, key))
        self.assertIn("It sends the address to a new server (the last review: it called this `fixed` and gave no reason)", s.result(key))

    def test_what_is_not_built_is_heard_in_each_form_that_a_report_has(self):
        for form, writers in (("Not done:\nThe CSV export, it needs a library.\nNot checked: none", 2), ("### Not done\n\nThe CSV export, it needs a library.\n\n### Not checked\n\nnone", 2),
                              ("Not done:\n\n| Part | Why |\n|---|---|\n| The CSV export | needs a library |\n\nNot checked: none", 2),
                              ("Not done: None. The CSV export needs a library, so it is not built.\nNot checked: none", 2),
                              ("Not done: None — everything is built\nNot checked: `none`", 1)):
            with self.subTest(form):
                s = self.scene()
                s.commit_main(".pushboat/review.md", "Reviews: none\n")
                key = s.ticket(write=["commit", "commit"])
                s.says(key, "write", 0, f"Changed: the menu\nRan: npm test, passed\n{form}\n")
                self.assertTrue(self.over(s, key))
                self.assertEqual(s.runs(key), writers)
                if writers > 1:
                    self.assertRegex(s.brief(key, n=1), r"Point 1 \(part, by the writer\): The CSV export,? needs a library|Point 1 \(part, by the writer\): The CSV export, it needs a library")

    def test_a_line_of_what_is_left_that_begins_with_the_number_of_a_point_is_about_that_point(self):
        s = self.scene()
        key = s.ticket(write=["commit", "commit"])
        s.says(key, "write", 0, report(done="the CSV export"))
        s.says(key, "write", 1, report(done="Point 1, there is no library"))
        s.says(key, "review", 0, review((1, "open", "it is not there"), parts=KNOWN))
        self.assertFalse(self.over(s, key))
        self.assertEqual(s.result(key), "waits for approval to merge a part: Not built yet: the CSV export, there is no library (the last review: it is not there).")
        self.assertIn("The last writer says: open, there is no library", s.brief(key, "review"))

    def test_after_send_back_each_writer_does_only_what_the_owner_asked_for_until_they_say_yes(self):
        s = self.scene()
        key = s.ticket(write=["shared"] + ["commit"] * 3 + ["settle"])
        s.says(key, "review", 0, review(findings=[fault("the date is wrong", "S3", 90)], needs_yes=["It adds a script"]))
        s.until(lambda: s.asked(key))
        s.hub.comment_as(int(key), "owner", "Make the script optional, with a switch.")
        s.press(key, "start")
        s.says(key, "write", 1, report("Point 1: open, for the backlog", "Point 2: open, it is optional now", done="the switch, no time"))
        s.says(key, "write", 2, report("Point 1: open, for the backlog", "Point 2: open, x", "Point 3: fixed, the switch is there"))
        s.says(key, "review", 1, review((1, "open", "still 1970"), (2, "open", "it is optional"), (3, "fixed", "it is there"), findings=[fault("the page is blank")]))
        s.says(key, "write", 3, report("Point 1: open, for the backlog", "Point 2: open, x", "Point 4: fixed, it shows"))
        s.says(key, "review", 2, review((1, "open", "still 1970"), (2, "open", "it is optional"), (4, "fixed", "it shows")))
        s.until(lambda: s.runs(key, "review") == 3 and s.asked(key))
        for n, (part, repair) in enumerate(((False, False), (True, False), (False, True)), 1):
            given = s.brief(key, n=n)
            self.assertEqual((given.count("The owner read this change and sent it back."), "the small ones too" in given, "Change that and nothing else" in given), (1, False, False), n)
            self.assertEqual(("- each open point of the kind `part`: build it." in given, "- each open point that stops the merge: repair the fault" in given), (part, repair), n)
        s.commit_main("shared.txt", "meanwhile\n")
        s.press(key)
        s.until(lambda: s.done(key))
        self.assertIn("the small ones too", s.brief(key, n=4))
        self.assertNotIn("sent it back", s.brief(key, n=4))

    def test_nobody_is_told_to_run_a_file_that_was_too_long_to_keep(self):
        s = self.scene()
        key = s.ticket(write=["commit", "commit"], review=["longproof"])
        long = "python3 review-proof/long.py"
        s.says(key, "review", 0, review(findings=[fault("the date is wrong", "S3", 1, command=long), fault("it crashes", "S2", 200, command=f"{long} --all")]))
        s.says(key, "write", 1, report("Point 1: open, no time", "Point 2: fixed, I ran it"))
        s.says(key, "review", 1, review((1, "open", "1970"), (2, "fixed", "it runs")))
        s.until(lambda: s.done(key))
        filed, = self.filed(s)
        for given in (s.brief(key, n=1), s.brief(key, "review", n=1), filed["body"]):
            self.assertNotIn(f"$ {long}", given)
            self.assertIn(f"The review showed it with `{long}`. That needs review-proof/long.py, too long to be here. So show it in a way of your own.", given)
        self.assertNotIn("The command below", filed["body"])

    def test_a_reviewer_who_leaves_a_number_out_costs_no_second_review(self):
        s = self.scene()
        key = s.ticket(write=["commit unseen"])
        s.says(key, "review", 0, review())
        self.assertTrue(self.over(s, key))
        self.assertEqual(self.agents(s, key), (1, 1))
        self.assertIn("Not checked: the dark look.", self.pull(s))

    def test_a_serious_fault_is_not_settled_by_a_word_without_a_reason(self):
        s = self.scene()
        key = s.ticket(write=["commit"] * 3)
        s.says(key, "review", 0, review(findings=[fault()]))
        s.says(key, "review", 1, review((1, "fixed", "")))
        s.says(key, "review", 2, review((1, "fixed", "the list is there")))
        self.assertTrue(self.over(s, key))
        self.assertEqual(self.agents(s, key), (3, 3))

    def test_after_a_merge_by_hand_a_proven_fault_that_blocks_is_filed_whatever_the_writer_said(self):
        for word, severity, filed in (("not so, I think that it is right", "S1", 1), ("fixed, I hope", "S1", 1), ("not so, it is meant that way", "S3", 1), ("fixed, I ran it", "S3", 0)):
            with self.subTest(word):
                s = self.scene()
                key = s.ticket(write=["commit", "commit"], review=["pass", "hang"])
                s.says(key, "review", 0, review(findings=[fault("all of it is gone", severity), fault("the sound is off", "S2", 90)]))
                s.says(key, "write", 1, report(f"Point 1: {word}", "Point 2: fixed, I ran it"))
                s.until(lambda: s.runs(key, "review") == 2)
                s.hub.follow()
                number, pull = next(iter(s.hub.data.pulls.items()))
                s.world.owner.call("PUT", f"repos/larkspur/birdlist/pulls/{number}/merge", {"sha": pull["sha"], "merge_method": "merge"})
                s.until(lambda: s.done(key) and key not in s.world.runner.records, minutes=3)
                self.assertEqual([one["title"] for one in self.filed(s)].count("all of it is gone"), filed)

    def test_one_record_that_nobody_can_read_stops_no_other_issue(self):
        s = self.scene()
        key = s.ticket(write=["commit notdone", "commit notdone"])
        s.until(lambda: s.asked(key))
        path = settings.project() / "lanes.json"
        good = path.read_text()
        old = {"needs": [], "faults": [{"severity": "S3"}, None], "not_done": 5}
        for hurt in (lambda one: one["points"][0].pop("closed"), lambda one: one.update(points=None), lambda one: one["points"].insert(0, "x"), lambda one: one["points"][0].update(proof=None),
                     lambda one: one["points"][0].pop("n"), lambda one: one.update(notes=None, fixes="x", spans=None), lambda one: (one.pop("points"), one.update(old))):
            box = json.loads(good)
            hurt(box[key])
            s.world.runner.records.clear()
            path.write_text(json.dumps(box))
            s.boot()
            other = s.ticket()
            s.until(lambda: s.done(other), steps=20)
        self.assertIn("an open point could not be read: x", s.log())

    def test_a_fault_that_got_lost_from_the_list_does_not_merge(self):
        s = self.scene()
        key = s.ticket(write=["commit", "commit hang", "commit"], review=["block", "block", "pass"])
        s.until(lambda: s.runs(key) == 2)
        s.close_runs()
        path = settings.project() / "lanes.json"
        box = json.loads(path.read_text())
        box[key].update(phase="review", proc=None, points=[{"n": 1, "kind": "wrong"}])
        s.world.runner.records.clear()
        path.write_text(json.dumps(box))
        s.boot()
        s.until(lambda: s.done(key))
        self.assertGreater(s.runs(key, "review"), 1)

    def test_a_question_names_what_needs_a_yes_first_and_each_entry_in_short(self):
        s = self.scene(fix_rounds=0)
        key = s.ticket()
        long = "The export as a file that a table program can open, " + "with every column that the issue names and in that order, " * 9
        s.says(key, "review", 0, review(needs_yes=["It sends each address to a new server"], not_checked=[f"{n}. {long}" for n in range(5)],
                                        parts=[{"n": n, "state": "missing", "what": f"{n}. {long}"} for n in (1, 2)]))
        self.assertFalse(self.over(s, key))
        said = s.result(key).partition(": ")[2]
        self.assertTrue(said.startswith("This needs your yes, because the issue did not ask for it: It sends each address to a new server. Not built yet: 1. The export"), said)
        for what in ("2. The export", "Not checked: 0. The export"):
            self.assertIn(what, said)
        for name in ("missing", "unchecked"):
            self.assertLessEqual(max(map(len, s.world.units()[0].told[name])), 200)

    def test_the_reviewers_own_file_goes_with_a_small_fault_too(self):
        s = self.scene()
        key = s.ticket(write=["commit", "commit"], review=["proof"])
        small = [fault("the date is wrong", "S3", 1, command="python3 review-proof/date.py"), fault("the total is wrong", "S3", 200, command="python3 review-proof/total.py")]
        s.says(key, "review", 0, review(findings=small, parts=[{"n": 1, "state": "done"}, {"n": 2, "state": "missing", "what": "The sort order"}]))
        s.says(key, "write", 1, report("Point 1: open, no time", "Point 2: open, no time", "Point 3: fixed, it sorts"))
        s.says(key, "review", 1, review((1, "open", "1970"), (2, "open", "0"), (3, "fixed", "it sorts")))
        s.until(lambda: s.done(key))
        for given in (s.brief(key, n=1), s.brief(key, "review", n=1)):
            self.assertIn("$ python3 review-proof/date.py\nnothing\nThe reviewer's file review-proof/date.py:\nprint(1970)", given)
        self.assertEqual([("print(1970)" in one["body"], "print(0)" in one["body"]) for one in self.filed(s)], [(True, False), (False, True)])


if __name__ == "__main__":
    unittest.main()
