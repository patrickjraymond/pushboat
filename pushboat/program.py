"""The one process: it sweeps on one thread, reads this Mac and the chats on two more, and serves the page.

The page is given the last finished snapshot and never waits for a sweep."""
from __future__ import annotations

import copy
import fcntl
import json
import logging
import os
import re
import signal
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median

from pushboat import NAME, VERSION, agent, health, job, lanes, logs, mac, newer, notify, peer, release, usage
from pushboat import settings as places
from pushboat.belt import Belt
from pushboat.shapes import GAP
from pushboat.history import History
from pushboat.page import server
from pushboat.page import state as page
from pushboat.settings import Rules
from pushboat.setup import Outside, Setup
from pushboat.shapes import ANSWERS, Answer, Offline, SignedOut
from pushboat.ticket import not_ready

EVERY = 30  # seconds between sweeps, when nothing happens
FIRST = 10  # between two sweeps while a new install waits for its first issue with its page open
LOOK = 15  # seconds the page's refresh waits for the next sweep to end
AGAIN, QUICK = 1, 20  # seconds to the next one after a step was taken, and how many such may follow one another
DUE = timedelta(seconds=20)  # until an answer is acted on, so it can be taken back
AT_ONCE = 50  # the most issues one press starts or takes back
MAC_EVERY, DISKS_EVERY, FOLDERS_EVERY, BUILDS_EVERY = 10, 60, 600, 120
REPOSITORY_EVERY = 86400
HUNG = 30 * 60  # seconds that one sweep may take
CHATS_OPEN, CHATS_CLOSED = 60, 600
OPEN_FOR = 60  # the page counts as open this long after it last asked
# What the page may change. The rest is set up on this Mac, or in the settings file.
PAGE_MAY_SET = ("color", "look", "text_size", "awake", "notify", "updates", "lanes", "lanes_enough", "checks", "limit_minutes", "goal_minutes",
                "keep_days", "line_up", "merge", "roles", "became_public", "sandbox_chosen", "closed_again")
BUILT = ("node_modules", "build", "dist", "target", ".build", "DerivedData", ".next", "__pycache__", ".gradle", "Pods")
MODELS = {"Claude Code": ["Opus", "Sonnet", "Haiku"]}
ASK_SYSTEM = ("You are given counts of where a person's tokens went with coding agents. Answer with JSON only, in this "
              'shape: {"answers": [{"head": "the change, a few words", "text": "two or three plain sentences"}]}. '
              "Three answers at most. Use only the numbers given.")
NOT_DONE = "That is not something the page does."
READERS = "Everyone with an account on this Mac can read this page."


class AlreadyRunning(Exception):
    pass


