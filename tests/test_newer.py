"""The look for a newer version: what it reads, when it asks, what the owner is told, and that it never stops the program."""
import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from pushboat import VERSION, newer, notify
from pushboat import settings as places
from tests.test_program import Case

DAY = 86400
FORMULA = (Path(__file__).parent.parent / "homebrew/pushboat.rb").read_text()
NEXT = "{}.{}.{}".format(*newer.numbers(VERSION)[:2], newer.numbers(VERSION)[2] + 1)
AFTER = "{}.{}.{}".format(*newer.numbers(VERSION)[:2], newer.numbers(VERSION)[2] + 2)


def recipe(version):
    return FORMULA.replace("@VERSION@", version)


class TheRecipe(Case):
    """What is asked, over a real connection."""

    def answer(self, status, text, length=None, wait=0):
        asked = []

        class Site(BaseHTTPRequestHandler):
            def do_GET(self):
                asked.append((self.path, dict(self.headers)))
                self.send_response(status)
                if length:
                    self.send_header("Content-Length", str(length))
                self.end_headers()
                self.wfile.write(text.encode())
                self.wfile.flush()
                over.wait(wait)

            def log_message(self, *_):
                pass
        over = threading.Event()
        self.addCleanup(over.set)
        site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        site.daemon_threads = True
        threading.Thread(target=site.serve_forever, daemon=True).start()
        self.addCleanup(site.server_close)
        self.addCleanup(site.shutdown)
        with mock.patch.object(newer, "BASE", f"http://127.0.0.1:{site.server_port}"):
            return newer.recipe(), asked

    def test_it_asks_for_the_recipe_of_homebrew_with_no_sign_in_and_nothing_about_this_mac(self):
        text, [(path, headers)] = self.answer(200, recipe("1.2.3"))
        self.assertEqual(newer.LINE.search(text)[1], "1.2.3")
        self.assertEqual(path, "/patrickjraymond/homebrew-tap/HEAD/Formula/pushboat.rb")
        self.assertEqual({name.lower() for name in headers}, {"accept-encoding", "connection", "host", "user-agent"})
        self.assertEqual(headers["User-Agent"], "pushboat")

    def test_a_recipe_that_is_not_there_is_no_version(self):
        self.assertEqual(self.answer(404, recipe("1.2.3"))[0], "")

    def test_an_answer_that_breaks_off_or_does_not_end_is_no_version_and_holds_nothing_up(self):
        self.assertIsNone(newer.LINE.search(self.answer(200, '  version "1.2.3', length=100_000)[0]))
        began = time.monotonic()
        with mock.patch.object(newer, "LONGEST", 0.5):
            self.assertEqual(self.answer(200, recipe("1.2.3"), length=100_000, wait=60)[0], "")
        self.assertLess(time.monotonic() - began, 10)

    def test_a_very_long_answer_is_read_only_in_part(self):
        self.assertEqual(len(self.answer(200, "x" * 3 * newer.SIZE)[0]), newer.SIZE)


class TheLook(Case):
    def setUp(self):
        super().setUp()
        self.gives, self.asked = recipe(NEXT), 0

    def read(self):
        self.asked += 1
        return self.gives

    def newest(self):
        return newer.Newest(self.home, self.read)

    def test_a_newer_version_is_known_also_after_a_restart(self):
        newest = self.newest()
        self.assertEqual(newest.known(), {"version": "", "at": 0, "newer": False, "hidden": False, "command": "brew upgrade patrickjraymond/tap/pushboat"})
        newest.look(1000.0)
        self.assertEqual(self.newest().known(), {"version": NEXT, "at": 1000.0, "newer": True, "hidden": False, "command": "brew upgrade patrickjraymond/tap/pushboat"})

    def test_numbers_are_compared_as_numbers(self):
        for running, found, expected in (("0.3.9", "0.3.10", True), ("0.3.10", "0.3.9", False), ("0.3.0", "0.3.0", False), ("0.9.9", "1.0.0", True), ("1.0.0", "0.9.9", False)):
            with self.subTest(f"{running} and {found}"), mock.patch.object(newer, "VERSION", running):
                self.gives = recipe(found)
                newest = self.newest()
                newest.look(1000.0)
                self.assertEqual(newest.known()["newer"], expected)

    def test_it_is_due_once_a_day_and_an_hour_after_a_failure(self):
        newest = self.newest()
        self.assertTrue(newest.due(10 * DAY))
        newest.look(10 * DAY)
        self.assertFalse(newest.due(11 * DAY - 1))
        self.assertTrue(newest.due(11 * DAY))
        self.assertTrue(newest.due(9 * DAY))  # the clock was wrong at the last look
        self.gives = ""  # no answer
        with self.assertRaisesRegex(ValueError, "Try again later"):
            newest.look(11 * DAY)
        self.assertFalse(newest.due(11 * DAY + 3599))
        self.assertTrue(newest.due(11 * DAY + 3600))
        self.assertEqual((newest.known()["version"], newest.known()["at"]), (NEXT, 10 * DAY))  # the last answer stays

    def test_nothing_but_a_whole_version_number_is_taken(self):
        newest = self.newest()
        for text in ("", "<html>Sign in to this network</html>", recipe("1.2"), recipe("1.2.3-beta"), recipe('9.9.9"; system "rm'), recipe("١.٢.٣"), recipe("<b>9.9.9</b>"),
                     '  desc "version 9.9.9"', '  # version "9.9.9"'):
            with self.subTest(text[:40]):
                self.gives = text
                with self.assertRaises(ValueError):
                    newest.look(1000.0)
        self.assertEqual(newest.known()["version"], "")

    def test_a_damaged_file_is_no_version(self):
        self.home.mkdir(parents=True)
        for text in ("", "{", "[]", "null", '{"version": 3}', '{"version": "<b>", "at": 5}', '{"version": "9.9.9", "at": "x"}', '{"version": "9.9.9", "at": 5, "told": []}'):
            with self.subTest(text):
                (self.home / "newest.json").write_text(text)
                self.assertEqual(self.newest().kept, newer.NONE)

    def test_the_owner_is_told_of_each_version_one_time(self):
        newest = self.newest()
        self.assertEqual(newest.news(), "")
        newest.look(1000.0)
        self.assertEqual([newest.news(), newest.news(), self.newest().news()], [NEXT, "", ""])
        self.gives = recipe(AFTER)
        newest.look(2000.0)
        self.assertEqual([newest.news(), newest.news()], [AFTER, ""])


