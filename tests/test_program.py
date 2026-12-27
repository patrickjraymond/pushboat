import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from pushboat import lanes
from pushboat import program as programs
from pushboat import settings as places
from pushboat.fakes.world import FakeWorld
from pushboat.settings import Rules, Settings
from pushboat.setup import Outside
from pushboat.shapes import Offline, SignedOut, Ticket
from tests.test_runner import Scene

GOAL = "## Goal\nSightings show on a map.\n\n## Done when\n- A map shows them.\n\n## Where\napp/map.js\n"


class Host:
    def __init__(self):
        self.rerun_ids, self.public, self.asked = [], False, 0

    def is_public(self):
        self.asked += 1
        return self.public

    def has_checks(self):
        return True

    def builds(self):
        return []

    def rerun(self, run_id):
        self.rerun_ids.append(run_id)


class StandIn(FakeWorld):
    """The made-up world with the calls the program adds to the belt's."""

    def __init__(self, settings, history):
        now = datetime.now().astimezone()
        tickets = [Ticket("1", "Show sightings on a map", GOAL, 2, now.isoformat()),
                   Ticket("2", "Export a list", GOAL, 3, now.isoformat())]
        super().__init__(Path(os.environ["PUSHBOAT_HOME"]), settings, now, tickets)
        for key in self.tickets:
            self.mark_ready(key)
        self.host, self.rules, self.read, self.broken, self.ticks = Host(), Rules(check="make check"), [], None, 0

    def keep_copy(self, now):
        pass

    def tick(self, now):
        self.ticks += 1
        if self.broken:
            raise self.broken
        self.advance(now - self.now)
        self.read = self.units()

    def units(self):
        self.read = super().units()
        return self.read

    def look_again(self):
        self.looked = self.ticks

    def standing(self):
        return None

    def ended(self):
        return set()

    def put_answer(self, answer):
        self.pressed = [a for a in self.pressed if a.key != answer.key] + [answer]

    def take_back(self, key):
        before = len(self.pressed)
        self.pressed = [a for a in self.pressed if a.key != key]
        return len(self.pressed) < before

    def pending(self):
        return list(self.pressed)

    def set_pause(self, paused):
        self.is_paused = paused

    @property
    def last_units(self):
        return self.read

    def live(self):
        return {}

    def open_tickets(self):
        return list(self.tickets.values())

    def release_lists(self):
        return []

    def read_at(self):
        return {"GitHub": time.time()}

    def hold(self, now):
        return None

    def trees(self):
        return {}

    def is_ours(self, pid):
        return False


class Keys:
    def get(self, name):
        return ""


def outside(**more):
    def run(args, timeout=30):
        return 127, "", ""
    return Outside(**{"owner": Owner(), "keys": Keys(), "run": run, "signed_in": lambda: True, "recipe": lambda: "", **more})


class Owner:
    def wide(self):
        return False

    def call(self, method, path, body=None, params=None):
        return {"login": "larkspur"}

    def pages(self, *args, **more):
        return []


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name) / "home"
        env = {"PUSHBOAT_HOME": str(self.home), "PUSHBOAT_LANES": str(Path(folder.name) / "lanes"),
               "PUSHBOAT_OSASCRIPT": "/usr/bin/true", "PUSHBOAT_CAFFEINATE": "/usr/bin/true",
               "CLAUDE_CONFIG_DIR": str(Path(folder.name) / "claude")}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)

    def program(self, started=True, **more):
        places.save(Settings(**{"repo": "larkspur/birdlist", "started": started, "account": "own", **more}))
        program = programs.Program(self.home, make_world=StandIn, outside=outside())
        self.addCleanup(program.book.db.close)
        return program

    def swept(self):
        program = self.program()
        program.sweep()
        return program


class TheStart(Case):
    def test_it_says_that_it_is_paused_before_it_has_looked_at_anything(self):
        self.assertFalse(self.program().state()["paused"])
        (self.home / "HOLD").touch()
        found = self.program().state()
        self.assertEqual((found["paused"], found["headline"]["lead"]), (True, "Paused."))


