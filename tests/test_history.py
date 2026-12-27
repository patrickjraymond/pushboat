import csv
import io
import tempfile
import unittest
from pathlib import Path

from pushboat.history import History, columns_of
from pushboat.shapes import Sample


class TheHistoryFile(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "history.db"
        self.history = History(self.path)

    def test_writing_a_row_again_replaces_it_and_it_is_there_after_a_restart(self):
        for used in (10, 20):
            self.history.put("limits", (5, "weekly", used, 100))
        self.assertEqual(History(self.path).all("SELECT used FROM limits"), [{"used": 20}])

    def test_each_project_has_its_own_issues_and_they_are_there_when_it_comes_back(self):
        def issue(title, end):
            return {**dict.fromkeys(columns_of("tickets")), "id": f"2:{end}", "ticket": "2", "title": title, "end": end}
        def titles():
            return [r["title"] for r in self.history.since("tickets", 0)]
        self.history.put("tickets", issue("From an older version", 1))
        birds, plants = (self.path.parent / "projects" / name for name in ("birds", "plants"))
        self.history.use(birds)
        self.history.put("tickets", issue("Birds", 2))
        self.history.put("limits", (1, "session", 20, 9))
        self.history.use(plants)
        self.assertEqual(titles(), [])
        self.history.put("tickets", issue("Plants", 3))
        self.history.use(birds)
        self.assertEqual(titles(), ["From an older version", "Birds"])
        self.history.db.close()
        self.history = History(self.path, plants)
        self.assertEqual((titles(), self.history.all("SELECT used FROM limits")), (["Plants"], [{"used": 20}]))
        self.assertEqual(self.history.as_spreadsheet().count("\n"), 2)

    def test_from_an_older_version_the_agents_tokens_come_along_and_the_chats_are_counted_again(self):
        self.history.add_tokens(600, "w", "opus", "", 1, 2, 3)
        self.history.add_tokens(600, "c", "opus", "", 7, 7, 7)
        self.history.put("seen", ("m1",))
        self.history.put("logs", ("/a.jsonl", 5, "{}"))
        self.history.use(self.path.parent / "birds")
        self.assertEqual([(r["who"], r["written"]) for r in self.history.all("SELECT * FROM tokens")], [("w", 3)])
        self.assertEqual((self.history.all("SELECT * FROM seen"), self.history.all("SELECT * FROM logs")), ([], []))
        self.history.add_tokens(600, "x", "", "", 1, 1, 1)
        self.history.db.close()
        self.history = History(self.path, self.path.parent / "birds")  # and only the first time
        self.assertEqual(sorted(r["who"] for r in self.history.all("SELECT * FROM tokens")), ["w", "x"])

    def test_tokens_of_the_same_five_minutes_are_added_up(self):
        self.history.add_tokens(601, "w", "opus", "", 1, 2, 3)
        self.history.add_tokens(899, "w", "opus", "", 1, 2, 3)
        self.assertEqual(self.history.all("SELECT at, fresh, reread, written FROM tokens"),
                         [{"at": 600, "fresh": 2, "reread": 4, "written": 6}])

    def test_the_new_tables_hold_a_chats_five_minutes_and_each_message_once(self):
        self.history.put("slots", ("one", 300, 1, 2, 3))
        self.history.put("seen", ("m1",), ("m1",))
        self.assertEqual(self.history.one("SELECT chat, at, written FROM slots"), {"chat": "one", "at": 300, "written": 3})
        self.assertEqual(self.history.all("SELECT id FROM seen"), [{"id": "m1"}])

    def test_a_reading_is_kept_for_its_five_minutes(self):
        self.history.put_sample(Sample(at=612, cpu_lanes=4, who={"Lane 1": [4, 1]}))
        self.assertEqual(self.history.one("SELECT at, cpu_lanes FROM mac"), {"at": 600, "cpu_lanes": 4})

    def test_a_title_that_looks_like_a_formula_stays_text_in_the_spreadsheet(self):
        self.history.put("tickets", ("1", "7", "=SUM(A1)", "", 1, 0, 10, "merged", "", 0, 5, 3, 1))
        rows = list(csv.DictReader(io.StringIO(self.history.as_spreadsheet().lstrip("\ufeff"))))
        self.assertEqual(rows[0]["title"], "'=SUM(A1)")


if __name__ == "__main__":
    unittest.main()
