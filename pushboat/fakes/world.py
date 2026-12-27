"""The made-up world the real belt can run: a tracker, a host, agents, checks and models that follow a script for each
ticket, on a clock of their own.

A lane behaves as docs/design.md describes one: write, publish, check, review, merge, and a fix round after a failed
check or a block. `advance` moves every lane along; the belt's sweep then looks at what it finds."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import timedelta

from pushboat.shapes import Answer, Offline, Proof, PullRequest, Run, Ticket, Unit, ending
from pushboat.ticket import not_ready

ANSWER_TAKES = timedelta(seconds=20)
AGENT_WRITES = ("write", "fix")
SILENT = 30 * 60  # seconds


@dataclass
class Script:
    """How one ticket goes. Minutes for each step, and what goes wrong."""
    write: float = 20
    check: float = 4
    review: float = 6
    fails: int = 0  # how many of its checks fail
    blocks: int = 0  # how many of its reviews block
    silent: bool = False  # its first writer stops writing
    over: bool = False  # its first writer never finishes
    protected: bool = False  # it changes a protected file, so its merge asks


@dataclass
class Lane:
    number: int
    step: str
    left: float
    silent: bool = False
    over: bool = False


class FakeWorld:
    def __init__(self, home, settings, now, tickets=(), scripts=None):
        self.home, self.settings, self.now = home, settings, now
        self.tickets = {t.key: t for t in tickets}
        self.scripts = {k: replace(s) for k, s in (scripts or {}).items()}
        self.offline, self.is_paused, self.limit_until, self.went_public = False, False, None, False
        self.lanes, self.approved_merges, self.pressed = {}, [], []
        self.prs, self.last_run, self.written, self.fixes = {}, {}, {}, {}
        self.held, self.approved, self.extra_rounds = set(), set(), {}
        self.notes, self.questions, self.told = {}, {}, []
        self.runs, self.merged = [], []  # [key, start, end] of every run, and every merge
        self.merged_at = 0

    # ---- the clock
    def advance(self, by=timedelta(minutes=1), asleep=False):
        """Time passes. Asleep, or with the model's limit reached, no agent gets anywhere."""
        self.now += by
        if asleep or self.allowance_until():
            return
        for key in list(self.approved_merges):
            if not self.offline:
                self.approved_merges.remove(key)
                self._merge(key)
        for key, lane in list(self.lanes.items()):
            self._move(key, lane, by.total_seconds() / 60)

    def _script(self, key):
        return self.scripts.setdefault(key, Script())

    def _move(self, key, lane, minutes):
        """The one step a lane is in, and the next when it is done."""
        script = self._script(key)
        if lane.step in AGENT_WRITES:
            if lane.silent:
                return
            self.written[key] = self.now.timestamp()
            if lane.over:
                return
        if lane.step == "queued" and not self._check_free():
            return
        if lane.step == "queued":
            lane.step, lane.left = "check", script.check
        lane.left -= minutes
        if lane.left > 0 or self.offline and lane.step in ("write", "fix", "review"):
            return
        if lane.step in AGENT_WRITES:
            self._publish(key)
            lane.step = "queued"
        elif lane.step == "check":
            failed = script.fails > 0
            script.fails -= failed
            self.prs[key].checks = "fail" if failed else "pass"
            if failed:
                self._fix(key, lane, "the check failed again")
            else:
                lane.step, lane.left = "review", script.review
        elif lane.step == "review":
            blocked = script.blocks > 0
            script.blocks -= blocked
            if blocked:
                self._fix(key, lane, "the review blocked it")
            elif self.settings.merge == "ask" or self.settings.merge == "protected" and script.protected:
                self._end(key, "approve", "it changes a protected file" if script.protected else "you merge every change")
            elif not self.offline:
                self._merge(key)

    def _check_free(self):
        return sum(lane.step == "check" for lane in self.lanes.values()) < self.settings.checks

    def _fix(self, key, lane, why):
        if self.fixes[key] >= self.settings.fix_rounds + self.extra_rounds.get(key, 0):
            return self._end(key, "fix rounds", why)
        self.fixes[key] += 1
        self.last_run[key].fixes = self.fixes[key]
        lane.step, lane.left = "fix", self._script(key).write / 2

    def _publish(self, key):
        pr = self.prs.get(key)
        if not pr or pr.state != "OPEN":
            pr = self.prs[key] = PullRequest(len(self.prs) + 1, opened=self.now)
        pr.head, pr.checks = f"{key}-{self.now.timestamp():.0f}", "waiting"

    def _merge(self, key):
        pr = self.prs[key]
        pr.state, pr.ended = "MERGED", self.now + timedelta(seconds=1)
        self.merged.append(key)
        self.merged_at = self.now.timestamp()
        self.approved.discard(key)
        if key in self.lanes:
            self._end(key, "merged")
        else:
            run = self.last_run[key]
            run.result, run.ended = ending("merged"), self.now
            self._record(key, f"ended: {run.result}")

    def _end(self, key, name, detail=""):
        del self.lanes[key]
        run = self.last_run[key]
        run.result, run.ended = ending(name, detail), self.now
        self.runs[self._open_run(key)][2] = self.now
        self._record(key, f"ended: {run.result}")

    def _open_run(self, key):
        return next(i for i in range(len(self.runs) - 1, -1, -1) if self.runs[i][0] == key)

    def _record(self, key, what):
        with open(self.home / "record.tsv", "a") as f:
            f.write(f"{self.now.isoformat()}\trunner\t{key}\t{what}\n")

    # ---- the owner
    def mark_ready(self, key):
        self.tickets[key] = replace(self.tickets[key], state="ready", ready_since=self.now.isoformat(), ready_by="owner")

    def press(self, key, word):
        self.pressed.append(Answer(key, word, at=self.now, due=self.now + ANSWER_TAKES))

    # ---- reading
    def units(self):
        if self.offline:
            raise Offline("GitHub does not answer")
        open_keys = {k for k, t in self.tickets.items() if t.state not in ("done", "canceled")}
        out = []
        for key, t in self.tickets.items():
            if key not in open_keys or t.state not in ("ready", "started") and key not in self.last_run:
                continue
            t = replace(t, blockers=tuple(b for b in t.blockers if b in open_keys))
            lane, run = self.lanes.get(key), self.last_run.get(key)
            out.append(Unit(
                t, ready=True, unfit="" if run else not_ready(t, self.settings), held=key in self.held, pr=self.prs.get(key),
                run=run and replace(run), running=bool(lane) or key in self.approved_merges,
                writing=bool(lane) and lane.step in AGENT_WRITES, testing=bool(lane) and lane.step == "check",
                written=self.written.get(key, 0), approved=key in self.approved, proof=self.proof(key)))
        return out

    def proof(self, key):
        """An agent shows a sign of life for as long as it writes. A test and a merge need none."""
        lane = self.lanes.get(key)
        if lane and lane.step in AGENT_WRITES and self.now.timestamp() - self.written[key] >= SILENT:
            return None
        if lane and lane.step == "queued":
            return Proof("other", "Waits for a place to test", on=tuple(k for k, one in self.lanes.items() if one.step == "check"))
        return Proof("test" if lane and lane.step == "check" else "agent", f"At work in lane {lane.number}" if lane else "Being merged")

    def online(self):
        return not self.offline

    def lanes_away(self):
        return False

    def held_lanes(self):
        return set(self.lanes)

    def begun(self, key):
        return key in self.tickets and self.tickets[key].state == "started"

    def allowance_until(self):
        return self.limit_until if self.limit_until and self.limit_until > self.now else None

    def answers(self):
        return sorted((a for a in self.pressed if a.due <= self.now), key=lambda a: a.at)

    def paused(self):
        return self.is_paused

    # ---- moving a ticket
    def start(self, unit, now):
        key, script = unit.key, self._script(unit.key)
        if key in self.lanes:  # its agent is stopped and a fresh one carries on
            lane = self.lanes[key]
            lane.silent, script.silent = False, False
            return
        if key in self.approved and self.prs.get(key) and self.prs[key].state == "OPEN":
            self.approved_merges.append(key)  # a merge needs no lane
            return
        taken = {lane.number for lane in self.lanes.values()}
        number = next(n for n in range(1, len(taken) + 2) if n not in taken)
        self.lanes[key] = Lane(number, "write", script.write, script.silent, script.over)
        self.tickets[key] = replace(self.tickets[key], state="started")
        self.last_run[key] = Run(started=now, writer=self.settings.writer_for(unit.ticket), lane=number)
        self.fixes[key] = 0
        self.written[key] = now.timestamp()
        self.runs.append([key, now, None])
        self._record(key, f"started in lane {number}")

    def stop(self, unit, why, now):
        if unit.key in self.approved_merges:
            self.approved_merges.remove(unit.key)
        lane = self.lanes.get(unit.key)
        if lane:
            script = self._script(unit.key)
            script.over, script.silent = False, False
            self._end(unit.key, "stopped", why)

    def stop_all(self, now, why="Pushboat was stopped"):
        stopped = set(self.lanes)
        for unit in self.units():
            if unit.key in stopped:
                self.stop(unit, why, now)
        return stopped

    def approve(self, unit):
        self.approved.add(unit.key)

    def grant_round(self, unit):
        self.extra_rounds[unit.key] = self.extra_rounds.get(unit.key, 0) + 1

    def save_left_work(self):
        pass

    # ---- the tracker
    def tell(self, unit, text):
        self.notes.setdefault(unit.key, []).append(text)

    def ask(self, unit, ask):
        self.held.add(unit.key)
        self.questions[unit.key] = ask
        self.notify(ask["question"], ask["body"])

    def give(self, key):
        self.held.discard(key)
        self.questions.pop(key, None)
        self.last_run.pop(key, None)
        self.mark_ready(key)

    def give_back(self, key, drop=False):
        self.held.discard(key)
        self.questions.pop(key, None)
        self.last_run.pop(key, None)
        self.tickets[key] = replace(self.tickets[key], state="backlog")
        if drop:
            self.prs.pop(key, None)

    def park(self, unit):
        self.held.add(unit.key)

    def unpark(self, unit):
        self.held.discard(unit.key)
        self.questions.pop(unit.key, None)

    def mark_merged(self, unit):
        self._close(unit.key, "done")

    def last_merge(self):
        return self.merged_at

    def cancel(self, unit, why, done=False):
        self._close(unit.key, "done" if done else "canceled")

    def start_anyway(self, unit):
        self.tickets[unit.key] = replace(self.tickets[unit.key], dropped=())

    def _close(self, key, state):
        self.tickets[key] = replace(self.tickets[key], state=state)
        self.held.discard(key)
        self.questions.pop(key, None)

    def file(self, title, body, priority, blocks=None):
        key = str(max((int(k) for k in self.tickets if k.isdigit()), default=0) + 1)
        self.tickets[key] = Ticket(key, title, body, priority, self.now.isoformat())
        self.mark_ready(key)
        if blocks:
            waiting = self.tickets[blocks.key]
            self.tickets[blocks.key] = replace(waiting, blockers=(*waiting.blockers, key))
        return key

    def split(self, unit, parts):
        made = []
        for part in parts:
            key = self.file(part["title"], part["body"], unit.ticket.priority)
            if made:
                self.tickets[key] = replace(self.tickets[key], blockers=(made[-1],))
            made.append(key)
        self._close(unit.key, "done")
        return made

    # ---- the calls that use a model
    def investigate(self, unit, state):
        if state.startswith(("over its time", "the owner wants it split")):
            halves = [{"title": f"{unit.ticket.title}, part {n}", "body": "## Goal\nOne half of the work.\n"} for n in (1, 2)]
            return {"cause": "it is two changes", "decision": "split", "parts": halves}
        return {"cause": "the last run stopped early", "decision": "restart", "tell": "Carry on from the saved work."}

    def backlog(self, units):
        return [], {}

    def plan(self, waiting, units):
        return [], [], ""

    def file_planned(self, planned, undecided, units):
        return []

    # ---- telling
    def notify(self, title, text):
        self.told.append((title, text))

    def answered(self, answer):
        self.pressed.remove(answer)