class TheSweep(Case):
    def test_a_sweep_starts_ready_tickets_and_the_page_is_given_them(self):
        program = self.swept()
        program.sweep()
        state = program.state()
        self.assertEqual(sorted(state["tickets"]), ["1", "2"])
        self.assertEqual(state["settings"]["repo"], "larkspur/birdlist")
        self.assertIn("GitHub", [w["head"] for w in state["health"]])
        self.assertEqual([c["head"] for c in state["connections"]][0], "GitHub")

    def test_the_page_is_brought_up_to_date_while_an_issue_waits_for_another_one(self):
        for state in ("ready", "backlog", "started"):  # of the issue that it waits for. started: a person works on it
            with self.subTest(state):
                self.setUp()
                program = self.program()
                world = program.world()
                world.tickets["2"] = replace(world.tickets["2"], blockers=("1",))
                if state != "ready":
                    world.tickets["1"] = replace(world.tickets["1"], state=state, ready_by="", ready_since="")
                with self.assertNoLogs(level="ERROR"):
                    for _ in range(3):
                        program.sweep()
                found = program.state()
                self.assertEqual(sorted(found["tickets"]), ["1", "2"])
                self.assertTrue(found["queue"]["waiting"][0][1].startswith("Waits for #1"), found["queue"])

    def test_a_new_install_with_its_page_open_looks_for_the_first_issue_at_every_sweep(self):
        program = self.program()
        world = program.world()
        world.tickets.clear()
        world.looked = None
        program.sweep()
        self.assertTrue(program.state()["fresh"])
        program.sweep()
        self.assertIsNotNone(world.looked)
        world.tickets["3"] = Ticket("3", "Count birds", GOAL, 1, created="2026-12-01", state="backlog")
        program.sweep()
        world.looked = None
        program.sweep()
        self.assertIsNone(world.looked)

    def test_nothing_is_swept_before_setup_is_finished(self):
        program = self.program(started=False)
        program.sweep()
        self.assertIsNone(program._world)
        self.assertEqual(program.state()["tickets"], {})

    def test_load_is_for_each_core(self):
        program = self.program()
        with mock.patch.object(os, "getloadavg", return_value=(18.0, 0, 0)):
            program.sweep()
        found = program.state()["mac"]
        self.assertEqual(found["load"], round(18.0 / found["cores"], 1))

    def test_the_page_does_not_wait_for_a_slow_sweep(self):
        program = self.swept()
        entered, go = threading.Event(), threading.Event()
        program._world.tick = lambda now: (entered.set(), go.wait(10))
        sweeping = threading.Thread(target=program.sweep)
        sweeping.start()
        self.addCleanup(sweeping.join)
        self.addCleanup(go.set)
        self.assertTrue(entered.wait(5))
        began = time.monotonic()
        program.state()
        program.do({"pause": True}, "you")
        self.assertTrue(program.state()["paused"])
        self.assertLess(time.monotonic() - began, 2)

    def test_a_sweep_that_fails_is_one_line_and_the_next_one_still_comes(self):
        program = self.swept()
        program._world.broken = RuntimeError("the disk\nwent away")
        with self.assertLogs(level="ERROR") as said:
            program.sweep()
        self.assertEqual(said.records[0].getMessage(), "the sweep failed: the disk went away")
        program._world.broken = None
        program.sweep()
        self.assertEqual(program._world.ticks, 3)

    def test_a_refused_sign_in_is_a_question_and_is_tried_again(self):
        program = self.swept()
        program._world.broken = SignedOut("GitHub refused the sign-in")
        with self.assertLogs(level="ERROR"):
            program.sweep()
        state = program.state()
        self.assertEqual(state["questions"][0]["head"], "Sign in again on this Mac.")
        self.assertEqual(state["headline"]["case"], "needs")
        self.assertIn(("no", "GitHub"), [(row["k"], row["head"]) for row in state["health"]])
        program._world.broken = None
        program.sweep()
        self.assertNotIn("signed-out", [q["id"] for q in program.state()["questions"]])

    def test_a_missing_linear_key_asks_for_the_key_and_opens_its_field(self):
        program = self.swept()
        program._world.broken = SignedOut("There is no Linear key in the Keychain")
        with self.assertLogs(level="ERROR"):
            program.sweep()
        card = program.state()["questions"][0]
        self.assertEqual((card["head"], card["buttons"][0]["do"]), ("Connect Linear with a key.", {"go": "settings", "tab": "issues"}))


