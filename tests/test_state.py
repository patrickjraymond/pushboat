"""What the page is given, read from the made-up project's six situations."""
import tempfile
import unittest
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

from pushboat import usage
from pushboat.fakes import birdlist, situations
from pushboat.page.state import free_lanes, in_plain_words, past, rules_of, state
from pushboat.settings import Rules
from pushboat.shapes import Answer, Proof


def pressed(key, word):
    return Answer(key, word, at=birdlist.NOW, due=birdlist.NOW + timedelta(seconds=20))


MAC = ("at", "cpu_lanes", "cpu_checks", "cpu_other", "mem_lanes", "mem_checks", "mem_other", "heat", "who")


def busy(real, rows):
    """The history, with these rows as what this Mac measured lately."""
    return lambda text, *more: [dict(zip(MAC, r)) for r in rows] if "FROM mac WHERE at >= ?" in text else real(text, *more)


class Situation(unittest.TestCase):
    NAME = "Questions waiting"

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.view = situations.build(cls.NAME, folder.name)
        cls.addClassCleanup(cls.view.history.db.close)
        cls.state = state(cls.view)

    def after(self, **changes):
        return state(replace(self.view, **changes))

    def card(self, found, key):
        return next(c for c in found["questions"] if c["key"] == key)

    def in_lanes(self):
        return {k: v for k, v in self.view.live.items() if v.holds}

    def says(self, key, proof):
        """What the belt found about this issue at its last look."""
        kept = self.view.belt.state["units"][key]
        self.addCleanup(kept.update, proof=kept["proof"])
        kept["proof"] = proof


