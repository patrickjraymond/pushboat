import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from pushboat import notify

NOW = datetime(2026, 12, 22, 14, 0)


class Sending(unittest.TestCase):
    def test_a_title_reaches_the_script_as_words_and_never_as_code(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder) / "osascript"
            fake.write_text(f"#!{sys.executable}\nimport json, sys\nopen(sys.argv[0] + '.args', 'w').write(json.dumps(sys.argv[1:]))\n")
            fake.chmod(0o755)
            title = '-e do shell script "rm -rf x" & quit'
            with mock.patch.dict(os.environ, {"PUSHBOAT_OSASCRIPT": str(fake)}):
                self.assertTrue(notify.send(title, "two\nlines\0"))
            args = json.loads(Path(f"{fake}.args").read_text())
        cut = args.index("--")
        self.assertEqual(args[cut + 1:], [title, "two\nlines"])
        self.assertNotIn("rm -rf", " ".join(args[:cut]))

    def test_a_mac_that_cannot_notify_stops_nothing(self):
        with mock.patch.dict(os.environ, {"PUSHBOAT_OSASCRIPT": "/nowhere/osascript"}):
            self.assertFalse(notify.send("a", "b"))


class WasDown(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.said = []

    def beat(self, minutes_ago):
        (self.home / "beat").write_text((NOW - timedelta(minutes=minutes_ago)).isoformat())

    def start(self, awake_minutes=600):
        since = None if awake_minutes is None else (NOW - timedelta(minutes=awake_minutes)).timestamp()
        return notify.tell_if_it_was_down(self.home, NOW, woke=lambda: since, tell=lambda *words: self.said.append(words))

    def test_a_long_gap_on_a_mac_that_was_awake_is_said_once(self):
        self.beat(40)
        self.assertTrue(self.start())
        self.assertFalse(self.start())
        self.assertEqual(self.said, [("Pushboat was not running",
                                      "Its last sweep was at 13:20. It is running again now.")])

    def test_nothing_is_said_after_a_short_gap_a_sleep_or_with_nothing_to_go_by(self):
        self.assertFalse(self.start())  # never swept
        self.beat(10)
        self.assertFalse(self.start())
        self.beat(400)
        self.assertFalse(self.start(awake_minutes=2))  # just woke or started
        self.assertFalse(self.start(awake_minutes=None))
        self.assertEqual(self.said, [])

    def test_a_stop_the_owner_asked_for_is_not_reported(self):
        self.beat(40)
        (self.home / "stopped").touch()
        self.assertFalse(self.start())
        self.assertEqual(self.said, [])
        self.beat(30)  # the next time it was not asked for
        self.assertTrue(self.start())


if __name__ == "__main__":
    unittest.main()