class TheRepository(Case):
    def test_nothing_of_the_last_project_can_be_pressed_after_a_change(self):
        program = self.program()
        program.sweep()
        self.assertTrue(program.view.units)
        program.change(repo="larkspur/plants")
        found = program.state()
        self.assertEqual((program.view.units, found["open"], found["queue"]["ready"], [q for q in found["questions"] if q["key"]]), ([], [], [], []))

    def test_an_install_from_before_each_project_had_a_folder_keeps_its_issues(self):
        places.write_private(self.home / "lanes.json", '{"3": {"key": "3"}}')
        places.write_private(self.home / "held.json", '{"1": "3"}')
        program = self.program()
        self.assertEqual((lanes.holders(), (places.project() / "lanes.json").exists()), ({1: "3"}, True))
        self.assertEqual(program.book.all("SELECT * FROM tickets"), [])

    def test_history_shows_the_issues_of_the_project_that_is_chosen_now(self):
        program, now = self.program(), time.time()
        program.book.put("tickets", (f"2:{now}", "2", "Birds of today", "", 1, now - 60, now, "merged", "", 0, 5, 9, 1))
        titles = lambda: [t["title"] for t in program.history(7)["tickets"]]
        self.assertEqual(titles(), ["Birds of today"])
        program.change(repo="larkspur/plants")
        self.assertEqual((titles(), program.state()["merged"]["new"]), ([], 0))
        program.change(repo="larkspur/birdlist")
        self.assertEqual(titles(), ["Birds of today"])

    """Its owner can make it public or private on GitHub at any time."""

    def looked_at(self, public=True, **chosen):
        program = self.program(**chosen)
        program.world().host.public = public
        program.sweep()
        return program

    def card(self, program):
        return next((q for q in program.state()["questions"] if q["id"] == "public"), None)

    def test_one_that_became_public_asks_before_a_merge_again_and_says_so_until_it_was_read(self):
        program = self.looked_at(merge="auto", sandbox="hidden")
        self.assertEqual((places.load().public, places.load().merge, program._world.settings.merge), (True, "ask", "ask"))
        card = self.card(program)
        self.assertEqual(card["head"], "Your repository is public now.")
        self.assertIn("asks you before each change goes in", card["text"])
        self.assertNotIn("Files hidden", card["text"])
        program.sweep()
        self.assertTrue(self.card(program))
        program.do(card["buttons"][-1]["do"], "phone")
        program.sweep()
        self.assertIsNone(self.card(program))

    def test_it_goes_back_to_files_hidden_closes_the_extra_folders_and_says_so(self):
        for opened in ({"sandbox": "off"}, {"sandbox": "light"}, {"sandbox": "hidden", "also_read": ["/opt/tools"]}):
            program = self.looked_at(merge="protected", **opened)
            mine, card = places.load(), self.card(program)
            self.assertEqual((mine.sandbox, mine.also_read, mine.merge), ("hidden", [], "protected"), opened)
            self.assertIn("Agents have Files hidden again, and can read no other folder.", card["text"])
            self.assertEqual(card["buttons"][0]["do"], {"go": "settings", "tab": "agents"})
            program.do(card["buttons"][-1]["do"], "you")
            self.assertEqual((self.card(program), places.load().closed_again), (None, False))

    def test_a_start_that_finds_it_public_has_the_program_look_at_once(self):
        program = self.looked_at(public=False, sandbox="light")
        host = program._world.host
        host.public = program._world.went_public = True
        program.sweep()
        self.assertEqual((places.load().sandbox, places.load().public, program._world.went_public), ("hidden", True, False))

    def test_it_is_asked_at_the_start_and_once_a_day(self):
        program = self.looked_at(public=False)
        program.sweep()
        host = program._world.host
        self.assertEqual((host.asked, self.card(program)), (1, None))
        host.public, now = True, time.time()
        with mock.patch.object(programs.time, "time", lambda: now + 86401):
            program.sweep()
        self.assertEqual((host.asked, places.load().public), (2, True))

    def test_one_that_is_private_again_is_known_too_and_no_answer_is_asked_for_again(self):
        program = self.looked_at(public=False, **{"merge": "ask"})
        program.change(public=True, became_public=True)
        program.public_at = 0
        with mock.patch.object(program._world.host, "is_public", side_effect=programs.Offline("no answer")), self.assertLogs(level="WARNING"):
            program.sweep()
        self.assertTrue(places.load().public)
        program.sweep()
        self.assertEqual((places.load().public, self.card(program)), (False, None))