class QuestionsWaiting(Situation):
    def test_the_open_list_has_what_nobody_marked_ready_and_says_what_stops_one(self):
        listed = {t["key"]: t for t in self.state["open"]}
        taken = {u.key for u in self.view.units}
        self.assertTrue(listed)
        self.assertFalse(taken & set(listed))
        one = next(t for t in self.view.tickets if t.key in listed)
        found = self.after(tickets=[replace(one, body="")])["open"]
        self.assertEqual([(t["title"], t["stop"]) for t in found], [(one.title, "Has no goal line, so nobody could tell when it is done")])

    def test_what_was_just_started_is_in_line_at_once_and_can_be_undone_for_twenty_seconds(self):
        key = self.state["open"][0]["key"]
        begun = {"keys": [key], "at": self.view.now - 5}
        found = self.after(answers=[pressed(key, "ready")], begun=begun)
        self.assertIn(key, [k for k, _ in found["queue"]["ready"]])
        self.assertNotIn(key, [t["key"] for t in found["open"]])
        card = found["questions"][0]
        self.assertEqual(("You started 1 issue.", [{"take": [key]}]), (card["head"], [b["do"] for b in card["buttons"]]))
        late = self.after(answers=[pressed(key, "ready")], begun={**begun, "at": self.view.now - 21})
        self.assertNotIn("begun", [c["id"] for c in late["questions"]])

    def test_taking_back_shows_at_once(self):
        found = self.after(answers=[pressed("936", "take")])
        self.assertNotIn("936", [k for name in ("ready", "waiting", "parked") for k, _ in found["queue"][name]])

    def test_one_more_lane_is_suggested_only_when_it_fits_and_issues_wait(self):
        rows = [(int(self.view.now) - 300 * n, 20.0, 4.0, 6.0, 5.0, 1.0, 8.0, 1, "{}") for n in range(1, 5)]
        view = replace(self.view, enough={"lanes": 8, "checks": 4}, mac={**self.view.mac, "pressure": "fine"},
                       live={k: replace(v, start=self.view.now - 3000) for k, v in self.view.live.items()})
        lanes = len(self.in_lanes())

        def heads(**changes):
            now = replace(view, settings=replace(view.settings, lanes=lanes), **changes)
            return [c["head"] for c in state(now)["questions"] if c["id"] == "faster"]
        with mock.patch.object(view.history, "all", side_effect=busy(view.history.all, rows)):
            self.assertEqual(heads(), [f"This Mac has room for {lanes + 1} lanes."])
            self.assertEqual(heads(enough={"lanes": lanes, "checks": 2}), [])
            self.assertEqual(heads(mac={**view.mac, "pressure": "high"}), [])
            self.assertEqual(heads(live={k: replace(v, start=view.now - 60) for k, v in view.live.items()}), [])
            self.assertEqual(heads(units=[u for u in view.units if u.running]), [])
        full = [(at, 60.0, 10.0, 20.0, *rest) for at, _, _, _, *rest in rows]
        with mock.patch.object(view.history, "all", side_effect=busy(view.history.all, full)):
            self.assertEqual(heads(), [])

    def test_lanes_that_run_are_counted_as_they_are_also_after_the_owner_chose_fewer(self):
        found = self.after(settings=replace(self.view.settings, lanes=len(self.in_lanes()) - 1))
        self.assertEqual((found["running"], found["merging"]), (len(self.in_lanes()), 2))

    def test_a_change_that_holds_no_lane_is_no_running_lane_and_its_sentence_names_none(self):
        live, mine = self.in_lanes(), self.view.settings
        n, (first, second) = len(live), list(live)[:2]
        away = {**live, first: replace(live[first], lane=0, merging=True, holds=False), second: replace(live[second], lane=0, merging=True, holds=False)}
        self.says(first, Proof("test", "Being tested on GitHub"))
        self.says(second, Proof("other", "In the merge line, 2 are before it"))
        found = self.after(live=away, settings=replace(mine, lanes=n))
        self.assertEqual((found["running"], found["merging"]), (n - 2, 2))
        self.assertRegex(found["tickets"][first]["state"], r"^Being tested on GitHub, \d+ min so far$")
        self.assertRegex(found["tickets"][second]["state"], r"^In the merge line, 2 are before it\. \d+ min so far$")
        for says, words in (("GitHub has started no test yet", r"^GitHub has started no test yet, \d+ min so far$"), ("GitHub waits for “codecov/patch”", r"^GitHub waits for “codecov/patch”, \d+ min so far$"),
                            ("Its last step failed, and is tried again", r"^Its last step failed, and is tried again\. \d+ min so far$")):
            self.says(first, Proof("hold", says))
            self.assertRegex(self.after(live=away, settings=replace(mine, lanes=n))["tickets"][first]["state"], words)
        only = self.after(live={k: away[k] for k in (first, second)}, settings=replace(mine, lanes=n))
        self.assertEqual((only["running"], only["headline"]["lead"]), (0, "2 changes are on the way to merge."))
        waits = {**live, first: replace(live[first], lane=0, holds=False)}
        found = self.after(live=waits, settings=replace(mine, lanes=n - 1))
        self.assertEqual((found["running"], found["merging"]), (n - 1, 0))  # never more lanes than there are

    def test_the_headline_counts_the_tickets_that_need_an_answer_and_not_the_mac(self):
        self.assertEqual("needs", self.state["headline"]["case"])
        self.assertEqual("3 questions for you.", self.state["headline"]["rest"])
        self.assertEqual(["926", "927", "917", ""], [c["key"] for c in self.state["questions"]])
        self.assertEqual("Memory is nearly full, so checks are slower.", self.state["questions"][3]["head"])

    def test_a_question_carries_its_buttons_and_what_each_sends_back(self):
        card = self.card(self.state, "926")
        self.assertEqual("Merge “Import past sightings from a file”?", card["head"])
        self.assertEqual([("Merge", {"answer": "pick", "key": "926"}, True), ("Send back", {"answer": "start", "key": "926"}, False),
                          ("Hold", {"answer": "park", "key": "926"}, False)],
                         [(b["t"], b["do"], b["main"]) for b in card["buttons"]])
        self.assertEqual("Waiting for you to merge it", self.state["tickets"]["926"]["state"])

    def test_an_answer_that_is_not_due_yet_shows_as_done_and_can_be_undone(self):
        found = self.after(answers=[pressed("926", "pick")])
        card = self.card(found, "926")
        self.assertEqual(("Merged", {"undo": "926"}), (card["said"], card["undo"]))
        self.assertEqual("2 questions for you.", found["headline"]["rest"])
        self.assertEqual([{"undo": "926"}], [a["do"] for a in found["tickets"]["926"]["acts"]])

    def test_parking_shows_at_once_at_the_top_of_what_is_parked(self):
        found = self.after(answers=[pressed("936", "park")])
        self.assertEqual(["936", "Parked by you just now"], found["queue"]["parked"][0])
        self.assertNotIn("936", [key for key, _ in found["queue"]["ready"]])
        self.assertEqual("Undo", found["tickets"]["936"]["acts"][0]["t"])

    def test_stops_with_one_cause_are_one_card_that_names_every_ticket(self):
        belt = self.view.belt
        before = {k: dict(belt.state["units"][k]) for k in ("926", "927", "917")}
        self.addCleanup(belt.state["units"].update, before)
        ask = {**before["926"]["ask"], "kind": "stuck", "group": "refused: no disk"}
        for key in before:
            belt.state["units"][key] = {**before[key], "ask": ask}
        cards = [c for c in state(self.view)["questions"] if c["key"]]
        self.assertEqual(1, len(cards))
        self.assertIn("#926, #927 and #917", cards[0]["text"])

    def test_lanes_queue_and_releases(self):
        self.assertEqual((5, 6, 2), (self.state["running"], self.state["limit"], self.state["checks"]))
        self.assertEqual(["935", "936", "938", "940"], [key for key, _ in self.state["queue"]["ready"]])
        self.assertEqual(["937", "Waits for #935 to merge"], self.state["queue"]["waiting"][0])
        self.assertEqual(["896", "806", "797"], [key for key, _ in self.state["queue"]["parked"]])
        cells = {r["name"]: dict(r["cells"]) for r in self.state["releases"]}
        self.assertEqual(("q", "q", "s", "w", "o"), tuple(cells["Version 1.4"][k] for k in ("926", "917", "896", "930", "935")))
        self.assertEqual({"m"}, set(cells["Version 1.3.2"].values()))

    def test_the_part_that_is_not_built_is_named_in_the_question_and_its_details(self):
        card = self.card(self.state, "927")
        self.assertIn("one part is not built: The number on each group of pins. Build the rest", card["text"])
        self.assertEqual((["Build the rest", "Merge as it is", "Hold"], ["Not built"]), ([b["t"] for b in card["buttons"]], [head for head, _ in card["details"]]))

    def test_the_tests_of_the_day_never_share_a_place_and_no_change_is_tested_with_itself(self):
        day = birdlist.day()
        for spans in day["chk"]:
            spans = sorted(spans, key=lambda g: g["a"])
            self.assertFalse([1 for one, after in zip(spans, spans[1:]) if one["b"] > after["a"]])
        together = [(job["id"], g["with"]) for job in day["jobs"] for g in job["path"] if g.get("with")]
        self.assertTrue(together)
        self.assertFalse([key for key, others in together if key in others or len(others) >= birdlist.GROUP])

    def test_every_ticket_the_page_mentions_is_there(self):
        found = self.state
        mentioned = {c["key"] for c in found["questions"] if c["key"]} | {e[1] for e in found["events"]}
        mentioned |= {row[0] for rows in found["queue"].values() for row in rows} | {key for _, key in found["soon"]}
        mentioned |= {key for release in found["releases"] for key, _ in release["cells"]}
        self.assertEqual(set(), mentioned - set(found["tickets"]))

    def test_a_ticket_in_a_lane_says_where_it_is_and_one_merged_says_when(self):
        live = self.state["tickets"]["933"]
        self.assertRegex(live["state"], r"^Being written in lane \d, \d+ min so far$")
        self.assertIsNone(live["end"])
        self.assertIsNone(live["path"][-1]["b"])
        self.assertEqual(["Stop it"], [a["t"] for a in live["acts"]])
        self.assertRegex(self.state["tickets"]["925"]["state"], r"^Merged at \d+:\d\d PM, \d+ min after it started$")
        self.assertRegex(self.state["tickets"]["929"]["state"], r"^Being tested with #928, then merged\. \d+ min so far$")
        self.assertEqual("Merged Dec 17", self.state["tickets"]["752"]["state"])

    def test_what_happened_is_newest_first(self):
        times = [at for at, _, _ in self.state["events"]]
        self.assertEqual(sorted(times, reverse=True), times)
        said = {(key, words) for _, key, words in self.state["events"]}
        self.assertIn(("926", "passed its review and waits for you"), said)
        self.assertIn(("917", "reached the 90-minute limit"), said)

    def test_the_bell_counts_the_merges_since_its_list_was_opened_whatever_the_page_shows(self):
        rows, now = self.view.history.all("SELECT end FROM tickets WHERE result = 'merged' ORDER BY end DESC"), self.view.now

        def new(seen, cleared=0):
            return self.after(settings=self.view.settings.change(merged_seen=float(seen), merged_cleared=float(cleared)))["merged"]
        self.assertEqual(new(now), {"seen": now, "cleared": 0, "new": 0})
        self.assertEqual(new(0, rows[1]["end"])["new"], 1)
        self.assertEqual(new(rows[2]["end"])["new"], 2)
        month = sum(r["end"] > now - 30 * 86400 for r in rows)
        self.assertGreater(month, sum(r["end"] > now - 86400 for r in rows))
        self.assertEqual(new(0)["new"], month)

    def test_the_backlog_counts_every_open_ticket_once(self):
        self.assertEqual(70, sum(sum(area["n"]) for area in self.state["backlog"]))
        self.assertEqual([["Urgent", "951"], ["Urgent", "948"], ["High", "946"], ["High", "944"], ["High", "943"]],
                         self.state["soon"])

    def test_history_counts_each_day_and_lists_the_newest_first(self):
        week = past(self.view, 7)
        self.assertEqual(7, len(week["days"]))
        self.assertEqual(114, week["days"][0]["merged"])
        ends = [t["end"] for t in week["tickets"]]
        self.assertEqual(500, len(ends))
        self.assertEqual(sorted(ends, reverse=True), ends)

    def test_usage_has_the_five_hour_limit_and_the_five_biggest_chats(self):
        found = usage.usage(self.view.history, self.view.settings, self.view.now, 12)
        self.assertEqual([("5-hour limit", 43)], [(x["name"], x["used"]) for x in found["limits"]])
        self.assertEqual("Plan version 1.5", found["chats"][0]["title"])
        self.assertAlmostEqual(found["total"], sum(sum(row[1:4]) for row in self.state["tokens"][-144:]), delta=6e6)
        self.assertAlmostEqual(found["others"], sum(row[4] for row in self.state["tokens"][-144:]), delta=1e6)