class TheProgram(Case):
    def made(self, gives=None, **more):
        program = self.program(**more)
        self.asked = []

        def read():
            self.asked.append(1)
            if isinstance(gives, Exception):
                raise gives
            return recipe(NEXT) if gives is None else gives
        program.newest.read = read
        program.sweep()
        self.sent = []
        patch = mock.patch.object(notify, "send", lambda *words: self.sent.append(words))
        patch.start()
        self.addCleanup(patch.stop)
        return program

    def card(self, program):
        return next((q for q in program.state()["questions"] if q["id"] == "newer"), None)

    def test_a_newer_version_is_a_card_with_the_command_and_one_notification(self):
        program = self.made()
        self.assertIsNone(self.card(program))
        for _ in range(3):
            program.look_for_newer()
        self.assertEqual((len(self.asked), self.sent), (1, [(f"Pushboat {NEXT} is ready to install", f"This Mac has {VERSION}. The page has the command.")]))
        card = self.card(program)
        self.assertEqual((card["head"], card["command"], card["key"]), (f"Pushboat {NEXT} is ready to install.", "brew upgrade patrickjraymond/tap/pushboat", ""))
        self.assertIn(VERSION, card["text"])

    def test_not_now_puts_off_this_version_and_not_the_next(self):
        program = self.made()
        program.look_for_newer()
        with self.assertRaises(ValueError):
            program.do({"later": AFTER}, "you")
        program.do(self.card(program)["buttons"][0]["do"], "you")
        self.assertIsNone(self.card(program))
        self.assertTrue(program.state()["newest"]["newer"])  # Settings still says it
        program.newest.read = lambda: recipe(AFTER)
        program.do({"newest": "look"}, "you")
        self.assertIn(AFTER, self.card(program)["head"])

    def test_it_never_asks_when_the_owner_switched_it_off_or_setup_is_not_finished(self):
        for more in ({"updates": False}, {"started": False}):
            with self.subTest(more):
                program = self.made(**more)
                program.look_for_newer()
                self.assertEqual(self.asked, [])
        program = self.made()
        program.look_for_newer()
        program.do({"set": {"updates": False}}, "you")
        self.assertIsNone(self.card(program))
        self.assertFalse(places.load().updates)

    def test_look_now_asks_at_once_also_when_it_is_off_and_sends_no_notification(self):
        program = self.made(updates=False)
        program.do({"newest": "look"}, "you")
        self.assertEqual((program.state()["newest"]["version"], self.asked), (NEXT, [1]))
        program.do({"set": {"updates": True}}, "you")
        program.newest.kept["at"] = 0
        program.look_for_newer()
        self.assertEqual(self.sent, [])

    def test_look_now_says_when_no_number_came(self):
        program = self.made(gives="")
        with self.assertRaisesRegex(ValueError, "GitHub did not give the number of the newest version. Try again later."):
            program.do({"newest": "look"}, "you")

    def test_notifications_that_are_off_stay_off(self):
        program = self.made(notify=False)
        program.look_for_newer()
        self.assertEqual(self.sent, [])
        self.assertIsNotNone(self.card(program))

    def test_the_loop_goes_on_when_the_look_fails(self):
        program = self.made(gives=RuntimeError("anything at all"))
        with self.assertLogs(level="WARNING"):
            loop = threading.Thread(target=program.chats_loop)
            loop.start()
            until = time.monotonic() + 10
            while not self.asked and time.monotonic() < until:
                time.sleep(0.02)
            self.assertTrue(loop.is_alive())
            program.stop()
            loop.join()
        self.assertEqual(self.asked, [1])

    def test_the_file_holds_the_version_and_nothing_about_the_project(self):
        program = self.made()
        program.look_for_newer()
        self.assertEqual(set(json.loads((self.home / "newest.json").read_text())), {"version", "at", "told", "hidden"})


if __name__ == "__main__":
    unittest.main()
