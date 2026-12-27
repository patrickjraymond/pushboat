"""A made-up project in memory for the belt's tests: its tickets and runs, and what the belt told the world to do."""
import copy
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

from pushboat import planning
from pushboat.belt import Belt
from pushboat.settings import Settings
from pushboat.shapes import GAP, Answer, Offline, Proof, PullRequest, Run, SignedOut, Ticket, Unit, ending

NOW = datetime(2026, 3, 2, 14, 0).astimezone()
CLOSED = ("done", "canceled")


class FakeWorld:
    def __init__(self):
        self.settings = Settings()
        self.now = NOW
        self.merged_at = 0
        self.made = {}  # key: Unit, what units() gives
        self.signs, self.proven = {}, {}  # {key: its last sign of life and when it came}, {key: the proof that a test gives it}
        self.looked = self.back = NOW  # the last reading, and the last one after a sleep or an outage
        self.loose = {}  # key: Ticket, open in the tracker and not ready
        self.down = self.signed_out = self.cut = self.pause = self.full = False
        self.until = None
        self.others = set()  # lanes held by tickets outside the test
        self.due, self.fail, self.refuse, self.next_ends = [], {}, {}, []
        self.verdict = {"decision": "restart", "cause": "a typo", "tell": "fix the typo"}
        self.answer_of_plan, self.covered = {}, set()
        self.starts, self.stops, self.approved, self.rounds, self.notes, self.asks = [], [], [], [], [], []
        self.parked, self.merged, self.canceled, self.filed, self.splits, self.investigated = [], [], [], [], [], []
        self.notified, self.plans, self.saves = [], [], 0

    # ---- making the project
    def ready(self, key, *, unfit="", held=False, **ticket):
        ticket = {"title": f"The work of {key}", "state": "ready", **ticket}
        self.made[key] = Unit(Ticket(key, **ticket), ready=True, unfit=unfit, held=held)
        return self.made[key]

    def taken(self, key, result="", *, pr=None, **ticket):
        """A ticket a run was already started on. With no result and not running, the run was cut off."""
        u = self.ready(key, **{"state": "started", **ticket})
        u.run = Run(started=self.now)
        if result:
            u.run.result, u.run.ended = result, self.now
            u.finished = result.startswith("waits for approval to merge:")
        if pr is not None:
            u.pr = PullRequest(**{"number": 1, "head": "a", "mergeable": "MERGEABLE", "checks": "pass", "opened": self.now, **pr})
        return u

    def running(self, key, *, writing=False, testing=False, pr=None, **ticket):
        u = self.taken(key, pr=pr, **ticket)
        u.running, u.writing, u.testing = True, writing, testing
        return u

    def idea(self, key, **ticket):
        """A ticket nobody marked ready."""
        self.loose[key] = Ticket(key, **{"title": f"The work of {key}", "body": f"What is wrong in {key}.", **ticket})

    def at_work(self, *keys):
        """An agent works on these all the time, as far as anybody can see."""
        self.proven.update({key: Proof("agent", "At work") for key in keys})

    def end(self, key, name, detail=""):
        u = self.made[key]
        u.run.result, u.run.ended = ending(name, detail), self.now
        u.running = u.writing = False

    def close_pull_request(self, key, state="MERGED", after=1):
        self.made[key].pr.state, self.made[key].pr.ended = state, self.now + timedelta(minutes=after)

    def block(self, key, *on):
        u = self.made[key]
        u.ticket = replace(u.ticket, blockers=on)

    def finish(self, key, state="done"):
        u = self.made[key]
        u.ticket = replace(u.ticket, state=state)
        u.running = u.writing = False

    def press(self, key, word):
        self.due.append(Answer(key, word, at=self.now))

    def trip(self, name):
        if name in self.fail:
            raise self.fail.pop(name)

    # ---- reading
    def units(self):
        if self.down or self.now - self.looked > GAP:
            self.back = self.now
        self.looked = self.now
        if self.down:
            raise Offline("GitHub does not answer")
        if self.signed_out:
            raise SignedOut("GitHub refused the sign-in")
        closed = {key for key, u in self.made.items() if u.ticket.state in CLOSED}
        units = [copy.deepcopy(u) for u in self.made.values() if u.key not in closed]
        for u in units:
            u.ticket = replace(u.ticket, blockers=tuple(k for k in u.ticket.blockers if k not in closed))
            u.proof = self.proven.get(u.key) or self.proof(u) if u.running else None
        return units

    def proof(self, u):
        """What a run shows here: a test that runs, ten minutes in which GitHub may start one, or half an hour from the last sign of life of an agent."""
        if u.testing:
            return Proof("agent", "At work")
        if u.pr and u.pr.mergeable == "CONFLICTING":
            return None  # GitHub starts no test for it
        if u.pr and not u.pr.checks:
            return Proof("moment", "GitHub starts its test", u.pr.opened.timestamp() + 600)
        last, at = self.signs.get(u.key, (u.signs, u.run.started))
        self.signs[u.key] = u.signs, at if last == u.signs else self.now
        since = max(self.signs[u.key][1], self.back)
        return Proof("agent", "At work") if self.now - since < timedelta(minutes=30) else None

    def online(self):
        return not (self.down or self.cut)

    def lanes_away(self):
        return False

    def held_lanes(self):
        return {key for key, u in self.made.items() if u.running} | self.others

    def begun(self, key):
        return key in self.loose and self.loose[key].state == "started"

    def allowance_until(self):
        return self.until

    def answers(self):
        return list(self.due)

    def paused(self):
        return self.pause

    def room(self):
        return not self.full

    # ---- moving a ticket
    def start(self, unit, now):
        self.trip("start")
        if self.cut:
            raise Offline("GitHub does not answer")
        self.starts.append(unit.key)
        u = self.made[unit.key]
        u.refusal = self.refuse.get(unit.key, "")
        if u.refusal:
            return
        u.run, u.running = Run(started=now), True
        if u.ticket.state == "ready":
            u.ticket = replace(u.ticket, state="started")
        if self.next_ends:
            self.end(unit.key, *self.next_ends.pop(0))

    def stop(self, unit, why, now):
        self.stops.append((unit.key, why))
        u = self.made[unit.key]
        u.running = u.writing = False
        if u.run and not u.run.result:
            u.run.result, u.run.ended = ending("stopped", why), now

    def stop_all(self, now, why="Pushboat was stopped"):
        stopped = {key for key, u in self.made.items() if u.running}
        for key in stopped:
            self.stop(self.made[key], why, now)
        return stopped

    def approve(self, unit):
        self.approved.append(unit.key)
        self.made[unit.key].approved = True

    def grant_round(self, unit):
        self.trip("grant_round")
        self.rounds.append(unit.key)

    def save_left_work(self):
        self.saves += 1
        self.trip("save_left_work")

    # ---- the tracker
    def tell(self, unit, text):
        self.notes.append((unit.key, text))
        self.made[unit.key].finished = False  # as with the real records: a note that waits is work for a writer

    def ask(self, unit, ask):
        self.trip("ask")
        self.asks.append((unit.key, ask))
        self.made[unit.key].held = True

    def park(self, unit):
        self.trip("park")
        self.parked.append(unit.key)
        self.made[unit.key].held = True

    def unpark(self, unit):
        self.trip("unpark")
        self.made[unit.key].held = False

    def mark_merged(self, unit):
        self.trip("mark_merged")
        self.merged.append(unit.key)
        self.merged_at = self.now.timestamp()
        self.finish(unit.key)

    def last_merge(self):
        return self.merged_at

    def cancel(self, unit, why, done=False):
        self.canceled.append((unit.key, why))
        self.finish(unit.key, "done" if done else "canceled")

    def start_anyway(self, unit):
        u = self.made[unit.key]
        u.ticket = replace(u.ticket, dropped=())

    def file(self, title, body, priority, blocks=None):
        key = str(900 + len(self.filed))
        self.filed.append({"key": key, "title": title, "body": body, "priority": priority})
        self.ready(key, title=title, body=body, priority=priority)
        if blocks:
            self.block(blocks.key, *self.made[blocks.key].ticket.blockers, key)
        return key

    def split(self, unit, parts):
        self.splits.append((unit.key, parts))
        made = []
        for number, part in enumerate(parts, 1):
            made.append(f"{unit.key}{number}")
            self.ready(made[-1], title=part)
        self.finish(unit.key)
        return made

    # ---- the calls that use a model
    def investigate(self, unit, state):
        self.investigated.append((unit.key, state))
        if isinstance(self.verdict, Exception):
            raise self.verdict
        return dict(self.verdict)

    def backlog(self, units):
        self.trip("backlog")
        tickets = [*self.loose.values(), *(u.ticket for u in self.made.values())]
        return planning.offer(tickets, units, self.covered, self.settings.hold_labels)

    def plan(self, waiting, units):
        self.plans.append([t.key for t in waiting])
        return planning.check(self.answer_of_plan, waiting)

    def file_planned(self, planned, undecided, units):
        def make(title, body, priority, after):
            key = self.file(title, body, priority)
            self.block(key, *after)
            return key
        made = planning.file_all(planned, units, make)
        for t in (t for one in planned for t in one["covers"]):
            self.covered.add(t.key)
            self.loose.pop(t.key, None)
            if t.key in self.made:
                self.finish(t.key, "canceled")
        return made

    # ---- telling
    def notify(self, title, text):
        self.notified.append((title, text))

    def answered(self, answer):
        self.due.remove(answer)


class Case(unittest.TestCase):
    """A belt on a fresh project. Every sweep is a new Belt, so it carries on from what it saved."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.now = NOW
        self.w = FakeWorld()

    def sweep(self, minutes=5):
        self.now += timedelta(minutes=minutes)
        self.w.now = self.now
        belt = Belt(self.home, self.w, self.now)
        belt.sweep()
        return belt

    def sweeps(self, count, minutes=5):
        for _ in range(count):
            self.sweep(minutes)

    def rows(self, who):
        path = self.home / "record.tsv"
        lines = path.read_text().splitlines() if path.exists() else []
        return [tuple(line.split("\t")[2:]) for line in lines if line.split("\t")[1] == who]

    def queue(self):
        lists = Belt(self.home, self.w, self.now).queue(self.w.units())
        return [[(u.key, why) for u, why in one] for one in lists]

    def asked(self):
        return [(key, ask["kind"]) for key, ask in self.w.asks]

    def did(self):
        return len(self.w.starts), len(self.w.investigated), len(self.w.asks)