def only_one(home):
    """The lock that says this is the only copy. It holds until the process ends, however it ends."""
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = open(home / "program.lock", "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        raise AlreadyRunning(f"{NAME} is already running.") from None
    lock.truncate(0)
    lock.write(str(os.getpid()))
    lock.flush()
    return lock


def real_world(settings, history):
    from pushboat import real
    lanes.adopt()
    world = real.RealWorld(settings, history)
    world.aside = True
    return world


def lost_head(why):
    """What the owner does about a sign-in that is gone. Linear's is a key, which goes into the page."""
    return "Connect Linear with a key" if "Linear" in str(why) else "Sign in again on this Mac"


class Program:
    def __init__(self, home, *, make_world=real_world, outside=None):
        self.home = Path(home)
        os.environ["PUSHBOAT_HOME"] = str(self.home)  # lanes, logs and agents all look here
        self.home.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.settings = places.load()
        if self.settings.repo:
            lanes.adopt()  # before the history makes the project's folder
        self.book = History(self.home / "history.db", places.project() if self.settings.repo else None)
        self.lock = threading.RLock()  # around what the sweep changes and the page reads
        self.sweeping = threading.Lock()  # held by a sweep, and by a change of project
        self.make_world, self._world = make_world, None
        self.outside = outside or Outside()
        self.guide = Setup(self, self.outside)
        self.newest = newer.Newest(self.home, self.outside.recipe)
        self.stopping = self.soon = False
        self.stop_agents = False  # the owner pressed Stop all, and the next sweep does it
        self.begun = self.done = 0  # sweeps
        self.look_began = self.late = 0.0  # when the last one began, and the same when a refresh did not see its end
        self.begun_at = None  # {"keys", "at"}: the issues started from the page last
        self.heard = set()  # the finished agents and checks the clock already woke for
        self.asked_at = 0.0  # when the page last asked
        self.signed_out = ""
        self.awake_hold, self.slept = None, None
        self.facts = health.Facts()
        self.builds, self.builds_at, self.public_at = [], 0.0, 0.0
        self.mac_read, self.disks, self.lanes_gb, self.old_lanes_gb, self.tokens_at = {}, [], (0, 0), 0.0, 0.0
        self.machine = None  # cores, memory, fan: they do not change
        self.view = self.empty_view()

    # ---- the world
    def world(self):
        with self.lock:
            if not self._world:
                self._world = self.make_world(self.settings, self.book)
            return self._world

    def may_move(self):
        """Another repository, tracker or disk only when nothing runs on this one."""
        running = bool(self._world and self._world.live())
        # a held lane counts too, also before the first sweep. With its disk away, one that was stopped waits for it
        if running or lanes.holders() and not (self._world and places.lanes_away()):
            raise ValueError("Stop the running issues first.")
        with self.lock:
            self._world = None

    @contextmanager
    def between_sweeps(self):
        """While no sweep is under way: one that read a project must not write into the folder of the next."""
        if not self.sweeping.acquire(timeout=LOOK):
            raise ValueError(f"{NAME} is busy. Try again in a minute.")
        try:
            yield
        finally:
            self.sweeping.release()

    def change(self, **new):
        """Saves these settings; the next step and the page use them. Raises ValueError in words for the page."""
        with self.lock:
            self.settings = self.settings.change(**new)
            places.save(self.settings)
            if "repo" in new:
                self.tokens_at = 0.0  # its chats are counted at once
                self.book.use(places.project())
            if self._world:
                self._world.settings = self.settings
            # nothing of the last project stays on the page: a press there would reach the same number in this one
            self.view = self.empty_view() if "repo" in new else replace(self.view, settings=self.settings)
            self.soon = True

    def move_lanes(self, disk):
        """Puts the lanes on this disk. The old folders are left as they are."""
        if disk == places.lanes_disk():
            return
        folder = lanes.folder_on(disk)
        self.may_move()
        self.change(lanes_folder=folder)
        self.lanes_gb, self.old_lanes_gb = (0, 0), 0.0
        self.tried(self.read_disks)

    # ---- the snapshot
    def empty_view(self):
        now = time.time()
        return page.View(now=now, tz=offset(), settings=self.settings, belt=Belt(self.home, None, moment(now), places.project()),
                         history=self.book, paused=(self.home / "HOLD").exists())  # known before the first look at GitHub

    def publish(self, now=None):
        """Makes what the page is given from what is known right now. Called on the sweep's thread."""
        now = now or moment(time.time())
        world = self._world
        view = self.empty_view()
        if world:
            view.units, view.live = copy.deepcopy(world.last_units), copy.deepcopy(world.live())
            view.tickets, view.releases = list(world.open_tickets()), list(world.release_lists())
            view.rules = world.rules or Rules()
            view.hold = world.hold(now)
            view.ages = [[name, at] for name, at in world.read_at().items()]
        if self.tokens_at:
            view.ages.append(["Tokens", self.tokens_at])
        self.describe(view, world)
        with self.lock:
            view.settings = self.settings
            if world:
                view.answers, view.paused = list(world.pending()), world.paused()
            view.begun = self.begun_at
            self.view = view

    def describe(self, view, world):
        """This Mac, the checkup, the agents and the connections."""
        if not self.machine:
            self.machine = {"cores": mac.cores(), "memory": mac.memory_size() or 0, "fan": bool(mac.has_fan())}
        free = lanes.free()
        view.enough = mac.enough(self.machine["cores"], self.machine["memory"], 1000 if free is None else free)
        view.lane_disk = {"value": places.lanes_disk(), "choices": lanes.disk_choices(self.disks)}
        read = self.mac_read
        view.mac = {**self.machine, "each": read.get("each", []), "load": round(os.getloadavg()[0] / self.machine["cores"], 1),
                    "pressure": read.get("pressure", "fine"), "now": read.get("now")}
        view.disks = [{**{k: v for k, v in d.items() if k != "lanes"}, "floor": self.settings.disk_floor_gb}
                      for d in self.disks]
        view.builds = self.builds
        view.fresh = not (view.units or view.live or self.book.one("SELECT 1 AS n FROM runs LIMIT 1"))
        if not self.settings.started:
            return
        self.facts = self.gather(view, world, free)
        view.health = health.checkup(self.facts)
        view.agents = self.agents()
        view.roles = {"agents": list(MODELS), "models": MODELS}
        view.connections = self.connections()

    def gather(self, view, world, free):
        settings, guide, now = self.settings, self.guide, view.now
        hold = view.hold or {}
        lost = self.signed_out
        claude = guide.claude()
        on = view.belt.goes_on(view.units)
        stopped = [why for u, why in view.belt.queue(view.units)[1] if u.key not in on]
        ready = [u for u in view.units if u.new and not u.running]
        whys = set(stopped)
        checks = self.book.all("SELECT end - start AS n FROM spans WHERE kind = 'c' AND start >= ? AND end IS NOT NULL",
                               now - 7 * 86400)
        passed = self.book.one("SELECT max(c.end) AS at FROM spans c WHERE c.kind = 'c' AND EXISTS (SELECT 1 FROM spans r "
                               "WHERE r.ticket = c.ticket AND r.kind = 'r' AND r.start >= c.end)")
        big = self.book.all("SELECT DISTINCT ticket FROM tickets WHERE end >= ? AND (why LIKE '%over its time%' OR "
                            "why LIKE '%handoffs%')", now - 7 * 86400)
        tail = guide.tailscale()
        identity = guide.identity()
        github = ("signed out" if lost and "Linear" not in lost and "Claude" not in lost
                  else "silent" if hold.get("kind") == "offline" else "ok" if guide.login() else "")
        linear = "signed out" if "Linear" in lost else "silent" if github == "silent" else "ok"
        return health.Facts(
            **health.from_history(self.book, now), troubles=tuple(self.tried(world.troubles) or ()) if hasattr(world, "troubles") else (),
            lanes=settings.lanes, running=len(view.live),
            enough=view.enough["lanes"], memory_gb=self.machine["memory"], disk_free_gb=free,
            disk_floor_gb=settings.disk_floor_gb, old_lanes_gb=self.old_lanes_gb, awake=settings.awake,
            lanes_disk_away=places.lanes_disk() if places.lanes_away() else "",
            slept_minutes=self.slept_minutes(now), lanes_folder=str(places.lanes_home()),
            ready=len(stopped) if not ready and len(whys) == 1 else 0, idle_reason=next(iter(whys)) if len(whys) == 1 else "",
            big=tuple(r["ticket"] for r in big),
            github=github, github_user=guide.login(), github_wide=settings.sandbox != "hidden" and guide.wide(), tracker=settings.tracker, linear=linear,
            github_silent_minutes=(now - hold["since"]) / 60 if github == "silent" else 0,
            claude="signed out" if claude is False or "Claude" in lost else "ok" if claude else "",
            github_checks=bool(world and self.tried(world.host.has_checks)),
            # the rules are read along with GitHub, so before that nothing is known about them
            check_command=world.rules.check if world and world.rules and any(n == "GitHub" for n, _ in view.ages) else None,
            check_minutes=median([r["n"] for r in checks]) / 60 if checks else 0, check_passed_at=passed["at"] or 0,
            phone=settings.phone, tailscale=None if tail is None else bool(tail), phone_login=settings.phone_login,
            identity="ok" if identity == "ok" else "missing", identity_name=settings.app.get("slug", ""))

    def tried(self, take):
        try:
            return take()
        except Exception as e:
            logging.warning("a reading failed: %s", one_line(e))

    def agents(self):
        signed, own = self.guide.claude(), "" if self.settings.sandbox == "off" else self.guide.token()
        if signed and own == "missing":
            row = ("no", "Needs you", "Agents need a token of their own, and nothing starts without it.")
        elif signed and own == "saved":
            row = ("yes", "Proven", "Agents use a token of their own. It is in the Keychain of this Mac.")
        elif signed:
            row = ("yes", "Proven", "Signed in through Claude Code itself.")
        else:
            row = (("mu", "Not installed", "Install it and sign in to it.") if signed is None
                   else ("no", "Signed out", "Run claude in Terminal and sign in."))
        return [{"k": row[0], "w": row[1], "head": "Claude Code", "text": row[2]}]

    def connections(self):
        settings, guide = self.settings, self.guide

        def line(k, word, head, text, **more):
            return {"k": k, "w": word, "head": head, "text": text, **more}
        who, slug, tail = guide.login(), settings.app.get("slug"), guide.tailscale()
        said = f"You are {who}." if who else "Not signed in. The first step of setup has a button for it."
        if slug:
            said += f" The agents’ work is opened as {slug}, on this one repository."
        alone = "Do not turn this on if other people have an account on this Mac. They could then press the buttons here."
        phone = (line("yes", "On", "Your phone", f"Tailscale shares this page with your own devices. {alone}", phone=True) if settings.phone
                 else line("mu", "Off", "Your phone", f"Tailscale can share this page with your own devices. {alone}", phone=False) if tail and tail.get("login")
                 else line("mu", "Off", "Your phone", "Install Tailscale on this Mac and on your phone, and sign in to both first."))
        return [
            line("yes" if who else "no", "Connected" if who else "Signed out", "GitHub", said, **({} if who else {"fix": "Open setup", "do": {"go": "setup"}})), phone,
            line("yes", "Files hidden", "Mac account", f"The agents see only their copy of the project and the tools on this Mac. {READERS}")
            if settings.sandbox == "hidden" else
            line("yes", "Separate", "Mac account",
                 f"The agents cannot reach your personal files. They can reach the sign-ins Pushboat uses there. {READERS}")
            if settings.account == "separate" else
            line("yes", "Your own", "Mac account",
                 f"The agents can read what you can read there. A separate account keeps your personal files out of reach. {READERS}")]

    # ---- what the page asks
    def state(self):
        self.asked_at = time.time()
        view = replace(self.view, now=time.time(), newest=self.newest.known())
        back = bool(view.hold) and view.hold["kind"] == "lanes" and not places.lanes_away()  # and no look has ended since
        found = page.state(replace(view, hold=None) if back else view)
        found["late"] = self.late
        if back:
            found["questions"].insert(0, page.note_card("lanes", "The disk with the lanes is back.",
                                                        "Pushboat saves what was cut off and gets the lanes ready. This can take a few minutes."))
        if self.signed_out:
            card = {"id": "signed-out", "key": "", "head": f"{lost_head(self.signed_out)}.",
                    "text": f"{self.signed_out}. Work carries on by itself once you have.", "said": "", "undo": None, "details": [],
                    "buttons": [{"t": "Open Settings", "do": {"go": "settings", "tab": "issues"}, "main": True}] if "Linear" in self.signed_out else []}
            asks = 1 + sum(bool(c["key"]) and not c["said"] for c in found["questions"])
            found["questions"].insert(0, card)
            found["headline"] = page.headline(asks, view.paused, "", found["running"], view.settings.lanes,
                                              len(found["queue"]["ready"]), len(found["queue"]["waiting"]), found["merging"])
        return found

    def history(self, days):
        return page.past(replace(self.view, now=time.time()), days)

    def usage(self, hours):
        return usage.usage(self.book, self.settings, time.time(), hours)

    def spreadsheet(self):
        return self.book.as_spreadsheet()

    def setup(self):
        return self.guide.state()

    def identity_back(self, code, state):
        self.guide.identity_back(code, state)

    def peer(self, client_port, server_port, remote):
        world = self._world
        return peer.refusal(client_port, server_port, remote, world.is_ours if world else lambda pid: False)

    def ask(self, hours):
        """Sends the Usage view's counts to the model, with no tools."""
        lines = self.usage(hours)["reread"]["question"]
        if not lines:
            raise ValueError("There is nothing to ask about yet.")
        role, began = self.settings.role("investigation"), time.time()
        transcript = self.home / "asks" / f"{began:.0f}.jsonl"
        try:
            got = self.outside.ask(role, ASK_SYSTEM, "\n".join(lines), transcript=transcript)
            answers = [{"head": str(a["head"])[:200], "text": str(a["text"])[:1000]} for a in got["answers"][:3]]
        except SignedOut:
            raise ValueError("Claude Code is not signed in on this Mac.") from None
        except agent.LimitReached:
            raise ValueError("Claude’s limit is reached. Ask again after it resets.") from None
        except (agent.AskFailed, OSError, KeyError, TypeError):
            raise ValueError("No answer came back. Try again.") from None
        finally:
            self.count(transcript, role, began)
        return {"answers": answers}

    def count(self, transcript, role, began):
        if not transcript.exists():
            return
        used, now = logs.read_run(transcript.read_text(errors="replace").splitlines()), time.time()
        logs.add_run_tokens(self.book, now, "o", used)
        self.book.put("runs", (f"ask-{began:.3f}", "", "ask", role["agent"], role["model"], began, now, used.fresh,
                               used.reread, used.written, used.peak, used.steps, "first", "", json.dumps(used.sources)))

    # ---- what the page presses
    def do(self, action, who):
        """One of the actions in docs/design.md. Every value is checked; anything else is refused."""
        names = set(action)
        if names == {"answer", "key"}:
            self.press(action["answer"], action["key"], who)
        elif names == {"undo"}:
            self.undo(action["undo"])
        elif names == {"ready"}:
            self.mark("ready", action["ready"], who)
        elif names == {"take"}:
            self.mark("take", action["take"], who)
        elif names == {"throw"}:
            self.mark("throw", [action["throw"]], who)
        elif names == {"pause"} and type(action["pause"]) is bool:
            self.running_world().set_pause(action["pause"])
            with self.lock:
                self.view = replace(self.view, paused=action["pause"])
                self.soon = True
        elif names == {"stop_all"} and action["stop_all"] is True:
            self.running_world().set_pause(True)
            with self.lock:
                self.view = replace(self.view, paused=True)
                self.stop_agents = self.soon = True
        elif names == {"seen"} and action["seen"] == "merged":
            self.change(merged_seen=time.time())
        elif names == {"clear"} and action["clear"] == "merged":
            now = time.time()
            self.change(merged_seen=now, merged_cleared=now)
        elif names == {"set"}:
            self.set(action["set"])
        elif names == {"fix"} and action["fix"] in ("clean", "awake", "lanes"):
            self.fix(action["fix"])
        elif names == {"refresh"} and action["refresh"] is True:
            self.refresh()
        elif action == {"newest": "look"}:
            self.newest.look(time.time())
            self.newest.news()  # the page says it, so no notification comes
        elif names == {"later"} and action["later"] == self.newest.known()["version"] != "":
            self.newest.keep(hidden=action["later"])
        elif names == {"broke", "is"} and isinstance(action["broke"], str) and type(action["is"]) is bool:
            self.broke(action["broke"], action["is"])
        elif names == {"rerun"} and isinstance(action["rerun"], str):
            self.rerun(action["rerun"])
        elif names == {"setup"} and who == "you":
            self.guide.act(action["setup"])
        else:
            raise ValueError(NOT_DONE)

    def running_world(self):
        if not self.settings.started:
            raise ValueError("Finish setup first.")
        return self.world()

    def press(self, word, key, who):
        if word not in ANSWERS or not isinstance(key, str):
            raise ValueError(NOT_DONE)
        world, view = self.running_world(), self.view
        if key not in {u.key for u in view.units} | set(view.live) | {t.key for t in view.tickets}:
            raise ValueError("That issue is not one the page shows.")
        ask = view.belt and view.belt.state["units"].get(key, {}).get("ask") or {}
        if word == "start" and ask.get("kind") == "merge" and not self.says_what(world, key, ask["question"]):
            raise ValueError("Write a comment on the issue that says what to change. Then press Send back.")
        now = moment(time.time())
        with self.lock:
            world.put_answer(Answer(key, word, by=who, at=now, due=now + DUE))
            self.view = replace(self.view, answers=list(world.pending()))

    @staticmethod
    def says_what(world, key, question):
        """Whether the owner wrote what to change. When nobody can look now, the agent will."""
        try:
            return world.unheard(key, question)
        except (Offline, SignedOut):
            return True

    def mark(self, word, keys, who):
        """The ready mark, put on or taken off for one issue or many. It goes at once: starting is undone by taking back."""
        world, view = self.running_world(), self.view
        if not isinstance(keys, list) or not 0 < len(keys) <= AT_ONCE or not all(isinstance(k, str) for k in keys):
            raise ValueError(NOT_DONE)
        taken, open_ = {u.key for u in view.units} | set(view.live), {t.key: t for t in world.open_tickets()}
        if any(k not in (open_ if word == "ready" else taken) for k in keys):
            raise ValueError("That issue is not one the page shows.")
        worked = {u.key for u in view.units if u.run} | set(view.live)
        undone = set(self.begun_at["keys"]) if self.begun_at and time.time() - self.begun_at["at"] < 3 * page.UNDO_FOR else set()
        if word == "take" and worked & set(keys) - undone:
            raise ValueError("An agent already worked on it. Throw its work away instead, or leave it.")
        if word == "ready" and any(not_ready(open_[k], self.settings) for k in keys):
            raise ValueError("One of them is not ready for an agent. The list says why.")
        now = moment(time.time())
        with self.lock:
            for key in dict.fromkeys(keys):
                world.put_answer(Answer(key, word, by=who, at=now, due=now))
            begun = {"keys": list(dict.fromkeys(keys)), "at": now.timestamp()} if word == "ready" else None
            self.begun_at = begun
            self.view = replace(self.view, answers=list(world.pending()), begun=begun)
            self.soon = True

    def undo(self, key):
        world = self.running_world()
        with self.lock:
            if not isinstance(key, str) or key not in {a.key for a in world.pending()} or not world.take_back(key):
                raise ValueError("That was already done.")
            self.view = replace(self.view, answers=list(world.pending()))

    def set(self, values):
        if not isinstance(values, dict) or not values:
            raise ValueError(NOT_DONE)
        values = dict(values)
        disk = values.pop("lanes_disk", None)  # a disk's name, never a folder
        if refused := [name for name in values if name not in PAGE_MAY_SET]:
            raise ValueError(f"{refused[0]} is not changed from the page.")
        if "roles" in values:
            checked_roles(values["roles"])
        if disk is not None:
            if not isinstance(disk, str):
                raise ValueError(NOT_DONE)
            self.move_lanes(disk)
        if values:
            self.change(**values)

    def fix(self, name):
        if name == "clean":
            lanes.clean_up()
            self.old_lanes_gb = 0.0
        elif name == "awake":
            self.change(awake=True)
        else:
            self.change(lanes=health.lanes_to_use(replace(self.facts, lanes=self.settings.lanes)))

    def refresh(self):
        """Reads GitHub and the tickets again now. The page's answer comes when they are read, or says it as it stands."""
        world = self.running_world()
        wanted, until = self.begun + 1, time.monotonic() + LOOK  # a sweep under way may have read them already
        world.look_again()
        self.soon = True
        self.tried(self.read_disks)
        while self.done < wanted and time.monotonic() < until and not self.stopping:
            time.sleep(0.05)
        self.late = 0.0 if self.done >= wanted else self.look_began or time.time()

    def broke(self, key, yes):
        """The owner's word on a merge: it broke something, or it did not after all."""
        if not self.book.one("SELECT 1 FROM tickets WHERE ticket = ? AND result = 'merged'", key):
            raise ValueError("Only an issue that is merged can have broken something.")
        self.book.broke(key, time.time() if yes else 0)
        self.soon = True

    def rerun(self, run_id):
        world = self.running_world()
        try:
            release.rerun(self.builds, run_id, world.host)
        except (Offline, SignedOut) as e:
            raise ValueError(str(e)) from None
        except ValueError:
            raise
        except Exception as e:
            raise ValueError(f"It did not start: {one_line(e)}") from None
        self.builds_at, self.soon = 0.0, True

    # ---- the sweep
    def sweep(self):
        """One sweep, then the snapshot. Whatever goes wrong is one line in the log and the next sweep still comes."""
        self.begun += 1
        self.look_began = time.time()
        try:
            with self.sweeping:
                self.sweep_once()
        finally:
            self.done, self.late = self.begun, 0.0

    def sweep_once(self):
        if not self.settings.started:
            return
        now = moment(time.time())
        try:
            world = self.world()
            if self.stop_agents:  # before anything that waits for GitHub
                Belt(self.home, world, now, places.project()).stop_all()
                self.stop_agents = False
            if world.online() and (world.went_public or time.time() - self.public_at >= REPOSITORY_EVERY):
                self.tried(lambda: self.look_at_repository(world.host))
            if self.first_look():
                world.look_again()
            try:
                world.tick(now)
            except Offline:
                pass  # the belt finds the same and holds
            Belt(self.home, world, now, places.project()).sweep()
            world.keep_copy(now)
            self.signed_out = ""
        except SignedOut as e:
            self.sign_in_lost(str(e))
        except Exception as e:
            logging.error("the sweep failed: %s", one_line(e), exc_info=not isinstance(e, Offline))
        try:
            self.read_builds()
            self.awake(now)
            self.publish(now)
        except Exception as e:
            logging.error("the page could not be brought up to date: %s", one_line(e), exc_info=True)

    def look_at_repository(self, host):
        """It can be made public on GitHub at any time. Then anyone can open an issue, so a merge asks again."""
        public, self.public_at = host.is_public(), time.time()
        self._world.went_public = False
        if public != self.settings.public:
            merge = "ask" if public and self.settings.merge == "auto" else self.settings.merge
            self.change(public=public, became_public=public, merge=merge, **(self.settings.start_closed() if public else {}))

    def sign_in_lost(self, why):
        if not self.signed_out:
            logging.error("signed out: %s", one_line(why))
            if self.settings.notify:
                notify.send(lost_head(why), one_line(why))
        self.signed_out = one_line(why).rstrip(".")

    def read_builds(self):
        if self._world and time.time() - self.builds_at >= BUILDS_EVERY:
            self.builds_at = time.time()
            found = self.tried(lambda: release.builds(self.settings, self._world.host))
            self.builds = self.builds if found is None else found

    def awake(self, now):
        """Holds this Mac awake while a lane runs, and keeps count of the sleep that came during one."""
        running = bool(self._world and self._world.live())
        self.awake_hold = self.tried(lambda: job.keep_awake(self.awake_hold, running and self.settings.awake))
        at = now.timestamp()
        path = self.home / "slept.json"
        kept = json.loads(path.read_text()) if path.exists() else {"since": at, "sleeps": []}
        if self.slept and self.slept[1] and at - self.slept[0] > GAP.total_seconds():
            kept["sleeps"] = [s for s in kept["sleeps"] if at - s[0] < 86400] + [[at, (at - self.slept[0]) / 60]]
        if not path.exists() or self.slept and self.slept[1]:
            places.write_private(path, json.dumps(kept))
        self.slept = (at, running)

    def slept_minutes(self, now):
        """Asleep during a run in the last day, or None while less than a day is known and there was none."""
        path = self.home / "slept.json"
        if not path.exists():
            return None
        kept = json.loads(path.read_text())
        minutes = sum(m for at, m in kept["sleeps"] if now - at < 86400)
        return minutes if minutes or now - kept["since"] >= 86400 else None

    # ---- this Mac and the chats
    def read_mac(self, sampler):
        world = self._world
        at = time.time()
        sample = sampler.take(at, world.trees() if world else {})
        if sample:
            self.book.put_sample(sample)
        part = sampler.sample()
        now = part and [part.at, part.cpu_lanes, part.cpu_checks, part.cpu_other, part.mem_lanes, part.mem_checks,
                        part.mem_other, part.heat, part.who]
        self.mac_read = {**sampler.latest, "now": now}

    def read_folders(self):
        """What the lanes take. Every file is looked at, so this is done less often than the free space."""
        held = lanes.holders()
        sizes = {n: split_size(lanes.folder(n)) for n in lanes.numbered()}
        total = sum(all_ for all_, _ in sizes.values()) / mac.GB
        built = sum(built for _, built in sizes.values()) / mac.GB
        self.old_lanes_gb = sum(all_ for n, (all_, _) in sizes.items() if n not in held) / mac.GB
        self.lanes_gb = round(total - built), round(built)

    def read_disks(self):
        disks = lanes.connected_disks()
        mine = lanes.disk_of(disks)
        for disk in disks:
            used = disk["total"] - disk["free"]
            parts = self.lanes_gb if disk is mine else (0, 0)
            disk.update(parts=[*parts, max(0, used - sum(parts))], lanes=disk is mine)
        self.disks = disks

    def mac_loop(self):
        sampler, disks_at, folders_at = mac.Sampler(), 0.0, 0.0
        while not self.stopping:
            if places.lanes_away():  # it can be back before the next sweep
                self.tried(lambda: lanes.note_away(time.time()))
            self.tried(lambda: self.read_mac(sampler))
            self.watch_itself()
            if time.time() - folders_at >= FOLDERS_EVERY:
                folders_at, disks_at = time.time(), 0.0
                self.tried(self.read_folders)
                self.tried(lambda: agent.forget_old(self.settings.keep_days, time.time()))
            if time.time() - disks_at >= DISKS_EVERY:
                disks_at = time.time()
                self.tried(self.read_disks)
            time.sleep(MAC_EVERY)

    def watch_itself(self):
        """A sweep that hangs stops every issue, and nothing else would notice. macOS starts the program again when it ends, and the
        agents carry on meanwhile. The same when an update took away the files of the version that runs, because no agent works without them."""
        if not (agent.HERE / "program.py").exists() and not self.stopping:
            logging.warning("the files of this version are gone, so the program ends and macOS starts the one that is there now")
            self.stop()
        if self.begun > self.done and time.time() - self.look_began >= HUNG and not self.stopping:
            logging.error("one sweep took %s minutes, so the program ends and macOS starts it again", HUNG // 60)
            notify.send(f"{NAME} was stuck and starts again", "Agents that work now carry on. Nothing is lost.")
            os._exit(1)

    def look_for_newer(self):
        """Once a day, if the owner did not switch it off."""
        if not (self.settings.started and self.settings.updates and self.newest.due(time.time())):
            return
        self.newest.look(time.time())
        version = self.newest.news()
        if version and self.settings.notify:
            notify.send(f"{NAME} {version} is ready to install", f"This Mac has {VERSION}. The page has the command.")

    def chats_loop(self):
        reader = None  # read from this thread only
        while not self.stopping:
            since = time.time() - self.tokens_at
            if self.settings.repo and since >= (CHATS_OPEN if time.time() - self.asked_at < OPEN_FOR else CHATS_CLOSED):
                with self.lock:  # the project and the file of its counts are changed together
                    if not reader or reader.place != self.book.place:
                        reader = logs.ChatReader(self.book, repo=self.settings.repo)
                self.tried(reader.read)
                if reader.place == self.book.place:
                    self.tokens_at = time.time()
            self.tried(self.look_for_newer)
            time.sleep(1)

    # ---- running
    def clock(self):
        quick = 0
        while not self.stopping:
            began, self.soon = time.time(), False
            stood = self.standing()
            self.sweep()
            job.trim_log()
            quick = quick + 1 if self.standing() != stood else 0  # a step was taken, so the one after it need not wait
            rest = AGAIN if 0 < quick <= QUICK else FIRST if self.first_look() else EVERY
            while not (self.stopping or self.soon or self.news()):
                # an answer pressed while waiting is due sooner than the next sweep
                due = [a.due.timestamp() for a in self.view.answers if a.due.timestamp() > began]
                left = min([began + rest, *due]) - time.time()
                if left <= 0:
                    break
                time.sleep(min(left, 0.25))

    def first_look(self):
        """Whether someone has a new install's empty page open: the first issues should appear there soon after they are written."""
        view = self.view
        return view.fresh and not any(t.state in ("backlog", "unsorted") for t in view.tickets) and time.time() - self.asked_at < OPEN_FOR

    def standing(self):
        return self._world.standing() if self._world else None

    def news(self):
        """Whether an agent or a check ended since the last time this was asked."""
        ended = self._world.ended() if self._world else set()
        new, self.heard = ended - self.heard, ended
        return bool(new)

    def stop(self, *_):
        self.stopping = True  # the step under way finishes and saves; agents and checks carry on

    def run(self):
        """Serves the page and sweeps until told to stop. Raises AlreadyRunning."""
        lock = only_one(self.home)
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(message)s")
        web = server.make(self, self.settings.port)
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)
        try:
            threading.Thread(target=web.serve_forever, daemon=True).start()
            if not places.lanes_away():
                self.tried(places.lanes_kept)  # one from an older version was open to every account of this Mac
            notify.tell_if_it_was_down(self.home, datetime.now())
            logging.info("serving http://127.0.0.1:%s", web.server_port)
            for loop in (self.mac_loop, self.chats_loop):
                threading.Thread(target=loop, daemon=True).start()
            self.clock()
        finally:
            web.shutdown()
            web.server_close()
            self.tried(lambda: job.keep_awake(self.awake_hold, False))
            lock.close()


def moment(seconds):
    return datetime.fromtimestamp(seconds).astimezone()


def offset():
    """This Mac's offset from UTC in minutes."""
    return int(datetime.now().astimezone().utcoffset().total_seconds() // 60)


def one_line(error):
    return " ".join(f"{error}".split())[:300] or type(error).__name__


def checked_roles(roles):
    ok = isinstance(roles, dict) and set(roles) <= set(places.default_roles()) and all(
        isinstance(r, dict) and set(r) == {"agent", "model"} and r["agent"] in agent.AGENTS
        and isinstance(r["model"], str) and re.fullmatch(r"[a-z][a-z0-9.-]{0,40}", r["model"]) for r in roles.values())
    if not ok:
        raise ValueError("That is not an agent and a model.")


def split_size(folder):
    """(bytes on disk, the part of them that building made)."""
    total = built = 0
    for where, dirs, files in os.walk(folder):
        inside = any(part in BUILT for part in Path(where).relative_to(folder).parts)
        for name in (*dirs, *files):
            try:
                size = os.lstat(os.path.join(where, name)).st_blocks * 512
            except OSError:
                continue
            total += size
            built += size if inside else 0
    return total, built
