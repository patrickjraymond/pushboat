import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from pushboat import lanes, profile
from pushboat.history import History
from pushboat.logs import ChatReader, add_run_tokens, read_ending, read_run

T0 = 1_800_000_000


def stamp(at):
    return datetime.fromtimestamp(at, timezone.utc).isoformat().replace("+00:00", "Z")


def usage(fresh=0, reread=0, written=0):
    return {"input_tokens": 0, "cache_creation_input_tokens": fresh, "cache_read_input_tokens": reread, "output_tokens": written}


def said(mid, counts, at=T0, model="claude-opus-9", content=None, **more):
    return {"type": "assistant", "timestamp": stamp(at), **more,
            "message": {"id": mid, "model": model, "usage": counts, "content": content or [{"type": "text", "text": "ok"}]}}


def call(mid, counts, tool, at=T0, **args):
    return said(mid, counts, at, content=[{"type": "tool_use", "id": "t-" + mid, "name": tool, "input": args}])


def answer(mid, size):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t-" + mid, "content": "x" * size}]}}


def typed(text):
    return {"type": "user", "origin": {"kind": "human"}, "message": {"content": text}}


def lines(*entries):
    return [json.dumps(e) for e in entries]


def result(fresh, reread, written, error=False):
    return {"type": "result", "subtype": "success", "is_error": error, "modelUsage": {"claude-opus-9[1m]": {
        "inputTokens": 0, "cacheCreationInputTokens": fresh, "cacheReadInputTokens": reread, "outputTokens": written}}}


class Runs(unittest.TestCase):
    def stream(self, *more):
        first = call("m1", usage(1000, 0, 3), "Read", path="a")
        return lines(first, first, answer("m1", 400), said("m2", usage(500, 1000, 3)), *more)

    def test_each_message_counts_once_and_the_written_count_comes_from_the_result(self):
        tokens = read_run(self.stream(result(1500, 1000, 900)))
        self.assertEqual((tokens.fresh, tokens.reread, tokens.written, tokens.steps), (1500, 1000, 900, 2))
        self.assertEqual(tokens.by_model, {"claude-opus-9": [1500, 1000, 900]})
        self.assertEqual(tokens.peak, 1500)

    def test_a_run_that_was_cut_off_keeps_the_messages_counts(self):
        tokens = read_run(self.stream()[:-1] + lines(said("m2", usage(500, 1000, 3))) + ['{"type": "assist'])
        self.assertEqual((tokens.fresh, tokens.reread, tokens.written), (1500, 1000, 6))

    def test_the_sources_add_up_to_what_was_read_again(self):
        tokens = read_run(self.stream(result(1500, 1000, 900)))
        self.assertEqual(sum(tokens.sources.values()), tokens.reread)
        self.assertEqual(tokens.sources, {"start": 1000})

    def test_a_reached_limit_is_an_error_even_when_the_result_says_success(self):
        event = {"type": "rate_limit_event", "rate_limit_info": {
            "status": "rejected", "rateLimitType": "five_hour", "resetsAt": 500,
            "unifiedWindows": {"seven_day": {"utilization": 0.27, "resetsAt": 900}}}}
        ending = read_ending(lines(event, result(1, 1, 1, error=True)))
        self.assertEqual(ending["limits"], [("session", 100, 500)])  # how far the week has gone is not kept
        self.assertEqual((ending["reached"], ending["failed"]), (500, True))

    def test_a_run_adds_its_tokens_to_the_five_minute_rows(self):
        history = History(":memory:")
        add_run_tokens(history, T0, "w", read_run(self.stream(result(1500, 1000, 900))))
        total = history.one("SELECT sum(fresh) f, sum(reread) r, sum(written) w FROM tokens WHERE who = 'w'")
        self.assertEqual(total, {"f": 1500, "r": 1000, "w": 900})