class TheChoice(Case):
    """What agents can use, for someone whose settings are from before that could be chosen."""

    def cards(self, program):
        return [q for q in program.state()["questions"] if q["id"] == "sandbox"]

    def test_it_is_offered_until_it_is_made_or_left_and_changes_nothing_by_itself(self):
        program = self.swept()
        card, = self.cards(program)
        self.assertEqual([b["do"] for b in card["buttons"]], [{"go": "settings", "tab": "agents"}, {"set": {"sandbox_chosen": True}}])
        program.sweep()
        self.assertEqual((places.load().sandbox, len(self.cards(program))), ("off", 1))
        program.do(card["buttons"][1]["do"], "phone")
        self.assertEqual((places.load().sandbox, self.cards(program)), ("off", []))

    def test_the_page_says_what_agents_reach_at_each_level(self):
        for level, account, claude in (("off", "read what you can read", "Signed in through Claude Code itself."), ("hidden", "only their copy", "need a token of their own")):
            program = self.program(sandbox=level, sandbox_chosen=True)
            program.outside.owner.wide = lambda: True
            program.sweep()
            state = program.state()
            self.assertEqual(self.cards(program), [])
            self.assertIn(account, next(c["text"] for c in state["connections"] if c["head"] == "Mac account"))
            self.assertIn(claude, state["agents"][0]["text"])
            self.assertEqual(any(row["w"] == "Wide" for row in state["health"]), level == "off")

    def test_the_level_is_not_changed_from_the_phone_or_past_setup(self):
        program = self.swept()
        for action, who in (({"setup": {"sandbox": "off"}}, "phone"), ({"set": {"sandbox": "off"}}, "you"), ({"set": {"also_read": ["/opt"]}}, "you")):
            with self.assertRaises(ValueError):
                program.do(action, who)


class TheClock(Case):
    """Its waits are real seconds, so a day that should be quick is over long before one full wait."""

    def run_for(self, world, seconds):
        program = self.program()
        program._world = world
        program.sweep = world.sweep
        thread = threading.Thread(target=program.clock)
        thread.start()
        time.sleep(seconds)
        program.stop()
        thread.join(5)
        return world.swept

    def test_the_step_after_a_step_does_not_wait_for_the_next_half_minute(self):
        world = Steps(steps=3)
        with mock.patch.object(programs, "AGAIN", 0.05):
            self.assertEqual(self.run_for(world, 1), 4)  # three that took a step, one that found nothing, then rest

    def test_an_agent_that_ends_wakes_it_once(self):
        world = Steps(steps=0, ends_after=0.3)
        self.assertEqual(self.run_for(world, 1.2), 2)

    def test_steps_without_end_do_not_keep_it_running_hot(self):
        world = Steps(steps=10_000)
        with mock.patch.object(programs, "AGAIN", 0.001), mock.patch.object(programs, "QUICK", 5):
            self.assertEqual(self.run_for(world, 1), 6)


class Steps:
    """A world that takes one step in each sweep, and one agent that ends and is never taken in."""

    def __init__(self, steps, ends_after=None):
        self.steps, self.at, self.swept = steps, 0, 0
        self.ends = ends_after and time.monotonic() + ends_after

    def sweep(self):
        self.swept += 1
        self.at = min(self.steps, self.at + 1)

    def standing(self):
        return self.at

    def ended(self):
        return {"a run"} if self.ends and time.monotonic() > self.ends else set()


