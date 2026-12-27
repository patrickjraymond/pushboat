"""What code reads of a change, and the hook that has an agent complete its answer."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pushboat import answer, brief, change, lanes
from pushboat.settings import Rules
from tests import test_lanes

SCRIPT = Path(answer.__file__)


class TheHook(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.transcript = self.root / "one.jsonl"

    def ends(self, role, text, *, asks=None, repair=False, given=None):
        """(exit code, what the agent is told) when it ends with this text."""
        self.transcript.with_suffix(".asks").write_text(json.dumps({"role": role, "rule": "", "asks": asks or {}, "repair": repair}))
        said = {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}
        self.transcript.write_text(json.dumps(said) + "\n" + json.dumps({"type": "user", "message": {"content": "x"}}) + "\n{half")
        call = {"cwd": str(self.root), **(given or {})}
        done = subprocess.run([sys.executable, "-I", str(SCRIPT), str(self.transcript), str(self.root)], input=json.dumps(call), capture_output=True, text=True, cwd=self.root)
        return done.returncode, done.stderr

    def test_an_answer_that_lacks_something_goes_back_two_times_at_most(self):
        empty = '```json\n{"not_asked": [], "findings": []}\n```'
        asks = {"visible": ["list.css"]}
        for _ in range(2):
            code, told = self.ends("review", empty, asks=asks)
            self.assertEqual(code, 2)
            self.assertIn("`screens` needs a picture", told)
        self.assertEqual(self.ends("review", empty, asks=asks)[0], 0)

    def test_a_whole_answer_ends(self):
        self.assertEqual(self.ends("review", '```json\n{"not_asked": [], "findings": []}\n```'), (0, ""))
        self.assertEqual(self.ends("write", "Changed: x\nNot done: none\nNot checked: none"), (0, ""))
        self.assertEqual(self.ends("write", "Changed: x")[0], 2)

    def test_each_open_point_without_an_answer_is_asked_for_at_once(self):
        asks, report = {"points": [[1, "part"], [2, "look"], [4, "wrong"]]}, "Changed: x\nPoint 1: fixed, I ran it\nNot done: none\nNot checked: none"
        code, told = self.ends("write", report, asks=asks)
        self.assertEqual(code, 2)
        self.assertIn("no line for `Point 2:` and `Point 4:`", told)
        self.assertEqual(self.ends("write", f"{report}\nPoint 2: open, no screen here\nPoint 4: not so, it is meant that way", asks=asks), (0, ""))
        code, told = self.ends("review", '```json\n{"points": [{"n": 1, "state": "open"}], "not_asked": [], "findings": []}\n```', asks=asks)
        self.assertEqual(code, 2)
        self.assertIn("`points` has no entry for number 2, 4", told)

    def test_the_words_that_claude_code_gives_come_first(self):
        self.assertEqual(self.ends("write", "I look now.", given={"last_assistant_message": "Changed: x\nNot done: none\nNot checked: none"})[0], 0)

    def test_a_writer_that_hands_over_owes_no_report(self):
        (self.root / "HANDOFF.md").write_text("line 12")
        self.assertEqual(self.ends("write", "I hand over.", given={"cwd": str(self.root / "web")})[0], 0)

    def test_the_form_can_have_headings(self):
        self.assertEqual(self.ends("write", "## Changed\n\nThe list.\n\n## Not done\n\nnone\n\n**Not checked**\nnone\n"), (0, ""))

    def test_what_follows_a_line_of_the_form_is_not_a_part_of_it(self):
        self.assertEqual(brief.read_report("Not done:\nAll is well.\n\nNot checked: none").not_done, ())
        self.assertEqual(brief.read_report("## Not done\n\nThe empty list.\n\n## Commits\n\n- abc the list").not_done, ("The empty list.",))

    def test_a_picture_that_is_not_there_is_asked_for_at_once(self):
        shown = '```json\n{"not_asked": [], "needs_yes": [], "findings": [], "screens": [{"picture": "review-proof/list.png", "shows": "the list"}]}\n```'
        code, told = self.ends("review", shown, asks={"visible": ["list.css"]})
        self.assertEqual(code, 2)
        self.assertIn("review-proof/list.png is not there", told)

    def test_nothing_that_goes_wrong_keeps_an_agent_from_ending(self):
        done = subprocess.run([sys.executable, "-I", str(SCRIPT), str(self.root / "none.jsonl")], input="{", capture_output=True, text=True)
        self.assertEqual(done.returncode, 0)


class WhatAChangeTouches(test_lanes.Lanes):
    def load(self, **files):
        for name in files:
            (self.tmp / "seed" / name).parent.mkdir(parents=True, exist_ok=True)
        self.publish(files)
        lanes.update(str(self.hub), "main", {})
        return lanes.take("926", "main")[1]

    def change(self, folder, **files):
        for name, text in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            self.commit(folder, name, text)
        lanes.collect("926")

    def test_what_a_person_sees_is_told_by_the_file(self):
        folder = self.load(**{"a.txt": "x"})
        self.change(folder, **{"web/list.css": "a", "App/View.swift": "import SwiftUI\n", "App/Store.swift": "import Foundation\n", "tests/page.html": "x", "src/sum.js": "export const a = 1",
                               "src/page.js": "e.innerHTML = 1"})
        self.assertEqual(change.visible("926", "main"), ("App/View.swift", "src/page.js", "web/list.css"))

    def test_a_test_that_moves_is_not_gone(self):
        folder = self.load(**{"tests/test_a.py": "def test_one():\n    pass\n\n\ndef test_two():\n    pass\n", "web/a.test.js": "it('sorts', () => {})\nit('adds', () => {})\n"})
        self.change(folder, **{"tests/test_a.py": "def test_two():\n    pass\n", "tests/test_b.py": "def test_three():\n    pass\n", "web/a.test.js": "it('adds', () => {})\n",
                               "web/b.test.js": "it('sorts', () => {})\n"})
        self.assertEqual(change.tests_gone("926", "main"), ("test_one",))

    def test_tests_of_other_languages_are_found(self):
        def gone(path, *lines):
            with mock.patch.object(lanes, "changes", lambda *_: {path: 1}), mock.patch.object(lanes, "changed_lines", lambda *_: "\n".join(lines)):
                return change.tests_gone("1", "main")
        for path, lines, name in (
                ("src/test/java/ListTest.java", ["-    @Test", "-    void addsAnItem() {"], "addsAnItem"), ("AppTests/List.swift", ["-    @Test func addsAnItem() {"], "addsAnItem"),
                ("src/list.rs", ["-    #[test]", "-    fn adds_an_item() {"], "adds_an_item"), ("tests/ListTests.cs", ["-    [Fact]", "-    public void AddsAnItem()"], "AddsAnItem"),
                ("spec/list_spec.rb", ["-  it 'adds an item' do"], "adds an item"), ("tests/ListTest.php", ["-    public function testAdds(): void"], "testAdds"),
                ("test/list_test.dart", ["-  testWidgets('adds an item', (t) async {"], "adds an item"), ("tests/list_test.cc", ["-TEST(ListTest, Adds) {"], "ListTest, Adds"),
                ("tests/list.bats", ['-@test "adds an item" {'], "adds an item"), ("list_test.go", ['-\tt.Run("adds", func(t *testing.T) {'], "adds"),
                ("src/a.test.js", ["-  it.each([[1, 2]])('adds %i', (a) => {"], "adds %i"), ("src/a.test.js", ["-  it(", "-    'adds an item',"], "adds an item"),
                ("cypress/e2e/list.cy.js", ["-  it('adds', () => {"], "adds"), ("src/a.test.js", ["-  it('adds', () => {", "+  it.skip('adds', () => {"], "adds")):
            self.assertEqual(gone(path, *lines), (name,), path)
        self.assertEqual(gone("src/list.rs", "-    fn adds_an_item() {"), ())
        many = gone("tests/test_a.py", *(f"-def test_{n}():" for n in range(80)))
        self.assertEqual((len(many), many[-1][:17]), (26, "and 55 more tests"))

    def test_what_decides_whether_it_passes_is_named(self):
        folder = self.load(**{"tools/check.sh": "make", "package.json": '{"scripts": {"test": "jest"}}'})
        rules = Rules(check="sh tools/check.sh --all")
        self.change(folder, **{"tools/check.sh": "true", "src/a.js": "1"})
        self.assertEqual(change.gate("926", "main", rules), ("tools/check.sh",))
        self.change(folder, **{"package.json": '{"scripts": {"test": "true"}}'})
        self.assertEqual(change.gate("926", "main", rules), ("package.json", "tools/check.sh"))


for name in [name for name in dir(WhatAChangeTouches) if name.startswith("test_") and name not in vars(WhatAChangeTouches)]:
    setattr(WhatAChangeTouches, name, None)  # those of the class it builds on run in their own file


if __name__ == "__main__":
    unittest.main()