class Chats(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.history = History(":memory:")
        self.reader = ChatReader(self.history, self.root, skip=["/lanes/here"], clock=lambda: T0 + 100)

    def write(self, name, *entries, end="\n"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a") as f:
            f.write("\n".join(lines(*entries)) + end)

    def chat(self, key="one"):
        row = self.history.one("SELECT * FROM chats WHERE id = ?", key)
        return row and {**row, **{k: json.loads(row[k]) for k in ("sources", "sizes", "cuts", "models")}}

    def talk(self):
        self.write("p/one.jsonl", typed("hello"), {"type": "custom-title", "customTitle": "Plan the pond"},
                   call("m1", usage(60_000, 0, 1000), "Bash", command="cd /x && cat notes"), answer("m1", 3000),
                   call("m2", usage(10_000, 60_000, 500), "Bash", command="make test"), answer("m2", 100),
                   said("m3", usage(5000, 70_000, 200)), typed("thanks " * 20),
                   said("m4", usage(1000, 75_000, 200)))

    def test_a_chat_is_counted_with_its_title_and_how_it_grew(self):
        self.talk()
        self.assertEqual(self.reader.read(), 4)
        chat = self.chat()
        self.assertEqual(chat["title"], "Plan the pond")
        self.assertEqual((chat["fresh"], chat["reread"], chat["written"]), (76_000, 205_000, 1900))
        self.assertEqual(chat["sizes"], [60, 70, 75, 76])
        self.assertEqual(chat["peak"], 76_000)

    def project(self, name, url):
        folder = self.root / "code" / name
        folder.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(folder)], check=True)
        subprocess.run(["git", "-C", str(folder), "remote", "add", "origin", url], check=True)
        return str(folder)

    def a_chat(self, name, title, folder):
        self.write(f"p/{name}.jsonl", {"type": "ai-title", "aiTitle": title}, {**typed("hello"), "cwd": folder}, said(f"m-{name}", usage(1000, 0, 10)))

    def used(self):
        return {row["who"]: row["n"] for row in self.history.all("SELECT who, sum(fresh + reread + written) AS n FROM tokens GROUP BY who")}

    def titles(self):
        return {row["id"]: row["title"] for row in self.history.all("SELECT id, title FROM chats WHERE title != '' OR id IN (SELECT chat FROM slots)")}

    def test_a_chat_that_worked_elsewhere_is_only_a_number(self):
        mine, client = self.project("mine", "git@github.com:Me/Side.git"), self.project("client", "https://github.com/client/private.git")
        self.reader.repo = "me/side"
        self.a_chat("one", "Plan the pond", mine)
        self.a_chat("two", "The secret merger", client)
        self.a_chat("three", "Another secret", str(self.root / "gone"))
        self.a_chat("four", "A third secret", "")
        self.assertEqual(self.reader.read(), 4)
        self.write("p/two.jsonl", {"type": "custom-title", "customTitle": "The secret again"}, said("m-later", usage(500, 0, 10)))
        self.assertEqual(self.reader.read(), 1)
        self.assertEqual((self.titles(), self.used()), ({"one": "Plan the pond"}, {"c": 1010, "x": 3 * 1010 + 510}))
        self.assertEqual({(row["model"], row["source"]) for row in self.history.all("SELECT * FROM tokens WHERE who = 'x'")}, {("", "")})
        self.assertEqual([row["chat"] for row in self.history.all("SELECT chat FROM slots")], ["one"])
        self.assertNotIn("secret", json.dumps([dict(r) for table in ("chats", "logs") for r in self.history.all(f"SELECT * FROM {table}")]))

    def test_each_message_counts_for_the_folder_that_it_worked_in(self):
        self.reader.repo = "me/side"
        above, mine = str(self.root), self.project("mine", "https://github.com/me/side.git")
        self.write("p/one.jsonl", {"type": "ai-title", "aiTitle": "Plan the pond"}, {**typed("hello"), "cwd": above},
                   {**said("m1", usage(100_000, 0, 10)), "cwd": above})
        self.reader.read()
        self.assertEqual((self.titles(), self.used()), ({}, {"x": 100_010}))
        self.assertNotIn("pond", json.dumps(self.history.all("SELECT * FROM logs")))
        self.write("p/one.jsonl", {**said("m2", usage(1000, 100_000, 10)), "cwd": mine}, {**said("m3", usage(1000, 101_000, 10)), "cwd": above})
        self.reader.read()
        self.assertEqual((self.titles(), self.used()), ({"one": "Plan the pond"}, {"c": 101_010, "x": 100_010 + 102_010}))
        self.assertEqual((self.chat()["sizes"], self.chat()["fresh"]), ([100, 101, 102], 1000))  # the conversation is whole, the tokens are the project's

    def test_a_chat_above_whose_helpers_worked_in_the_project_has_its_title(self):
        self.reader.repo = "me/side"
        mine = self.project("mine", "https://github.com/me/side.git")
        self.a_chat("one", "Plan the pond", str(self.root))
        def helper(n):
            self.write(f"p/one/subagents/agent-{n}.jsonl", {**said(f"h{n}", usage(500, 0, 10)), "cwd": mine, "isSidechain": True, "agentId": f"{n}"})
        helper(1)
        self.reader.read()
        self.assertEqual((self.titles(), self.used()), ({"one": "Plan the pond"}, {"c": 510, "x": 1010}))
        self.assertEqual((self.chat()["sizes"], self.chat()["peak"]), ([1], 1000))
        self.write("p/one.jsonl", {"type": "custom-title", "customTitle": "Plan the lake"})
        helper(2)
        self.reader.read()
        self.assertEqual(self.titles(), {"one": "Plan the lake"})
        helper(3)
        self.reader.read()
        self.assertEqual(self.titles(), {"one": "Plan the lake"})

    def test_a_copy_is_known_by_each_form_of_its_address(self):
        self.reader.repo = "me/side"
        for n, (url, ours) in enumerate({
                "https://github.com/me/side": True, "https://someone@github.com/Me/Side.git/": True, "git@github.com:me/side.git": True,
                "git@github.com-work:me/side.git": True, "ssh://git@ssh.github.com:443/me/side.git": True, "gh:me/side": True,
                "https://github.com/other/side.git": False, "https://github.com/me/side-two.git": False, "https://github.com/me/side/wiki": False}.items()):
            with self.subTest(url):
                self.assertEqual(self.reader.ours(self.project(f"copy{n}", url)), ours)
        for folder in ("", "not/whole", "/", "/nowhere/at/all", str(self.root)):
            self.assertFalse(self.reader.ours(folder), folder)

    def test_a_folder_that_could_not_be_read_once_is_asked_again(self):
        self.reader.repo = "me/side"
        mine = self.project("mine", "https://github.com/me/side.git")
        self.write("p/one.jsonl", {**said("m1", usage(100, 0, 0)), "cwd": mine})
        with mock.patch.object(lanes, "run_git", side_effect=lanes.LaneError("git took too long")):
            self.assertEqual(self.reader.read(), 1)
        self.write("p/one.jsonl", {**said("m2", usage(100, 100, 0)), "cwd": mine})
        self.reader.read()
        self.assertEqual(self.used(), {"x": 100, "c": 200})

    def test_a_chat_in_a_working_copy_that_was_removed_is_still_of_the_project(self):
        self.reader.repo = "me/side"
        mine = self.project("mine", "https://github.com/me/side.git")
        self.a_chat("one", "Plan the pond", f"{mine}/.claude/worktrees/gone/app")
        self.reader.read()
        self.assertEqual(self.titles(), {"one": "Plan the pond"})

    def test_each_project_has_its_own_count_and_finds_it_again(self):
        self.history = History(self.root / "history.db", self.root / "side")
        self.addCleanup(self.history.db.close)

        def read(repo):
            reader = ChatReader(self.history, self.root, clock=lambda: T0 + 100, repo=repo)
            return reader.read(), self.titles(), self.used()
        self.a_chat("one", "Plan the pond", self.project("mine", "https://github.com/me/side.git"))
        self.a_chat("two", "Mow the lawn", self.project("client", "https://github.com/client/private.git"))
        self.history.add_tokens(T0, "w", "opus", "", 5, 0, 0)
        side = {"one": "Plan the pond"}, {"c": 1010, "x": 1010, "w": 5}
        self.assertEqual(read("me/side"), (2, *side))
        self.history.use(self.root / "private")
        self.assertEqual((self.titles(), self.used()), ({}, {}))
        self.assertEqual(read("client/private"), (2, {"two": "Mow the lawn"}, {"c": 1010, "x": 1010}))
        self.history.use(self.root / "side")
        self.assertEqual(read("me/side"), (0, *side))

    def test_a_reading_that_began_for_another_project_writes_nothing(self):
        self.history = History(self.root / "history.db", self.root / "side")
        self.addCleanup(self.history.db.close)
        self.talk()
        reader = ChatReader(self.history, self.root, clock=lambda: T0 + 100, repo="me/side")
        self.history.use(self.root / "private")
        with self.assertRaisesRegex(RuntimeError, "another project"):
            reader.read()
        self.assertEqual((self.used(), self.history.all("SELECT * FROM logs"), self.history.all("SELECT * FROM seen")), ({}, [], []))

    def test_rereading_is_credited_to_what_was_added(self):
        self.talk()
        self.reader.read()
        # the file read is carried by two later messages, the command's output by one
        self.assertEqual(self.chat()["sources"], {"start": 180_000, "wrote": 2500, "files": 18_000, "commands": 4500})

    def test_nothing_is_counted_twice_when_it_is_read_again_or_copied_to_another_chat(self):
        self.talk()
        self.reader.read()
        self.assertEqual(self.reader.read(), 0)
        self.write("p/two.jsonl", said("m4", usage(1000, 75_000, 200)))
        self.assertEqual(ChatReader(self.history, self.root, clock=lambda: T0 + 100).read(), 0)
        self.assertIsNone(self.chat("two"))
        self.assertEqual(self.history.one("SELECT sum(reread) n FROM tokens")["n"], 205_000)

    def test_only_new_lines_are_read_and_a_half_written_one_waits(self):
        self.write("p/one.jsonl", said("m1", usage(100, 0, 1)))
        half = json.dumps(said("m2", usage(50, 100, 2)))
        with open(self.root / "p/one.jsonl", "a") as f:
            f.write(half[:30])
        self.assertEqual(self.reader.read(), 1)
        with open(self.root / "p/one.jsonl", "a") as f:
            f.write(half[30:] + "\n")
        self.assertEqual(self.reader.read(), 1)
        self.assertEqual(self.chat()["sizes"], [0, 0])
        self.assertEqual(self.chat()["reread"], 100)

    def test_a_subagent_counts_with_the_chat_that_started_it_but_not_in_its_sizes(self):
        self.write("p/one.jsonl", said("m1", usage(100_000, 0, 1)))
        self.write("p/one/subagents/agent-a.jsonl", said("s1", usage(7000, 0, 3), isSidechain=True, agentId="a"))
        self.reader.read()
        self.assertEqual(self.chat()["fresh"], 107_000)
        self.assertEqual(self.chat()["sizes"], [100])

    def test_after_a_summary_the_conversation_starts_again(self):
        self.write("p/one.jsonl", said("m1", usage(50_000, 0, 1)), said("m2", usage(150_000, 50_000, 1)),
                   {"type": "system", "subtype": "compact_boundary"}, said("m3", usage(60_000, 0, 1)),
                   said("m4", usage(1000, 60_000, 1)))
        self.reader.read()
        chat = self.chat()
        self.assertEqual(chat["cuts"], [2])
        self.assertEqual(chat["sizes"], [50, 200, 60, 61])
        self.assertEqual(chat["sources"]["wrote"], 10_000)

    def test_the_lanes_own_logs_are_not_chats(self):
        self.write("-lanes-here-1/one.jsonl", said("m1", usage(100, 0, 1)))
        self.assertEqual(self.reader.read(), 0)

    def test_no_words_from_a_log_reach_the_history(self):
        self.write("p/one.jsonl", typed("zebrafinch"), call("m1", usage(10, 0, 1), "Bash", command="echo zebrafinch"),
                   answer("m1", 5), said("m2", usage(10, 10, 1), content=[{"type": "text", "text": "zebrafinch"}]))
        self.reader.read()
        self.assertNotIn("zebrafinch", "\n".join(self.history.db.iterdump()))



class ProfileWords(unittest.TestCase):
    def test_one_day_and_a_small_share_read_as_a_person_says_them(self):
        said = profile.plain({"total": 1_000_000, "check": 1_000_000, "days": 1, "chats": [], "sources": [], "tips": [],
                              "kinds": {"reread": 970_000, "new": 27_000, "written": 3_000}, "models": {"Opus": 998_000, "Haiku": 2_000}})
        self.assertIn("Tokens in the last day: 1.0M", said)
        self.assertRegex(said, r"written \S+ \(under 1%\)")
        self.assertRegex(said, r"Haiku +\S+  under 1%")
        self.assertNotIn(" 0%", said)


if __name__ == "__main__":
    unittest.main()