class Buttons(Case):
    def test_an_answer_shows_at_once_can_be_taken_back_and_is_due_in_twenty_seconds(self):
        program = self.swept()
        program.do({"answer": "park", "key": "2"}, "phone")
        answer = program._world.pending()[0]
        self.assertEqual((answer.by, answer.due - answer.at), ("phone", timedelta(seconds=20)))
        self.assertEqual([k for k, _ in program.state()["queue"]["parked"]], ["2"])
        program.do({"undo": "2"}, "you")
        self.assertEqual(program.state()["queue"]["parked"], [])
        with self.assertRaisesRegex(ValueError, "already done"):
            program.do({"undo": "2"}, "you")

    def test_issues_are_started_from_the_page_and_taken_back(self):
        program = self.program()
        program.world().tickets["3"] = Ticket("3", "Count birds", GOAL, 1, created="2026-12-01", state="backlog")
        program.world().tickets["4"] = Ticket("4", "Fix search", "", 1, created="2026-12-01", state="backlog")
        program.sweep()
        self.assertEqual([(t["key"], bool(t["stop"])) for t in program.state()["open"]], [("3", False), ("4", True)])
        program.do({"ready": ["3"]}, "you")
        self.assertIn("3", [k for k, _ in program.state()["queue"]["ready"]])
        card = program.state()["questions"][0]
        self.assertEqual(card["head"], "You started 1 issue.")
        program.sweep()
        self.assertEqual(program._world.tickets["3"].state, "ready")
        program.do(card["buttons"][0]["do"], "you")
        program.sweep()
        self.assertEqual(program._world.tickets["3"].state, "backlog")
        self.assertEqual([t["key"] for t in program.state()["open"]], ["3", "4"])
        self.assertEqual([c["id"] for c in program.state()["questions"] if c["id"] == "begun"], [])

    def test_an_issue_with_work_in_it_is_not_taken_back_by_the_way(self):
        program = self.swept()
        program.sweep()
        self.assertTrue(program.view.units[0].run)
        with self.assertRaisesRegex(ValueError, "already worked on it"):
            program.do({"take": ["1"]}, "you")
        program.do({"throw": "1"}, "you")
        program.sweep()
        self.assertEqual(program._world.tickets["1"].state, "backlog")

    def test_only_what_the_page_shows_and_an_agent_can_do_is_started(self):
        program = self.program()
        program.world().tickets["4"] = Ticket("4", "Fix search", "", 1, created="2026-12-01", state="backlog")
        program.sweep()
        for action in ({"ready": ["4"]}, {"ready": ["99"]}, {"ready": "4"}, {"ready": []}, {"ready": [4]}, {"take": ["99"]},
                       {"throw": "99"}, {"throw": ["1"]}, {"ready": ["1"] * 51}):
            with self.assertRaises(ValueError, msg=action):
                program.do(action, "you")
        self.assertEqual(program._world.pending(), [])

    def test_the_list_of_merges_opened_on_the_phone_is_seen_on_the_mac_too_and_after_a_restart(self):
        program = self.swept()
        program.book.put("tickets", {"id": "1:1", "ticket": "1", "title": "t", "release": "", "lane": 1, "start": 1.0, "end": time.time() - 60,
                                     "result": "merged", "why": "", "fixes": 0, "lines": 3, "pr": 1, "first_pass": 1})
        self.assertEqual(program.state()["merged"]["new"], 1)
        program.do({"seen": "merged"}, "phone")
        self.assertEqual(program.state()["merged"]["new"], 0)
        self.assertGreater(places.load().merged_seen, time.time() - 30)
        self.assertEqual(program.state()["merged"]["cleared"], 0)  # it is still in the list
        program.do({"clear": "merged"}, "phone")
        self.assertGreater(program.state()["merged"]["cleared"], time.time() - 30)
        self.assertEqual(program.book.one("SELECT count(*) AS n FROM tickets")["n"], 1)

    def test_stop_all_pauses_at_once_and_the_next_sweep_stops_what_runs(self):
        program = self.swept()
        program.sweep()
        self.assertTrue(program._world.held_lanes())
        program.do({"stop_all": True}, "you")
        self.assertTrue(program.state()["paused"])
        program._world.broken = Offline("GitHub is not answering")  # it needs no answer from there
        program.sweep()
        self.assertEqual((program._world.held_lanes(), program.stop_agents), (set(), False))
        self.assertEqual({run.result for run in program._world.last_run.values()}, {"stopped: stopped by you"})

    def test_the_owner_can_say_that_a_merge_broke_something(self):
        program = self.swept()
        program.book.put("tickets", {"id": "1:1", "ticket": "1", "title": "t", "release": "", "lane": 1, "start": 1.0, "end": 2.0, "result": "merged", "why": "",
                                     "fixes": 0, "lines": 1, "pr": 1, "first_pass": 1})
        for yes in (True, False):
            program.do({"broke": "1", "is": yes}, "you")
            self.assertEqual(program.book.last_merges()["broke"], int(yes))

    def test_what_is_not_in_the_table_is_refused(self):
        program = self.swept()
        refused = [{}, {"run": "rm"}, {"answer": "merge", "key": "1"}, {"answer": "park", "key": "99"},
                   {"answer": "park", "key": "1", "more": 1}, {"pause": "yes"}, {"stop_all": False}, {"seen": "all"}, {"clear": "history"}, {"set": {"merged_seen": 1.0}}, {"set": {}}, {"set": {"lanes": "3"}},
                   {"set": {"lanes": 99}}, {"set": {"nothing": 1}}, {"fix": "format"}, {"rerun": "12"}, {"rerun": 12}, {"broke": "1", "is": True}, {"broke": "1"},
                   {"set": {"roles": {"writer": {"agent": "claude", "model": "--dangerous"}}}},
                   {"set": {"roles": {"writer": {"agent": "sh", "model": "opus"}}}}]
        for action in refused:
            with self.assertRaises(ValueError, msg=action):
                program.do(action, "you")
        self.assertEqual(program._world.pending(), [])
        self.assertEqual(places.load().lanes, 2)

    def test_a_change_is_sent_back_only_when_somebody_wrote_what_to_change(self):
        program = self.swept()
        program.view.belt.state["units"].setdefault("1", {})["ask"] = {"kind": "merge", "question": "Merge it?"}
        world, asked = program.world(), []
        world.unheard = lambda key, question: asked.append((key, question))
        with self.assertRaisesRegex(ValueError, "^Write a comment on the issue that says what to change. Then press Send back.$"):
            program.do({"answer": "start", "key": "1"}, "you")
        self.assertEqual((asked, world.pending()), ([("1", "Merge it?")], []))
        world.unheard = mock.Mock(side_effect=Offline("Linear is not answering"))
        program.do({"answer": "start", "key": "1"}, "you")
        self.assertEqual([a.word for a in world.pending()], ["start"])

    def test_refresh_reads_everything_again_and_answers_when_that_is_done(self):
        program = self.swept()
        thread = threading.Thread(target=program.clock)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(program.stop)
        time.sleep(0.4)
        world, ticks, began = program.world(), program.world().ticks, time.monotonic()
        program.do({"refresh": True}, "phone")
        self.assertLess(time.monotonic() - began, 3)
        self.assertEqual(world.looked, ticks)  # asked for before the sweep that answers it
        self.assertGreater(world.ticks, ticks)

    def test_refresh_does_not_hang_when_no_sweep_comes_and_does_not_say_that_it_read(self):
        program = self.swept()
        with mock.patch.object(programs, "LOOK", 0.2):
            program.do({"refresh": True}, "you")
        self.assertTrue(program.state()["late"])

    def test_while_a_long_look_goes_on_the_page_says_so_and_that_the_disk_is_back(self):
        program = self.swept()
        program.view.hold = {"kind": "lanes", "since": time.time() - 60, "until": None}  # as the look before it left it
        going, end = threading.Event(), threading.Event()
        with mock.patch.object(programs, "LOOK", 0.2), mock.patch.object(program, "sweep_once", lambda: (going.set(), end.wait(20))):
            sweep = threading.Thread(target=program.sweep)
            sweep.start()
            going.wait(5)
            program.do({"refresh": True}, "you")
            found = program.state()
            self.assertAlmostEqual(found["late"], time.time(), delta=5)  # since when, so the button does not say "Read again"
            self.assertNotIn("not connected", json.dumps(found["headline"]) + json.dumps(found["hold"]) + json.dumps(found["questions"]))
            self.assertEqual(found["questions"][0]["head"], "The disk with the lanes is back.")
            end.set()
            sweep.join(5)
        self.assertEqual(program.state()["late"], 0)

    def test_the_page_cannot_change_what_belongs_to_setup(self):
        program = self.swept()
        for name, value in [("token_command", "sh"), ("phone_login", "me@x"), ("port", 1), ("app", {}), ("repo", "a/b"),
                            ("tracker", "linear"), ("started", False), ("release_file", "/etc/hosts")]:
            with self.assertRaisesRegex(ValueError, "not changed from the page"):
                program.do({"set": {name: value}}, "you")
        self.assertEqual(places.load().repo, "larkspur/birdlist")

    def test_a_setting_is_saved_and_the_next_step_uses_it(self):
        program = self.swept()
        program.do({"set": {"lanes": 3, "roles": {"writer": {"agent": "claude", "model": "opus"}}}}, "you")
        self.assertEqual((places.load().lanes, program._world.settings.lanes, program.state()["limit"]), (3, 3, 3))
        program.do({"fix": "awake"}, "you")
        self.assertTrue(places.load().awake)
        program.do({"fix": "lanes"}, "you")
        self.assertEqual(places.load().lanes, 2)

    def test_the_color_and_text_size_picked_on_the_page_are_still_there_after_a_restart(self):
        program = self.swept()
        program.do({"set": {"color": "blue", "text_size": "xlarge"}}, "you")
        state = program.state()["settings"]
        self.assertEqual((state["color"], state["text_size"]), ("blue", "xlarge"))
        again = programs.Program(self.home, make_world=StandIn, outside=outside())
        self.addCleanup(again.book.db.close)
        self.assertEqual((again.settings.color, again.settings.text_size), ("blue", "xlarge"))
        for name, value in (("color", "red"), ("text_size", "huge")):
            with self.assertRaisesRegex(ValueError, f"{name} cannot be"):
                again.do({"set": {name: value}}, "you")
        self.assertEqual((places.load().color, places.load().text_size), ("blue", "xlarge"))

    def test_setup_is_refused_from_the_phone(self):
        with self.assertRaises(ValueError):
            self.swept().do({"setup": {"account": "separate"}}, "phone")

    def test_the_question_for_the_model_gives_back_checked_answers_and_counts_them(self):
        program = self.swept()
        with self.assertRaisesRegex(ValueError, "nothing to ask"):
            program.ask(24)
        asked = []

        def ask(role, system, text, timeout=600, transcript=None):
            asked.append(text)
            return {"answers": [{"head": "Name the files.", "text": "Half is searching."}, {"head": 1, "text": 2}]}
        program.outside.ask = ask
        program.book.add_tokens(time.time(), "c", "opus", "files", 0, 5_000_000, 0)
        self.assertEqual(program.ask(24)["answers"][0], {"head": "Name the files.", "text": "Half is searching."})
        self.assertIn("counts", asked[0])
        program.outside.ask = lambda *a, **k: {"wrong": []}
        with self.assertRaisesRegex(ValueError, "No answer came back"):
            program.ask(24)