class PlainWords(unittest.TestCase):
    """The card says in Pushboat's own few words what is missing. What an agent wrote is behind a press, word for word."""
    TOLD = {"reason": "It changes project.yml, which always asks first.",
            "missing": ["a level meter while listening. The folder holding the work was deleted before I could commit it.",
                        "Add to the list: the inbox (`Inbox.swift`), and the app adding its words"],
            "needs": ["It sends the list to a server, in Words.swift"], "unasked": ["It adds a Done button, in Words.swift"], "noted": ["A new test always fails"], "unchecked": []}

    def asked(self, kind, **told):
        with tempfile.TemporaryDirectory() as folder:
            view = situations.build("Questions waiting", folder)
            next(u for u in view.units if u.key == "926").told = {**self.TOLD, **told} if told is not None else {}
            found = in_plain_words(view, {"kind": kind, "body": "as it was"}, "926")
            view.history.db.close()
            return found

    def test_a_missing_part_is_named_and_each_answer_says_what_it_does(self):
        text, details = self.asked("part")
        self.assertEqual(text, "#926 passed its check and review, but two parts are not built: a level meter while listening and Add to the list. Build the rest "
                               "lets an agent go on in the same change. Merge as it is closes the issue without them. It also does 1 thing that needs your yes, because the issue did not ask for it.")
        self.assertEqual([head for head, _ in details], ["Not built", "This needs your yes", "The issue did not ask for this", "The review also noted"])
        self.assertIn("The folder holding the work was deleted", details[0][1][0])
        self.assertIn("one part is not built: a. Build the rest lets an agent go on in the same change. Merge as it is closes the issue without it.",
                      self.asked("part", missing=["a"], needs=[])[0])
        self.assertIn("are not built: a, b, c and 2 more.", self.asked("part", missing=list("abcde"))[0])
        self.assertIn("one part is not built: the CSV export, it needs a key. Build the rest",
                      self.asked("part", missing=["the CSV export, it needs a key (the last review: the file (list.csv) is empty (no rows) and the date is wrong)"])[0])

    def test_a_merge_gives_its_reason_and_another_question_stays_as_it_is(self):
        self.assertEqual(self.asked("merge", missing=[], needs=[])[0], "#926 passed its check and review. It changes project.yml, which always asks first. "
                         "To have something changed, write it in a comment on the issue and press Send back.")
        self.assertEqual(self.asked("choice"), ("as it was", []))
        self.assertEqual(self.asked("merge", reason=None)[0],  # asked by a version before 0.2.6, which kept no reason
                         "as it was To have something changed, write it in a comment on the issue and press Send back.")


