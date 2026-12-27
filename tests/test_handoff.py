import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pushboat import handoff


def said(context, **more):
    usage = {"input_tokens": 10, "cache_creation_input_tokens": 90, "cache_read_input_tokens": context - 100}
    return json.dumps({"type": "assistant", "message": {"id": "m", "usage": usage}, **more}) + "\n"


class Handoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.transcript = self.folder / "run.jsonl"

    def hook(self):
        done = subprocess.run([sys.executable, "-I", handoff.__file__, str(self.folder), str(self.transcript), "1000"],
                              input="{}", capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"] if done.stdout else ""

    def test_a_conversation_under_the_limit_is_left_alone(self):
        self.transcript.write_text(said(999))
        self.assertEqual(self.hook(), "")

    def test_the_writer_is_told_once_to_end_and_leave_a_note(self):
        self.transcript.write_text(said(500) + said(1500) + said(9000, parent_tool_use_id="t") + '{"type":"assis')
        told = self.hook()
        self.assertIn(handoff.NOTE, told)
        self.assertIn("Never commit it", told)
        self.assertEqual(self.hook(), "")


if __name__ == "__main__":
    unittest.main()
