"""The exported demo: the same files every time, and nothing in them that reaches the internet."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pushboat.fakes import situations
from pushboat.fakes.export import export

ROOT = Path(__file__).resolve().parent.parent
# what a person can click, and the name of the drawing format inside a picture file
CLICKABLE = re.compile(r"https://github\.com/larkspur/birdlist/issues/\d+|https://github\.com/patrickjraymond/pushboat(?:/issues/new(?:/choose|\?template=another-tool\.yml))?|https://pushboat\.dev/|https://linear\.app/settings/account/security")
NAMES_ONLY = ("http://www.w3.org/2000/svg", "https://linear.app/...")
ADDRESS = re.compile(r"(?:https?:|wss?:)//[\w.-]+\.[a-z]{2,}[^\s\"'`)<>\\]*|[\"'(]//[\w-]+\.[a-z]{2,}", re.I)


def read(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


class TheDemo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.first, cls.again = Path(folder.name) / "first", Path(folder.name) / "again"
        cls.names = export(cls.first)
        # another process with other hashes, as the next person to export it would have
        subprocess.run([sys.executable, "-c", "import sys; from pushboat.fakes.export import export; export(sys.argv[1])",
                        str(cls.again)], cwd=ROOT, env={**os.environ, "PYTHONHASHSEED": "7"}, check=True)
        cls.files = read(cls.first)

    def test_it_is_the_same_byte_for_byte_every_time(self):
        self.assertEqual(self.files, read(self.again))
        self.assertEqual(sorted(self.files), self.names)

    def test_the_page_loads_every_situation_before_the_demo_answers(self):
        loaded = re.findall(r'<script defer src="([^"]+)"', self.files["index.html"].decode())
        data = [name for name in loaded if name.startswith("data-")]
        self.assertEqual(6, len(data))
        self.assertLess(loaded.index(data[-1]), loaded.index("demo.js"))
        self.assertLess(loaded.index("core.js"), loaded.index(data[0]))
        for name in loaded:
            self.assertIn(name, self.files)

    def test_each_situation_holds_everything_the_page_asks_for(self):
        for name in situations.NAMES:
            script = self.files["data-" + name.lower().replace(" ", "-") + ".js"].decode()
            found = json.loads(script.split(f"PB.demo.situations[{json.dumps(name)}] = ", 1)[1].rstrip(";\n"))
            self.assertEqual((True, name, list(situations.NAMES)),
                             (found["state"]["demo"], found["state"]["situation"], found["state"]["situations"]))
            self.assertEqual(["7", "30"], list(found["history"]["days"]))
            self.assertEqual(["3", "6", "12", "24", "168", "720"], list(found["usage"]["hours"]))
            self.assertEqual(["create the agents’ name", "choose how a change is tested", "add the ready label"], found["setup"]["needs"])

    def test_no_file_names_an_address_except_the_links_a_person_clicks(self):
        licenses = ("font/OFL.txt", "font/Inter-OFL.txt")  # words for a person, which no page loads
        for name in licenses:
            self.assertIn("SIL OPEN FONT LICENSE", self.files[name].decode(), name)
        self.assertFalse([n for n, c in self.files.items() if b"OFL" in c and n not in licenses], "nothing loads a license")
        for name, content in self.files.items():
            if name in licenses:
                continue
            left = [a for a in ADDRESS.findall(content.decode("utf-8", "ignore"))
                    if not CLICKABLE.fullmatch(a) and a not in NAMES_ONLY]
            self.assertEqual([], left, name)


if __name__ == "__main__":
    unittest.main()