class FreeLanes(unittest.TestCase):
    def said(self, waiting, live=(), cards=(), lanes=4, ready=(), **more):
        view = SimpleNamespace(settings=SimpleNamespace(lanes=lanes, started=True), paused=False, hold=None, live=dict.fromkeys(live), tickets=[1] * 9, units=[1] * 5)
        view.__dict__.update(more)
        waiting = [(SimpleNamespace(key=k, ticket=SimpleNamespace(blockers=on)), "") for k, on in waiting.items()]
        found = free_lanes(view, len(live), list(ready), waiting, [{"key": k, "said": "", "id": f"{kind}-{k}"} for kind, k in cards])
        return found and found["text"]

    def test_it_says_what_would_fill_them(self):
        chain = {"3": ("1",), "4": ("1", "2"), "5": ("4",), "6": ("9",)}
        self.assertEqual(self.said(chain, live=["9"], cards=[("part", "1"), ("merge", "2")]), "3 lanes are free. Answer 2 questions, and 2 issues can start.")
        self.assertEqual(self.said(chain, live=["9", "1", "2"]), "1 lane is free. 3 issues wait for #1, #2 and #9.")
        self.assertEqual(self.said({}, live=["9"]), "3 lanes are free. No issue is ready to start.")

    def test_it_is_silent_when_nothing_is_free_or_work_comes_by_itself(self):
        self.assertEqual([self.said({}, live=["1"], lanes=1), self.said({}, ready=["1"]), self.said({}, paused=True), self.said({}, hold={"kind": "limit"})], [None] * 4)


