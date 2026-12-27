"""The rules of the list of open points, on the module alone."""
import json
import unittest

from pushboat import points

PROOF = {"severity": "S3", "file": "list.py", "line": 12, "command": "python3 t.py", "output": "nothing"}


class Points(unittest.TestCase):
    def setUp(self):
        self.all = []

    def add(self, kind="part", by="review", says="the sort order", **more):
        return points.add(self.all, kind, by, says, **more)

    def open(self, *kinds):
        return [one["n"] for one in points.still(self.all, *kinds)]

    def test_each_one_keeps_its_number_and_a_number_is_never_used_again(self):
        first, second = self.add(), self.add(says="the empty list")
        points.close(first, "fixed")
        self.assertEqual((first["n"], second["n"], self.add(says="one more")["n"], self.open()), (1, 2, 3, [2, 3]))

    def test_there_are_five_ways_to_settle_one_and_no_other(self):
        for way in points.WAYS:
            points.close(self.add(says=way), way)
        self.assertEqual((self.open(), len(points.WAYS)), ([], 5))
        with self.assertRaises(ValueError):
            points.close(self.add(), "forgotten")

    def test_the_same_words_again_add_nothing_while_it_is_open_or_when_the_owner_settled_it(self):
        for kind in ("part", "look", "yes"):
            with self.subTest(kind):
                self.all = []
                one = self.add(kind)
                self.assertIs(self.add(kind, says="The sort  order."), one)
                points.close(one, "owner")
                self.assertIs(self.add(kind, "writer"), one)
                self.assertEqual((len(self.all), one["closed"]), (1, "owner"))
                points.close(one, "fixed")
                self.assertEqual(self.add(kind)["n"], 2)  # it came back
        self.assertEqual(self.add("part")["n"], 3)  # and the same words of a different kind are a different thing

    def test_two_faults_with_the_same_words_in_two_places_are_two(self):
        self.add("wrong", says="the old name is shown", **PROOF)
        self.add("wrong", says="the old name is shown", **{**PROOF, "line": 40})
        self.assertEqual(self.open("wrong"), [1, 2])

    def test_a_small_fault_that_is_named_again_as_a_serious_one_stops_the_merge(self):
        self.add("wrong", says="the list is empty", before=True, **PROOF)
        self.assertEqual(points.blocking(self.all), [])
        again = self.add("wrong", says="the list is empty", blocks=True, **{**PROOF, "severity": "S1", "output": "all of it is gone"})
        self.assertEqual((points.blocking(self.all), again["n"], again["before"], again["proof"]["output"]), ([again], 1, False, "all of it is gone"))
        self.add("wrong", says="the list is empty", **PROOF)
        self.assertTrue(again["blocks"])  # only an answer for its number settles it

    def test_a_writers_word_settles_nothing_while_a_review_follows(self):
        self.add(), self.add(says="the empty list"), self.add(says="the dark look")
        points.words(self.all, {1: ("fixed", "ran the test"), 2: ("open", "no time"), 3: ("not so", "the issue says so")})
        self.assertEqual(([one["word"] for one in self.all], self.open()), (["fixed, ran the test", "open, no time", "not so, the issue says so"], [1, 2, 3]))
        self.assertEqual([one["n"] for one in points.unbuilt(self.all)], [2])
        points.words(self.all, {2: ("fixed", "")})
        self.assertEqual([one["word"] for one in self.all], ["", "fixed", ""])  # the word of the last writer, and of no one before

    def test_a_part_goes_back_to_a_writer_until_one_says_that_it_cannot_build_it(self):
        back = lambda: [one["n"] for one in points.back(self.all)]
        self.add(), self.add("look"), self.add("wrong", **PROOF), self.add("yes"), self.add("wrong", says="all of it is gone", blocks=True, **PROOF)
        points.left(self.all, "part", "the export")
        self.assertEqual(back(), [1, 5])
        points.words(self.all, {1: ("fixed", "ran it"), 6: ("fixed", "ran it")})
        points.answered(self.all, {1: ("open", "no header row"), 6: ("open", "")})
        self.assertEqual(back(), [1, 5, 6])
        points.words(self.all, {1: ("open", "it needs a key"), 6: ("fixed", "")})
        points.answered(self.all, {1: ("open", "it is not there"), 6: ("open", "")})
        self.assertEqual(back(), [5, 6])
        points.words(self.all, {})  # a writer that was sent for something else, and says nothing of it
        self.assertEqual((back(), self.all[0]["word"]), ([5, 6], "open, it needs a key"))

    def test_what_is_true_now_stands_behind_the_first_words(self):
        one = self.add("yes", says="It sends the address")
        self.assertEqual(points.now(one), "It sends the address")
        points.words(self.all, {1: ("not so, ", "")})
        points.answered(self.all, {1: ("open", "only the city goes out")})
        self.assertEqual(points.now(one), "It sends the address (the last review: only the city goes out)")
        points.words(self.all, {1: ("not so", "a comment asks for it")})
        points.answered(self.all, {1: ("open", "")})  # it did not say why, so what the one before saw stays
        self.assertEqual(points.now(one), "It sends the address (the last review: only the city goes out)")
        points.words(self.all, {1: ("not so", "a comment asks for it")})
        points.answered(self.all, {1: ("open", "no comment does")})
        self.assertEqual(points.now(one, 300), "It sends the address (the last review: no comment does. A writer had said: not so, a comment asks for it)")

    def test_a_part_that_is_not_built_says_why_its_last_writer_left_it(self):
        one = self.add(says="the export to the cloud")
        for word, says in (("open", "the export to the cloud"), ("fixed, I ran it", "the export to the cloud"), ("open, it needs a key", "the export to the cloud, it needs a key"),
                           ("open, the export to the cloud", "the export to the cloud")):
            one["word"] = word
            self.assertEqual(points.now(one), says)
        one.update(word="open, it needs a key", seen="it is not there")
        self.assertEqual(points.now(one), "the export to the cloud, it needs a key (the last review: it is not there)")
        self.assertEqual(points.now(self.add("yes", says="It sends the address") | {"word": "open, only the city goes out"}), "It sends the address")  # there the review counts

    def test_without_a_review_the_word_of_the_writer_counts(self):
        self.add(), self.add("look"), self.add("wrong", blocks=True, **PROOF), self.add(says="the empty list")
        points.failed(self.all, "the check failed", "x")
        points.words(self.all, {1: ("fixed", "ran the test"), 2: ("not so", "it has no screen"), 3: ("fixed", ""), 4: ("open", "no time"), 5: ("fixed", "")})
        points.believe(self.all)
        self.assertEqual([one["closed"] for one in self.all], ["fixed: ran the test", "not so: it has no screen", "fixed", "", ""])  # the check speaks for itself

    def test_a_review_settles_what_it_answers_for_and_nothing_else(self):
        self.add(), self.add("look"), self.add("yes"), self.add("wrong", blocks=True, **PROOF), self.add(says="one that it forgot")
        points.words(self.all, {n: ("fixed", "I ran it") for n in range(1, 6)})
        points.answered(self.all, {1: ("fixed", "I saw it"), 2: ("not so", "no screen changed"), 3: ("open", "it is there"), 4: ("open", "it still prints nothing")})
        self.assertEqual([one["closed"] for one in self.all], ["fixed: I saw it", "not so: no screen changed", "", "", ""])
        self.assertEqual([(one["word"], one["seen"]) for one in self.all[2:]], [("", "it is there"), ("", "it still prints nothing"), ("fixed, I ran it", "")])

    def test_the_check_has_one_fault_at_a_time_and_settles_it_itself(self):
        points.failed(self.all, "lint failed", "a.py:1")
        points.words(self.all, {1: ("fixed", "")})
        one = points.failed(self.all, "unit tests failed", "1 == 2")
        self.assertEqual((len(self.all), one["says"], one["proof"]["output"], one["word"], one["blocks"]), (1, "unit tests failed", "1 == 2", "", True))
        points.answered(self.all, {1: ("fixed", "")})
        self.assertEqual((self.open(), points.for_review(self.all), points.blocking(self.all)), ([1], [], []))
        self.add("look", "check", "GitHub skipped every check")
        points.passed(self.all, tested=False)
        self.assertEqual(self.open(), [2])  # nothing was tested, and that stays to be told
        points.passed(self.all, tested=True)
        self.assertEqual(self.open(), [])

    def test_a_yes_of_the_owner_covers_parts_and_wishes_and_nothing_else(self):
        self.add(), self.add("yes"), self.add("look"), self.add("wrong", **PROOF)
        points.agreed(self.all)
        self.assertEqual((self.open(), [one["n"] for one in points.settled(self.all, "part", "yes")]), ([3, 4], [1, 2]))

    def test_what_needs_a_yes_is_never_settled_by_a_writer(self):
        self.add("yes"), self.add("yes", says="It calls a server"), self.add("yes", says="It adds a package")
        points.words(self.all, {1: ("fixed", "I took it out"), 2: ("not so", "the issue implies it"), 3: ("open", "")})
        points.believe(self.all)
        points.believe(self.all, by_hand=True)
        self.assertEqual(self.open(), [1, 2, 3])
        points.answered(self.all, {1: ("fixed", "it is out"), 2: ("not so", "the issue asks for it under Goal"), 3: ("open", "")})
        self.assertEqual(self.open(), [3])

    def test_after_a_merge_by_hand_a_writer_is_believed_only_about_a_small_fault_that_is_repaired(self):
        for blocks, word, closed in ((True, "fixed", False), (True, "not so", False), (False, "fixed", True), (False, "not so", False), (False, "open", False)):
            with self.subTest(blocks=blocks, word=word):
                self.all = []
                self.add("wrong", blocks=blocks, **PROOF), self.add("part", says="the export")
                points.words(self.all, {1: (word, "I looked"), 2: ("fixed", "I ran it")})
                points.believe(self.all, by_hand=True)
                self.assertEqual(self.open(), [] if closed else [1])

    def test_what_a_writer_says_of_a_point_has_an_end(self):
        self.add()
        points.words(self.all, {1: ("open", "the test still prints " + "assert 1 == 2 " * 3000)})
        self.assertLessEqual(len(self.all[0]["word"]), 800)
        self.assertTrue(self.all[0]["word"].startswith("open, the test still prints assert") and self.all[0]["word"].endswith(("assert…", "1…", "==…", "2…")), self.all[0]["word"][-20:])

    def test_a_saved_list_is_read_whatever_is_in_it(self):
        self.add(), self.add("wrong", blocks=True, **{**PROOF, "files": [["review-proof/t.py", "assert load()"]]}), self.add("yes"), self.add("look")
        points.close(self.all[0], "owner")
        good = json.loads(json.dumps(self.all))
        self.assertEqual(points.sound(good), (self.all, []))
        for nothing in (None, "x", 5, {"1": good[0]}):
            self.assertEqual((points.sound(nothing)[0], len(points.sound(nothing)[1])), ([], 1), nothing)
        for name in ("n", "kind", "says"):
            for broken in ({k: v for k, v in good[1].items() if k != name}, {**good[1], name: None}, {**good[1], name: []}):
                found, lost = points.sound([good[0], broken, good[2]])
                self.assertEqual(([one["n"] for one in found], len(lost)), ([1, 3], 1), broken)
        for broken in ("x", None, 7, []):
            self.assertEqual(len(points.sound([broken, *good])[1]), 1, broken)
        found, lost = points.sound([{"n": 2, "kind": "wrong", "says": "the list is empty", "proof": {"file": "a.txt", "files": [None, ["x"], ["t.py", "x"]]}, "closed": "lost"},
                                    {"n": 2, "kind": "part", "says": "the export"}, {"n": 6, "kind": "look", "says": "the dark"}])
        self.assertEqual(([one["n"] for one in found], lost, [one["closed"] for one in found]), ([2, 7, 6], [], ["", "", ""]))
        self.assertEqual((found[0]["proof"]["line"], found[0]["proof"]["command"], found[0]["proof"]["files"], found[0]["blocks"], found[0]["by"]), (0, "", [["t.py", "x"]], False, "review"))
        self.assertEqual(points.add(found, "part", "writer", "one more")["n"], 8)  # and never a number that is there already

    def test_a_small_fault_from_before_the_change_is_no_work_for_its_writer(self):
        self.add("wrong", says="old", before=True, **PROOF), self.add("wrong", says="old and serious", before=True, blocks=True, **PROOF), self.add("wrong", says="new", **PROOF)
        self.assertEqual([one["n"] for one in points.for_writer(self.all)], [2, 3])
        self.assertEqual([one["n"] for one in points.for_review(self.all)], [1, 2, 3])

    def test_what_an_agent_says_is_never_cut_in_the_middle_of_a_word(self):
        self.assertEqual(points.plain("one two three", 9), "one two…")
        self.assertEqual(points.plain(" It adds\n  a script. "), "It adds a script")
        self.assertEqual(len(self.add(says="word " * 400)["says"]), 800)

    def test_the_notes_of_an_older_version_become_points(self):
        fault = {"title": "the list is empty", **PROOF, "before": True}
        found = points.of_old({"not_done": ["the export", "the docs"], "let_go": ["the docs"], "not_checked": ["the dark look"], "needs": ["It adds a script"], "faults": [fault],
                               "noted": ["the list is empty", "GitHub skipped every check"], "blocked_for": "S1: data is lost"}, ("GitHub skipped every check",))
        self.assertEqual([(one["kind"], one["by"], one["says"], one["blocks"], one["closed"]) for one in found], [
            ("part", "writer", "the docs", False, "owner"), ("part", "writer", "the export", False, ""), ("look", "writer", "the dark look", False, ""),
            ("look", "check", "GitHub skipped every check", False, ""), ("yes", "review", "It adds a script", False, ""),
            ("wrong", "review", "the last review blocked the change", True, ""), ("wrong", "review", "the list is empty", False, "")])
        self.assertEqual((found[5]["proof"]["output"], found[6]["proof"], found[6]["before"]), ("S1: data is lost", PROOF, True))
        self.assertEqual(points.of_old({}), [])
        odd = points.of_old({"not_done": 5, "let_go": None, "needs": [None, "It adds a script"], "faults": [None, "x", {"severity": "S3", "file": "a.txt"}]})
        self.assertEqual([(one["kind"], one["says"]) for one in odd], [("yes", "It adds a script"), ("wrong", "a fault without a title")])
        given = points.of_old({"needs": ["It adds a script"], "merge_ok": "abc", "reviewed": "abc"})  # and not merged yet
        self.assertEqual([one["closed"] for one in given], ["owner"])


if __name__ == "__main__":
    unittest.main()