class TheLoops(Case):
    def test_old_records_go_and_only_this_projects_chats_keep_their_titles(self):
        program, seen = self.program(keep_days=7), []
        def once(*_):
            program.stopping = True
        with mock.patch.object(programs.agent, "forget_old", lambda days, now: seen.append(days)), \
                mock.patch.object(program, "read_mac"), mock.patch.object(program, "read_folders"), mock.patch.object(program, "read_disks"), \
                mock.patch.object(programs.logs.ChatReader, "read", lambda reader: seen.append(reader.repo)), mock.patch.object(programs.time, "sleep", once):
            program.mac_loop()
            program.stopping = False
            program.chats_loop()
        self.assertEqual(seen, [7, "larkspur/birdlist"])


    def test_when_an_update_took_away_its_files_it_ends_so_that_macos_starts_the_new_version(self):
        program = self.program()
        program.watch_itself()
        self.assertFalse(program.stopping)
        with mock.patch.object(programs.agent, "HERE", self.home / "0.2.9/pushboat"):
            program.watch_itself()
        self.assertTrue(program.stopping)


class Connections(Case):
    def test_signed_out_of_github_it_opens_the_setup_that_signs_in(self):
        program = self.program()
        program.guide.login = lambda: ""
        row = program.connections()[0]
        self.assertEqual((row["w"], row["fix"], row["do"]), ("Signed out", "Open setup", {"go": "setup"}))
        program.guide.login = lambda: "larkspur"
        self.assertNotIn("fix", program.connections()[0])

    def test_it_says_who_else_can_read_the_page_and_when_not_to_turn_on_the_phone(self):
        for more in ({"phone": False}, {"phone": True}, {"sandbox": "hidden"}, {"sandbox": "off"}, {"sandbox": "off", "account": "separate"}):
            program = self.program(**more)
            program.guide.tailscale = lambda: {"name": "mini.tail0000.ts.net", "login": "larkspur"}
            said = {row["head"]: row["text"] for row in program.connections()}
            self.assertIn("Do not turn this on if other people have an account on this Mac.", said["Your phone"])
            self.assertIn("Everyone with an account on this Mac can read this page.", said["Mac account"], more)