class TheMemory(unittest.TestCase):
    def test_fewer_lanes_are_proposed_only_when_that_would_help(self):
        with tempfile.TemporaryDirectory() as folder:
            view = situations.build("Questions waiting", folder)
            asks = lambda: any(q["id"] == "memory" for q in state(view)["questions"])
            self.assertTrue(asks())
            mac, live = view.mac, view.live
            view.mac = {**mac, "now": [*mac["now"][:4], 0.9, *mac["now"][5:]]}  # something else fills it
            self.assertFalse(asks())
            view.mac, view.live = mac, dict(list(live.items())[:2])  # no more run than it would propose
            self.assertFalse(asks())
            view.history.db.close()


class TheRules(unittest.TestCase):
    def test_what_asks_before_a_merge_is_what_the_setting_does(self):
        asks = lambda merge, **more: next(r["text"] for r in rules_of(Rules(own=("plans/**",), **more), merge) if r["file"].endswith("protected.txt"))
        for merge in ("ask", "protected"):
            self.assertIn("anything that holds secrets. Also plans/**.", asks(merge))
        self.assertIn("lists of packages, saved data and files that hold secrets do not ask. Also plans/**.", asks("auto"))
        self.assertIn("these rules, build scripts, signing", asks("auto"))
        listed = asks("protected", owned=(("Info.plist", True),))
        self.assertIn("these rules, signing", listed)
        self.assertIn("CODEOWNERS. A build script that is not in it does not ask.", listed)


class TheOtherSituations(unittest.TestCase):
    def found(self, name):
        with tempfile.TemporaryDirectory() as folder:
            view = situations.build(name, folder)
            found = state(view)
            view.history.db.close()
            return found

    def top(self, found):
        return f"{found['headline']['lead']} {found['headline']['rest']}", found["questions"][-1]["head"]

    def test_all_running(self):
        running = self.found("All running")
        self.assertEqual(("6 lanes running.", "Nothing needs you."), (running["headline"]["lead"], running["headline"]["rest"]))
        self.assertEqual([], running["questions"])

    def test_nothing_can_start_says_why(self):
        found = self.found("Nothing can start")
        self.assertEqual(("2 lanes running. 4 lanes are free and nothing can start.",
                          "Waiting issues need something first."), self.top(found))
        self.assertEqual("One has no goal line and one was marked ready by someone without write access.",
                         found["questions"][-1]["text"])  # the two behind the running lanes go on by themselves

    def test_a_free_lane_is_no_trouble_when_the_rest_goes_on_after_what_is_in_work(self):
        with tempfile.TemporaryDirectory() as folder:
            view = situations.build("Nothing can start", folder)
            view.units = [u for u in view.units if not u.unfit or u.running]
            found = state(view)
            view.history.db.close()
        self.assertEqual(("2 lanes running. Nothing needs you.", 2, []),
                         (f"{found['headline']['lead']} {found['headline']['rest']}", len(found["queue"]["waiting"]), found["questions"]))

    def test_the_limit_holds_every_lane_until_it_resets(self):
        found = self.found("Claude limit reached")
        self.assertEqual(("5 lanes holding. Claude’s 5-hour limit is reached.", "Work carries on by itself at 5:10 PM."),
                         self.top(found))
        self.assertEqual("Holding in lane 1, 29 min so far", found["tickets"]["932"]["state"])

    def test_an_outage_says_how_long(self):
        found = self.found("GitHub offline")
        self.assertEqual("No answer for 12 minutes. It is asked again every 2 minutes.", found["questions"][-1]["text"])
        self.assertEqual("offline", found["hold"]["kind"])

    def test_nothing_to_do(self):
        found = self.found("Nothing to do")
        self.assertEqual(("Nothing to do. All 6 lanes are free.", "Mark an issue ready and it starts here."), self.top(found))
        self.assertEqual("70 issues are in the backlog.", found["questions"][-1]["text"])


if __name__ == "__main__":
    unittest.main()
