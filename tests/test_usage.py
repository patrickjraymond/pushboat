import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from pushboat import profile
from pushboat.history import History
from pushboat.logs import add_run_tokens
from pushboat.settings import Settings
from pushboat.shapes import SOURCES, Tokens
from pushboat.usage import fresh_starts, shares, usage

NOW = 1_800_000_000
HOUR = 3600
FIELDS = {"hours", "total", "others", "limits", "bins", "models", "tries", "long", "chats", "chatTokens", "chatNote", "big", "sizes",
          "reread", "grow"}


def made_up():
    history = History(":memory:")
    runs = [("r1", "7", "writer", "claude-sonnet-9", "first", 40_000), ("r2", "7", "reviewer", "claude-opus-9", "first", 70_000),
            ("r3", "7", "writer", "claude-sonnet-9", "again", 150_000), ("r4", "8", "writer", "claude-opus-9", "first", 60_000)]
    for i, (key, ticket, role, model, attempt, peak) in enumerate(runs):
        sources = {"start": 100_000, "files": 500_000, "commands": 400_000}
        tokens = Tokens(20_000, 1_000_000, 10_000, peak, 11, {model: [20_000, 1_000_000, 10_000]}, sources)
        if key == "r1":
            tokens.by_model["claude-haiku-9"] = [1000, 0, 100]
        end = NOW - HOUR + i * 60
        history.put("runs", (key, ticket, role, "claude", model, end - 600, end, tokens.fresh, tokens.reread, tokens.written,
                             peak, tokens.steps, attempt, "", json.dumps(sources)))
        add_run_tokens(history, end, "r" if role == "reviewer" else "w", tokens)
    history.put("tickets", ("a", "7", "Count the herons", "", 1, NOW - 2 * HOUR, NOW - HOUR + 300, "merged", "", 1, 50, 3, 0),
                ("b", "8", "Draw a map", "", 2, NOW - 2 * HOUR, NOW - HOUR + 300, "stopped", "died", 0, 0, 4, 0))
    sizes = [60, 150, 260, 300, 90, 120]
    history.put("chats", ("c1", "Plan the pond", NOW - 2 * HOUR, NOW - 60, 100_000, 2_000_000, 50_000, 300_000,
                          json.dumps({"claude-opus-9": [100_000, 2_000_000, 50_000]}), "{}", json.dumps(sizes), "[4]"))
    history.put("slots", ("c1", (NOW - 600) // 300 * 300, 100_000, 2_000_000, 50_000))
    history.add_tokens(NOW - 600, "c", "claude-opus-9", "", 100_000, 0, 50_000)
    history.add_tokens(NOW - 600, "c", "claude-opus-9", "start", 0, 1_500_000, 0)
    history.add_tokens(NOW - 600, "c", "claude-opus-9", "wrote", 0, 500_000, 0)
    history.put("limits", (NOW - HOUR, "session", 20, NOW + HOUR), (NOW - 60, "session", 43, NOW + HOUR),
                (NOW - 60, "weekly", 100, NOW + 50 * HOUR))
    return history


class TheUsageView(unittest.TestCase):
    def setUp(self):
        self.history = made_up()
        self.addCleanup(self.history.db.close)

    def ask(self, hours, **settings):
        return usage(self.history, Settings(**settings), NOW, hours)

    def test_every_range_fills_every_field(self):
        for hours, count in ((3, 12), (6, 12), (12, 12), (24, 12), (168, 7), (720, 30)):
            with self.subTest(hours=hours):
                found = self.ask(hours)
                self.assertEqual(set(found), FIELDS)
                self.assertEqual(len(found["bins"]), count)
                self.assertEqual(sum(sum(b["job"]) for b in found["bins"]), found["total"])
                self.assertEqual(sum(sum(b["kind"]) for b in found["bins"]), found["total"])
                self.assertEqual(sum(m["tokens"] for m in found["models"]), found["total"])
                self.assertEqual((len(found["tries"]), len(found["long"]), len(found["sizes"])), (3, 3, 4))
                self.assertEqual(len(found["reread"]["sources"]), len(SOURCES))
                for who in ("chats", "lanes"):
                    self.assertEqual(sum(s[who] for s in found["reread"]["sources"]), 100)
                json.dumps(found)

    def test_other_chats_are_one_number_beside_the_projects_own(self):
        before = self.ask(12)
        self.history.add_tokens(NOW - 600, "x", "", "", 1_000_000, 2_000_000, 500_000)
        self.history.add_tokens(NOW - 13 * HOUR, "x", "", "", 9_000_000, 0, 0)
        self.assertEqual(self.ask(12), {**before, "others": 3_500_000})
        self.assertEqual(before["others"], 0)

    def test_runs_are_grouped_by_try_and_by_length(self):
        found = self.ask(12)
        self.assertEqual([t["runs"] for t in found["tries"]], [1, 1, 1])
        self.assertEqual([g["runs"] for g in found["long"]], [1, 2, 1])
        self.assertEqual(found["long"][0]["typical"], 10)
        jobs = {(m["model"], m["job"]) for m in found["models"]}
        self.assertIn(("Haiku", "searches for writers"), jobs)
        self.assertIn(("Sonnet", "fixes"), jobs)

    def test_tickets_show_how_far_over_typical_and_how_big(self):
        found = self.ask(12)
        self.assertEqual([b["key"] for b in found["big"]], ["7", "8"])
        self.assertEqual(found["big"][0]["times"], 1.5)
        self.assertEqual([s["merged"] for s in found["sizes"]], [0, 1, 0, 0])

    def test_a_chat_shows_what_a_fresh_start_would_have_saved(self):
        found = self.ask(12)
        self.assertEqual(found["chats"][0], {"id": "c1", "title": "Plan the pond", "tokens": 2_150_000, "peak": 300_000,
                                             "resets": 1, "reread": 93, "all": 2_150_000})
        self.assertEqual(found["grow"]["c1"]["starts"], 1)
        self.assertEqual(found["grow"]["c1"]["saved"], 420_000)

    def test_a_chat_that_is_only_partly_the_projects_saves_no_more_than_that_part(self):
        self.history.db.execute("UPDATE chats SET fresh = 1000, reread = 98000, written = 1000")
        found = self.ask(12)
        self.assertEqual((found["grow"]["c1"]["saved"], found["grow"]["c1"]["cut"]), (42_857, 43))  # 43% of the 100,000 that it used here

    def test_a_fresh_start_is_counted_from_the_sizes(self):
        self.assertEqual(fresh_starts([60, 150, 190]), (0, 0))
        self.assertEqual(fresh_starts([60, 250, 270]), (360, 1))  # 250 drops to 70, so 180 is saved twice

    def test_tips_are_the_biggest_three_from_three_percent_up(self):
        tips = self.ask(12)["reread"]["tips"]
        self.assertEqual(len(tips), 3)
        self.assertEqual([t["share"] for t in tips], sorted((t["share"] for t in tips), reverse=True))
        self.assertTrue(all(t["share"] >= 3 for t in tips))
        self.assertEqual({t["link"] for t in tips if t["head"].startswith("Have the check")} - {"rules"}, set())

    def test_the_question_holds_counts_and_no_titles(self):
        lines = "\n".join(self.ask(12)["reread"]["question"])
        self.assertIn("in the last 12 hours, as counts", lines)
        self.assertNotIn("herons", lines)
        self.assertNotIn("pond", lines)

    def test_the_five_hour_limit_is_given_until_it_resets_and_the_week_never(self):
        self.assertEqual([(x["name"], x["used"]) for x in self.ask(12)["limits"]], [("5-hour limit", 43)])
        self.history.db.execute("DELETE FROM limits WHERE kind = 'session'")
        self.assertEqual(self.ask(12)["limits"], [])

    def test_a_separate_account_says_why_there_are_no_chats(self):
        self.assertIn("not counted", self.ask(12, account="separate")["chatNote"])

    def test_an_empty_history_is_an_empty_page(self):
        empty = History(":memory:")
        self.addCleanup(empty.db.close)
        found = usage(empty, Settings(), NOW, 12)
        self.assertEqual((found["total"], found["chats"], found["reread"]["tips"], found["reread"]["question"]), (0, [], [], []))

    def test_shares_add_up_to_a_hundred(self):
        self.assertEqual(sum(shares([1, 1, 1])), 100)


class TheProfile(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "p").mkdir()

        def said(mid, at, reread):
            stamp = datetime.fromtimestamp(at, timezone.utc).isoformat()
            return json.dumps({"type": "assistant", "timestamp": stamp, "message": {
                "id": mid, "model": "claude-opus-9", "content": [],
                "usage": {"input_tokens": 1_000_000, "cache_read_input_tokens": reread, "output_tokens": 5}}})
        recent = [said("m1", NOW - HOUR, 0), said("m2", NOW - 60, 3_000_000)]
        old = said("m0", NOW - 40 * 86400, 9_000_000)
        (self.root / "p/one.jsonl").write_text("\n".join([old, *recent]) + "\n")
        (self.root / "p/copy.jsonl").write_text(recent[1] + "\n")
        for path in (self.root / "p").iterdir():
            os.utime(path, (NOW, NOW))

    def test_the_report_counts_the_days_asked_for_and_checks_itself(self):
        text = profile.report(self.root, 14, NOW)
        self.assertIn("Tokens in the last 14 days: 5.0M", text)
        self.assertIn("the same total, 5,000,010.", text)

    def test_the_report_says_when_the_two_counts_differ(self):
        with mock.patch.object(profile, "plain_total", return_value=1):
            self.assertIn("the totals differ", profile.report(self.root, 14, NOW))

    def test_it_writes_nothing_and_can_answer_as_json(self):
        before = sorted(self.root.rglob("*"))
        out = io.StringIO()
        with mock.patch.object(profile, "projects_home", return_value=self.root), \
                mock.patch.object(profile.time, "time", return_value=NOW), redirect_stdout(out):
            self.assertEqual(profile.main(["--days", "60", "--json"]), 0)
        self.assertEqual(json.loads(out.getvalue())["total"], 15_000_015)
        self.assertEqual(sorted(self.root.rglob("*")), before)


if __name__ == "__main__":
    unittest.main()