class ThisMac(Case):
    def test_disks_say_what_lanes_and_builds_take_and_old_lanes_can_be_cleaned(self):
        program = self.program()
        old = lanes.folder(1)
        (old / "node_modules").mkdir(parents=True)
        (old / "node_modules/big").write_bytes(b"x" * 1_000_000)
        total, built = programs.split_size(old)
        self.assertGreaterEqual(built, 1_000_000)
        self.assertGreaterEqual(total, built)
        program.read_folders()
        program.read_disks()
        self.assertGreater(program.old_lanes_gb, 0)
        self.assertEqual(sum(d["lanes"] for d in program.disks), 1)
        program.do({"fix": "clean"}, "you")
        self.assertFalse(old.exists())

    def test_sleep_during_a_run_is_counted(self):
        program = self.program()
        program._world = mock.Mock(live=lambda: {"1": None})
        start = datetime.now().astimezone()
        program.awake(start)
        program.awake(start + timedelta(minutes=30))
        self.assertEqual(round(program.slept_minutes((start + timedelta(minutes=30)).timestamp())), 30)


class WithTheRealWorld(unittest.TestCase):
    """The program over the real world, with git in a temporary folder, the in-memory GitHub and a fake agent."""

    def test_a_ticket_goes_from_ready_to_merged_and_the_page_shows_it(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        scene = Scene(folder.name)
        self.addCleanup(scene.close)
        scene.now = datetime.now().astimezone()
        scene.hub.time = scene.now
        key = scene.ticket(write=["commit"])
        places.save(scene.settings.change(started=True))
        made = []

        def world(settings, history):
            made.append(history)
            return scene.world
        program = programs.Program(places.home(), make_world=world, outside=outside())
        self.addCleanup(program.book.db.close)
        for _ in range(60):
            program.sweep()
            scene.settle()
            if scene.done(key):
                break
            scene.now = datetime.now().astimezone() + timedelta(minutes=3)  # past what the world keeps of a reading
        self.assertTrue(scene.done(key), scene.log())
        program.sweep()
        state = program.state()
        self.assertEqual((state["running"], state["hold"]), (0, None))
        self.assertIn(("yes", "The check command"), [(r["k"], r["head"]) for r in state["health"]])

    def test_on_the_real_clock_a_quick_ticket_is_merged_before_one_wait_is_over(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        scene = Scene(folder.name)
        self.addCleanup(scene.close)
        scene.world.current = lambda: datetime.now().astimezone()
        scene.hub.time = datetime.now().astimezone()
        key = scene.ticket(write=["commit"])
        places.save(scene.settings.change(started=True))
        program = programs.Program(places.home(), make_world=lambda settings, history: scene.world, outside=outside())
        self.addCleanup(program.book.db.close)
        thread, began = threading.Thread(target=program.clock), time.monotonic()
        thread.start()
        self.addCleanup(thread.join)  # before the folder goes, however long a step takes on a busy Mac
        while not scene.done(key) and time.monotonic() - began < programs.EVERY:
            time.sleep(0.1)
        program.stop()
        thread.join()
        self.assertTrue(scene.done(key), scene.log())


SERVE = """
import sys
from pushboat import program
from tests.test_program import StandIn, outside
try:
    program.Program(sys.argv[1], make_world=StandIn, outside=outside()).run()
except program.AlreadyRunning as e:
    print(e)
    sys.exit(3)
"""


class TheProcess(Case):
    def test_it_serves_takes_a_press_refuses_a_second_copy_and_stops_when_told(self):
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        places.save(Settings(repo="larkspur/birdlist", started=True, port=port, notify=False))
        env = {**os.environ, "HOME": str(self.home.parent)}
        env.pop("PUSHBOAT_LANE", None)
        line = [sys.executable, "-c", SERVE, str(self.home)]
        first = subprocess.Popen(line, cwd=Path(__file__).resolve().parent.parent, env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True)
        self.addCleanup(first.kill)
        self.addCleanup(first.stderr.close)
        self.addCleanup(first.stdout.close)

        def call(method, path, body=None, headers={}):
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            try:
                connection.request(method, path, body, headers)
                answer = connection.getresponse()
                return answer.status, answer.read()
            finally:
                connection.close()
        deadline = time.monotonic() + 20
        while True:
            try:
                state = json.loads(call("GET", "/api/state")[1])
                if state["tickets"]:
                    break
            except OSError:
                pass
            self.assertLess(time.monotonic(), deadline, "it did not start")
            time.sleep(0.1)
        second = subprocess.run(line, cwd=Path(__file__).resolve().parent.parent, env=env, capture_output=True, text=True,
                                timeout=30)
        self.assertEqual((second.returncode, second.stdout.strip()), (3, "Pushboat is already running."))
        headers = {"X-Pushboat": "1", "Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"}
        status, body = call("POST", "/api/do", json.dumps({"pause": True}), headers)
        self.assertEqual((status, json.loads(body)["paused"]), (200, True), body)
        first.send_signal(signal.SIGTERM)
        self.assertEqual(first.wait(timeout=15), 0, first.stderr.read())


if __name__ == "__main__":
    unittest.main()
