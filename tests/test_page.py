"""The page's own code, in Node: `page_check.mjs` draws every view and presses its buttons. Skipped where Node is missing."""
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "needs Node")
class ThePage(unittest.TestCase):
    def test_every_check_of_the_pages_own_code_passes(self):
        done = subprocess.run(["node", str(Path(__file__).with_name("page_check.mjs"))], capture_output=True, text=True, timeout=120)
        failed = [line for line in done.stdout.splitlines() if line.startswith("FAIL")]
        self.assertEqual((failed, done.returncode), ([], 0), done.stderr[-2000:])
        self.assertIn("ok    ", done.stdout)


if __name__ == "__main__":
    unittest.main()
