import json
import tempfile
import unittest
from pathlib import Path

from pushboat import release
from pushboat.github import App, Owner
from pushboat.host import Host
from pushboat.settings import Settings
from tests.fake_github import REPO, FakeGitHub

BUILD = {"name": "1.4, build 212", "when": "2026-03-02T14:05:00-08:00", "words": "Packaging failed.",
         "steps": [{"name": "Unit tests", "result": "passed", "took_seconds": 180},
                   {"name": "Package", "result": "failed", "took_seconds": 40, "note": "The certificate\nexpired."},
                   {"name": "Upload", "result": "waiting"}]}


class TheFile(unittest.TestCase):
    def read(self, text):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "release.json"
        if text is not None:
            path.write_text(text)
        return release.builds(Settings(release_file=str(path)), None)

    def test_the_builds_in_the_file_are_what_the_page_draws(self):
        build = self.read(json.dumps({"builds": [BUILD]}))[0]
        self.assertEqual((build["name"], build["when"], build["words"]), ("1.4, build 212", "Mar 2", "Packaging failed."))
        self.assertEqual([(s["t"], s["k"], s["took"], s["note"], s["do"]) for s in build["steps"]],
                         [("Unit tests", "yes", "3 min", "", None), ("Package", "no", "40 s", "The certificate expired.", None),
                          ("Upload", "off", "", "", None)])

    def test_the_example_in_the_docs_reads(self):
        doc = (Path(__file__).resolve().parent.parent / "docs/release-file.md").read_text()
        example = doc.split("```json\n")[1].split("```")[0]
        self.assertEqual(len(self.read(example)[0]["steps"]), 3)

    def test_no_file_yet_shows_nothing_and_a_broken_one_says_so(self):
        self.assertEqual(self.read(None), [])
        self.assertEqual(release.builds(Settings(), None), [])
        for text in ("not json", '{"builds": [{"name": 1, "steps": []}]}', '{"builds": [{"name": "a", "steps": [{}]}]}', "[]",
                     " " * (release.SIZE + 1)):
            found = self.read(text)
            self.assertEqual(found[0]["steps"], [], text[:40])
            self.assertIn("could not be read", found[0]["words"])


class TheWorkflow(unittest.TestCase):
    def setUp(self):
        self.github = FakeGitHub()
        self.github.workflow("release.yml", "Release", "on: push")
        flow = self.github.data.workflows[0]["id"]
        self.run_id = str(self.github.run_of(flow, "1.4", conclusion="failure", steps=[("Package", "failure")]))
        settings = Settings(repo=REPO, release_workflow="Release")
        self.host = Host(settings, Owner(self.github), App(settings, self.github))
        self.shown = release.builds(settings, self.host)

    def test_a_failed_step_can_be_run_again(self):
        release.rerun(self.shown, self.run_id, self.host)
        self.assertEqual(self.github.data.reruns, [int(self.run_id)])

    def test_a_run_the_page_was_not_given_a_button_for_is_refused(self):
        with self.assertRaisesRegex(ValueError, "not one that can run again"):
            release.rerun(self.shown, "999", self.host)
        self.assertEqual(self.github.data.reruns, [])


if __name__ == "__main__":
    unittest.main()
