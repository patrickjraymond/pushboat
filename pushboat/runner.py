"""One ticket from its start to its merge: a saved record for each ticket, and a table of phases that move it.

`advance` moves a record one step when that step is done and returns at once when it is not. The program may be killed
anywhere. What makes a second go safe: the record is saved after every step, every write is looked for before it is made
again, and a run's end is saved first and tidied after (`close`, until it says `closed`)."""
from __future__ import annotations

import json
import re
import shutil
from contextlib import nullcontext, suppress
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from pushboat import NAME, agent, brief, change, github, lanes, logs, memory, points, prompts, settings
from pushboat.handoff import loaded
from pushboat.page import state as page
from pushboat.shapes import SENT_BACK, Offline, Proof, SignedOut, ending, shown
from pushboat.ticket import headings
from pushboat.tracker import same

CRASHES, ERRORS = 2, 3  # starts again after a crash, and failures of one step in a row, before the run ends
# What test runners print when there was nothing to run, and when there was
RAN_NONE = re.compile(r"\bran 0 tests\b|\bexecuted 0 tests\b|\bcollected 0 items\b|\bno tests? (ran|found|were found|to run)\b|\btests:? +0( total)?\b|\b0 passing\b", re.I)
RAN_SOME = re.compile(r"\b(ran|executed|collected) [1-9]\d* (tests?|items?)\b|\btests:? +[1-9]|\b[1-9]\d* (passed|passing|tests? passed)\b", re.I)
TOO_MANY_BROKE = 3  # of the last 20 merges: then every change is reviewed until it is better
NO_NEED = "The project says that these files need no check."
NO_TESTS, SKIPPED, NONE_STARTED, ELSEWHERE = OF_THE_CHECK = (
    "The check ended well and ran 0 tests", "GitHub skipped every check, so nothing was tested there",
    "GitHub starts no check for these files, so nothing was tested there", "No workflow of the project ran for this change. Only another service said yes")
REVIEW_MINUTES = 90  # for one review, builds aside
# Words of a machine in trouble and not of a change that is wrong. The project can add its own (`Broken when:` in check.md).
MACHINE = re.compile(r"no space left on device|resource temporarily unavailable|cannot allocate memory|too many open files|ENOSPC|EAGAIN|\bkilled: 9\b"
                     r"|could not resolve host|connection (reset|refused|timed out)|ETIMEDOUT|ECONNRESET|network is unreachable|unable to boot|failed to boot"
                     r"|lost connection to|test runner (exited|crashed) before|database is locked", re.I)
# What GitHub runs the moment it arrives, and the App may not write.
RUN_BY_GITHUB = re.compile(r"\.github($|/(workflows|actions)($|/))", re.I)
# What git says when a service answered and said no. Anything else counts as not answering.
REFUSED = re.compile(r"rejected|declined|protected|refus(ed|ing) to|permission|not allowed|403|couldn't find remote ref", re.I)
MOMENT = 10 * 60  # seconds in which something that Pushboat just did has to show: a test that GitHub starts, an agent that begins
REPORTED = 30 * 60  # seconds from the end of the last test, in which a status that GitHub expects has to be reported
# GitHub can lose what it was sent, and nobody may be there. So a change that holds for it is sent again as an empty commit: after an hour, then after two, four and so on
ASK_AFTER, ASKS = 60 * 60, 5
# What the owner reads when GitHub starts nothing, and that no agent can end
NO_TEST = ("GitHub starts no tests", "The changes wait for them, and go on by themselves when a test starts. See if Actions is switched off in the repository, "
           "if no minutes are left, or if GitHub has an outage. Pushboat asks GitHub again after an hour. To ask at once, press Stop it and then Continue on one of them.")
# In the message of a commit, for GitHub: start nothing for this one
SKIPS = re.compile(r"\[(skip ci|ci skip|no ci|skip actions|actions skip)\]|^skip-checks: *true", re.I | re.M)
SILENT = 30 * 60  # seconds after which an agent that wrote nothing, and waits for no command of its own, no longer counts as at work
ASKING = ("waits for approval to merge", "waits for approval to push")
CUT_OFF = ("The disk with your folder was disconnected in the middle of the last run. The last commit on your branch can hold work that "
           "nobody finished or tested. Read it and test it before you go on.")


@dataclass
class Record:
    """A ticket Pushboat took, as lanes.json keeps it. It stays while the ticket is open, so the next run carries on."""
    key: str
    title: str = ""
    release: str = ""
    phase: str = "write"
    since: float = 0  # when it came to this phase, which is its place in a line
    started: float = 0  # this run, 0 while every start was refused
    first: float = 0  # its first run
    ended: float = 0
    result: str = ""  # one of ENDINGS once the run ended
    closed: bool = False  # the ended run is tidied away
    refusal: str = ""
    stopping: str = ""  # why it is being stopped, saved before anything is killed
    lane: int = 0
    last_lane: int = 0
    writer: str = ""
    proc: dict | None = None  # the agent or check now running, as agent.Started
    proc_at: float = 0
    asleep: float = 0  # seconds of that in which this Mac slept
    acted: float = 0  # when a step of it last changed something here
    sent: float = 0  # when GitHub got the commit that it has to test
    sent_commit: str = ""  # and which one that is
    here: str = ""  # the commit that this Mac has to test, because GitHub tests nothing for it
    sent_from: str = ""  # the branch's commit when it was sent back last
    by_hand: bool = False  # somebody merged it on GitHub
    n: int = 0  # runs used up, so that each gets a transcript of its own
    slot: int = 0
    head: str = ""  # the commit the running check or review looks at, or the one being merged
    checked: str = ""
    check_said: str = ""  # what the check printed when it passed on that commit
    ran_on: str = ""  # the commit the writer's own long commands ran on
    ran: str = ""  # and what they printed
    reviewed: str = ""
    asked: str = ""  # the head the owner is asked about
    merge_ok: str = ""  # the head the owner said may merge
    push_ok: str = ""  # and may be pushed
    pr: int = 0
    hold: float = 0  # until when the model's limit holds it
    fixes: int = 0
    granted: int = 0
    handoffs: int = 0
    crashes: int = 0
    errors: dict = field(default_factory=dict)  # {step: how often it failed in a row}
    failed: str = ""  # why its change was sent back
    after: str = ""  # "check" or "review"
    notes: list = field(default_factory=list)
    heard: list | None = None  # the comments its last writer was given, each as a mark. None: not known
    sent_back: bool = False  # by the owner, who then sees it again before it merges. Until they say yes, each writer does only what they asked for
    handoff: str = ""
    report: str = ""  # the writer's last report
    points: list = field(default_factory=list)  # all that was found out about it, open or settled, as pushboat/points.py keeps it
    second: bool = False  # it had its second turn for the parts that its writer did not build
    idle: bool = False  # its last repair changed nothing, and one more was started that does not count
    nudged: int = 0  # how often its checks were started again because they did not finish
    asks: int = 0  # how often GitHub was asked again while it held for GitHub
    again: str = ""  # the commit whose check ran a second time here, because the first run said more of this Mac than of the change
    blocked: str = ""  # the commit that the last review sent back
    denied: bool = False  # a review looked again because a writer found no fault. That happens one time, until the owner says something new
    lacked: str = ""  # why the last review was no verdict
    later: float = 0  # until when the next try waits after a crash
    screens: list = field(default_factory=list)  # [picture, what it shows] of the last review
    cause: str = ""  # what a separate look found out about the newest failure
    failed_on: str = ""  # the commit of main that was in it when its check failed
    local_failed: list = field(default_factory=list)  # [commit, text] of a failed check here, while main is looked at
    failures: list = field(default_factory=list)  # every failure of this change so far, [what sent it back, its text]
    unasked: list = field(default_factory=list)  # what the last review says the issue did not ask for, and that asks nobody
    # why this merge is the owner's to make, when it is not for what is missing or what the review leaves to them. None: not kept
    reason: str | None = None
    spans: list = field(default_factory=list)  # [kind, slot, start, end or None, note]
    tokens: int = 0
    lines: int = 0

    @property
    def active(self):
        return bool(self.started) and not self.result

    @property
    def run(self):
        return agent.Started(**self.proc) if self.proc else None


class Stop(Exception):
    """The run ends here."""

    def __init__(self, name, detail=""):
        self.name, self.detail = name, detail


def tried(errors, step, do):
    """(what this step gave, the error with which it failed). errors: {step: how often it failed in a row}. A failure counts until the same step works.
    Another step that works in between does not take it back, and neither does a wait for its turn."""
    try:
        found = do()
    except (Stop, Offline, SignedOut):
        raise
    except Exception as e:
        errors[step] = errors.get(step, 0) + 1
        return None, e
    if not (isinstance(found, Proof) and found.kind in ("other", "hold")):
        errors.pop(step, None)
    return found, None


def again(now):
    """The proof after a step that failed. There are only so many of them in a row."""
    return Proof("moment", "Its last step failed, and is tried again", now.timestamp() + MOMENT)


def few(items, most=5):
    """The first of them, and how many more there are."""
    return "; ".join(items[:most]) + (f" and {len(items) - most} more" if len(items) > most else "")


def said_of(rec, kind, letters=200):
    """What the points of this kind say that are open, or that the merge settled. A fault that stops the merge has a place of its own."""
    return [points.now(one, letters) + (f" (now {shown(one['closed'][7:])})" if one["closed"].startswith("filed") else "") for one in rec.points
            if one["kind"] == kind and (one["closed"].startswith(("filed", "told")) or not one["closed"] and not one["blocks"])]


def said_too(rec, most=5, letters=200, own=()):
    """What the open points and the last review tell the owner beside the verdict. What needs a yes comes first, because a question has only so much
    room. own: Pushboat's sentences, which come after that."""
    needs = said_of(rec, "yes", letters)
    told = ((f"The issue did not ask for this{' either' if needs else ''}", rec.unasked), ("The review also noted", said_of(rec, "wrong", letters)),
            ("Not checked", said_of(rec, "look", letters)))
    first = [f"This needs your yes, because the issue did not ask for it: {few(needs, most)}."] if needs else []
    return " ".join([*first, *filter(None, own), *(f"{head}: {few(said, most)}." for head, said in told if said)])


def decided(rec):
    """What the owner said yes to, for who reads the change later."""
    without, agreed = ([points.now(one) for one in points.settled(rec.points, kind)] for kind in ("part", "yes"))
    return " ".join(f"{head}: {few(said, 100)}." for head, said in (("The owner merged it without this", without), ("The owner said yes to this", agreed)) if said)


BUILD = "Build the missing parts now."


def missing(rec):
    return f"Not built yet: {few(parts)}." if (parts := said_of(rec, "part")) else ""


def first_line(text):
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def same_change(reviewed, head, main):
    """Whether head is the reviewed commit, or that commit with nothing but clean merges of main and empty commits on top. Read
    from git alone, so it holds however the program was stopped."""
    while reviewed and head != reviewed:
        row = lanes.in_repo("rev-list", "--parents", "-n1", head, ok=(0, 128)).stdout.split()
        if len(row) == 2 and len({lanes.in_repo("rev-parse", f"{one}^{{tree}}").stdout for one in row}) == 1:
            head = row[1]
            continue
        if len(row) != 3 or not lanes.is_ancestor(row[2], f"refs/heads/{main}"):
            return False
        tree, conflicts = lanes.merged(row[1], row[2])
        if conflicts or tree != lanes.in_repo("rev-parse", f"{head}^{{tree}}").stdout.strip():
            return False
        head = row[1]
    return bool(reviewed)


def touched(key, main):
    """Every file any commit of the branch touches, and what it changes in the end."""
    log = lanes.in_repo("log", "--no-merges", "--no-renames", "--format=", "--name-only", "-z",
                        f"{main}..{lanes.branch(key)}", "--").stdout
    return {p.strip("\n") for p in log.split("\0") if p.strip("\n")} | set(lanes.changes(key, main))


FORMS = {"str": str, "int": int, "float": (int, float), "bool": bool, "list": list, "dict": dict}


def recorded(saved, tell=lambda key, what: None):
    """The records of a lanes.json. A later version may have kept more, and going back must not stop everything. What is no
    record of its key is left out, and what has the wrong form counts as not there. tell: hears of an open point that is lost."""
    known, found = {f.name: f.type.split(" | ") for f in fields(Record)}, {}
    for key, one in saved.items():
        if isinstance(one, dict) and one.get("key") == key:
            if "needs" not in one and "points" not in one:  # from before there were two lists, when all of it asked
                one = {**one, "needs": one.get("unasked", []), "unasked": []}
            kept, lost = points.sound(one["points"] if "points" in one else points.of_old(one, OF_THE_CHECK))
            for what in lost:
                tell(key, what)
            one = {**one, "points": kept, **({"reviewed": "", "blocked": ""} if lost else {})}  # nobody knows what that review found, so it is made again
            found[key] = Record(**{name: value for name, value in one.items() if name in known and
                                   (isinstance(value, FORMS[known[name][0]]) or value is None and "None" in known[name])})
            try:
                found[key].run
            except TypeError:
                found[key].proc = None  # a run is found again by its transcript
    return found


class Runner:
    def __init__(self, world):
        self.w = world
        saved, self.came_from = memory.read(settings.project() / "lanes.json")
        self.records = recorded(saved, lambda key, what: world.record(key, what))
        self.waits = {}  # {key: the Proof of what its last step found to wait for}, made new at each step
        self.woke = 0  # when this Mac, GitHub or this program came back last. Before that nobody could show a sign of life
        self.pushed = {}  # {commit: when this program sent it to GitHub}. Of what others push nobody knows when they did
        self.tests_until = 0  # when the newest of them went out for which GitHub started a test

    @property
    def main(self):
        return self.w.settings.main

    def head(self, rec):
        """The commit at the head of its branch, as Pushboat's own copy has it."""
        return lanes.head(f"refs/heads/{lanes.branch(rec.key)}")

    def save(self):
        settings.write_kept(settings.project() / "lanes.json",
                            json.dumps({key: asdict(rec) for key, rec in self.records.items()}, indent=1))

    def drop(self, key):
        if self.records.pop(key, None):
            self.save()

    def take_back(self, rec):
        """Puts in a record from a copy. When runs were started after the copy was made, they are stopped and the step of the
        copy is made again: nobody remembers what they were for, and two agents never share a lane."""
        self.records[rec.key] = rec
        runs = {one: int(one.stem.rsplit("-", 2)[1]) for one in (settings.home() / "runs").glob(f"{rec.key}-{rec.first:.0f}-*.jsonl")}
        if any(n > rec.n or n == rec.n and one != self.path(rec) for one, n in runs.items()):
            for one in runs:
                if run := agent.find(one):
                    agent.stop(run)
            rec.proc, rec.slot, rec.n = None, 0, max(runs.values()) + 1

    # ---- starting
    def start(self, ticket, now):
        """Opens a new run, or refuses with words for the page. A ticket that already runs is left as it is."""
        rec = self.records.get(ticket.key) or Record(ticket.key)
        if rec.active or (rec.result and not rec.closed):
            return
        rec.title, rec.release = ticket.title, ticket.release
        rec.refusal = self.why_not(ticket)
        self.records[ticket.key] = rec
        if not rec.refusal:
            self.reopen(rec, now)
        self.save()

    def why_not(self, ticket):
        if ticket.distrust:
            return ticket.distrust
        if self.w.lanes_away():
            return lanes.AWAY
        if why := agent.cannot_run(self.w.settings):
            return why
        try:
            self.w.app.token()
        except SignedOut as e:
            return f"The agents have no GitHub identity: {e}"
        if not self.w.settings.public and self.w.host.is_public():
            self.w.went_public = True  # the program changes the settings before the next start
            return "The repository became public just now"
        if not (self.w.host.has_checks() or self.w.rules.check):
            return f"The project has no check: add one to .{NAME.lower()}/check.md or on GitHub"
        return ""

    def reopen(self, rec, now):
        """Sets up the next run. Published work goes on from where it can; anything that needs words gets a writer."""
        approved = rec.result.startswith(ASKING[0]) and rec.merge_ok == rec.asked
        rec.second = False
        if SENT_BACK in rec.notes:
            rec.sent_back = True
        if any(note.startswith("The owner") for note in rec.notes):
            rec.denied = False
        # with a note it goes back for something else, as a conflict that came while the owner was thinking
        if rec.result.startswith(ASKING[0]) and points.still(rec.points, "part") and not approved and not rec.notes:
            rec.notes.append(BUILD)
        if (pr := self.w.pull(rec.key)) and pr.state != "OPEN":
            rec.pr, rec.fixes, rec.granted, rec.failures = 0, 0, 0, []  # that one is over: publishing opens the next
        rec.idle, rec.nudged, rec.asks, rec.later, rec.local_failed = False, 0, 0, 0, []
        if rec.result.startswith("the main branch fails"):
            rec.failed, rec.after = "", ""  # with main repaired it is checked again before anybody writes
        branch = self.head(rec)
        published = branch and lanes.changes(rec.key, self.main)
        if rec.result.startswith("fix rounds") and rec.fixes < self.w.settings.fix_rounds + rec.granted:
            rec.fixes += 1
        if rec.result.startswith("conflicts with"):
            rec.notes.append(f"Merge origin/{self.main} into your branch first and settle the conflict, keeping what both "
                             "sides were for.")
        if rec.pr and (approved or self.finished(rec)):
            phase = "merge"  # it needs no agent and no lane, and is asked about again when the owner has to say yes
        elif rec.failed or rec.notes or not published or rec.phase == "write":
            phase = "write"
        else:
            phase = "publish"
        rec.started = rec.acted = now.timestamp()
        rec.first = rec.first or now.timestamp()
        rec.result, rec.ended, rec.closed, rec.stopping, rec.refusal = "", 0, False, "", ""
        rec.hold, rec.errors, rec.crashes, rec.handoffs, rec.spans = 0, {}, 0, 0, []
        rec.proc, rec.n = None, rec.n + 1
        self.turn_to(rec, phase, now)

    def rested(self, seconds):
        """This Mac slept that long. Nothing worked meanwhile, so it counts against no agent and no check."""
        for rec in self.records.values():
            if rec.active:
                rec.since += seconds
                rec.asleep += seconds if rec.proc else 0
        self.save()

    @staticmethod
    def at_work(rec, now):
        """The seconds that this agent or check had."""
        return now.timestamp() - rec.proc_at - rec.asleep

    def turn_to(self, rec, phase, now):
        leaves = phase == "merge" or phase == "check" and self.w.host.has_checks()  # first: it can be that GitHub does not answer
        if phase != rec.phase or not rec.since:
            rec.since = now.timestamp()
        rec.phase = phase
        if phase in ("publish", "merge"):
            self.span(rec, "", now)
        if leaves:
            lanes.give(rec.key)  # the merge line works on it, or GitHub. What the last agent left in the lane is no part of it
            rec.lane = 0

    # ---- one step
    def advance(self, rec, now):
        signs = lambda: {**asdict(rec), "errors": None}  # one more error is no sign of life
        before = signs()
        self.waits[rec.key] = self.step(rec, now)
        if signs() != before:
            rec.acted = now.timestamp()

    def step(self, rec, now):
        """Returns the proof of what it waits for, when it found something to wait for."""
        if rec.result:
            if not rec.closed:
                self.close(rec, now)
            return
        if not rec.started:
            return
        return self.attempt(rec, now, lambda: self.next_step(rec, now))

    def attempt(self, rec, now, do, step=""):
        """One step of a run. Whatever goes wrong in it ends that run, or is tried again. step: which one of the merge line, else its phase."""
        step, before = step or rec.phase, dict(rec.errors)
        try:
            found, error = tried(rec.errors, step, do)
        except Stop as e:
            return self.end(rec, now, e.name, e.detail)
        if error:
            self.w.record(rec.key, f"the {step} step failed: {error}", now)
            if rec.errors[step] >= ERRORS:
                self.kill(rec, now)
                return self.end(rec, now, "check broken" if step == "test" else PHASES[rec.phase].gives_up, error)
            found = self.waits[rec.key] = again(now)
        if rec.errors != before:
            self.save()
        return found

    def next_step(self, rec, now):
        if rec.stopping:
            return self.finish_stop(rec, now)
        pr = self.w.pull(rec.key)
        # its own pull request, told by number: GitHub's clock and this Mac's need not agree
        if pr and pr.number == rec.pr and pr.state != "OPEN" and rec.phase != "merge":
            if pr.state == "CLOSED":
                return self.stop(rec.key, "its pull request was closed", now)
            self.kill(rec, now)
            rec.by_hand = True
            self.settle(rec, self.w.ticket(rec.key))
            return self.end(rec, now, "merged")
        if rec.hold:
            if now.timestamp() < rec.hold:
                return Proof("hold", "Waits until Claude’s limit is over", rec.hold)
            rec.hold = 0
            self.span(rec, "", now)
            self.save()
        if now.timestamp() < rec.later:
            return Proof("moment", "Rests for a moment after a crash", rec.later)
        return PHASES[rec.phase].step(self, rec, self.w.ticket(rec.key), now)

    # ---- what shows that it does not stand still
    def proof(self, rec, now):
        """What its last step found, or that a step was taken a moment ago. Never more than that: a step that finds nothing to wait for
        and changes nothing proves nothing."""
        words = {"write": "Getting its lane ready", "publish": "Being sent to GitHub", "check": "Its test starts in a moment", "review": "Its review starts in a moment",
                 "cause": "Goes back to be fixed", "merge": "In the merge line"}
        return self.waits.get(rec.key) or rec.phase == "merge" and self.w.line.proof(rec, now) or (Proof("moment", words[rec.phase], rec.acted + MOMENT) if now.timestamp() < rec.acted + MOMENT else None)

    def at_work_here(self, rec, now):
        """Its agent or its check, while the process is there. An agent has to give a sign of life, or wait for a command of its own that runs."""
        if not rec.proc or not agent.running(rec.run):
            return None
        words = f"{page.DOING[rec.spans[-1][0] if rec.spans and rec.spans[-1][3] is None else 'c' if rec.phase == 'check' else 'w']} in lane {rec.lane}"
        if rec.phase == "check":
            return Proof("test", words, rec.proc_at + rec.asleep + self.w.settings.check_minutes * 60)
        at = now.timestamp()
        quiet = min(agent.silent(rec.run, at), at - rec.proc_at, at - self.woke)
        return Proof("agent", words) if quiet < SILENT or agent.testing(rec.run) else None

    def cannot_start(self, rec):
        """What an agent or a check of it waits for before it can begin here, or None."""
        if not self.has_lane(rec):
            return Proof("other", "Waits for a lane", on=tuple(lanes.holders().values()))
        return None if self.w.room() else Proof("hold", "Waits for room on the disk")

    # ---- processes
    def path(self, rec, n=None):
        return settings.home() / "runs" / f"{rec.key}-{rec.first:.0f}-{rec.n if n is None else n}-{rec.phase}.jsonl"

    def adopt(self, rec, now):
        """True when a process of this step is already there, also one started just before the program was stopped."""
        if not rec.proc and (found := agent.find(self.path(rec))):
            self.keep(rec, found, now)
        return bool(rec.proc)

    def keep(self, rec, run, now):
        rec.proc, rec.proc_at, rec.asleep = run.to_dict(), now.timestamp(), 0
        self.save()

    def used_up(self, rec):
        rec.proc, rec.n, rec.slot = None, rec.n + 1, 0

    def kill(self, rec, now):
        if not (run := rec.run or agent.find(self.path(rec))):
            return
        agent.stop(run)
        if rec.phase == "write" and not self.w.lanes_away():
            rec.handoff = lanes.read_note(rec.key) or rec.handoff
        if rec.phase in ("write", "review", "cause"):
            self.count(rec, run, agent.result(run, now), now, "stopped")

    def count(self, rec, run, result, now, how=""):
        """A finished run's tokens and the limits it saw, once."""
        history, who = self.w.history, "w" if rec.phase == "write" else "r"
        if history.one("SELECT id FROM runs WHERE id = ?", run.transcript):
            return
        tokens = result.tokens
        role, model = ("writer", rec.writer) if who == "w" else ("cause" if rec.phase == "cause" else "reviewer", self.w.settings.role("reviewer")["model"])
        for row in logs.read_ending(agent.read_lines(run.transcript))["limits"]:
            history.put("limits", (now.timestamp(), *row))
        how = how or ("ok" if result.ok else "limit" if result.limit else "failed")
        history.put("runs", (run.transcript, rec.key, role, "claude", model, rec.proc_at or now.timestamp(), now.timestamp(),
                             tokens.fresh, tokens.reread, tokens.written, tokens.peak, tokens.steps,
                             "again" if rec.fixes else "first", how, json.dumps(tokens.sources)))
        # after the row that says it was counted: a cut here leaves the chart short, never doubled
        logs.add_run_tokens(history, now.timestamp(), who, tokens)
        rec.tokens += tokens.total

    def agent_run(self, rec, run_it, now):
        """The result of this phase's agent once it ended, else None. run_it starts one. A reached limit holds here."""
        if not self.adopt(rec, now):
            self.keep(rec, run_it(), now)
            return None
        if agent.running(rec.run):
            return None
        agent.stop(rec.run)  # what it left behind
        result = agent.result(rec.run, now)
        self.lane_was_ready(rec.run)
        self.count(rec, rec.run, result, now)
        if result.limit:
            if rec.phase == "write":
                rec.handoff = lanes.read_note(rec.key) or rec.handoff
                self.keep_work(rec)
            rec.hold = result.limit.timestamp()
            self.used_up(rec)
            self.span(rec, "h", now)
            self.w.record(rec.key, "is holding", now)
            self.save()
            return None
        if result.signed_out:
            raise Stop("signed out", first_line(result.text) or "Claude Code asks to sign in")
        return None if self.cut_off(rec, now) else result

    def lane_was_ready(self, run):
        """The project's command before a run failed: then no agent and no check began, and nothing is the change's fault."""
        if self.w.rules.before_lane and agent.exit_code(run) == agent.UNREADY:
            said = agent.read_lines(agent.beside(run.transcript, "err"))
            said = said[:said.index(agent.BEFORE_FAILED)] if agent.BEFORE_FAILED in said else said  # after that the last command speaks
            raise Stop("unready", next((line.strip() for line in reversed(said) if line.strip()), "") or self.w.rules.before_lane)

    def keep_work(self, rec):
        """Commits what is in the lane and copies it. What git cannot take is named in the record."""
        lanes.save(rec.key, self.main)
        if left := lanes.unsaved.pop(rec.key, None):
            self.w.record(rec.key, f"these could not be saved, because each is a project of its own or a file that nobody may read: {', '.join(left[:10])}", self.w.current())

    def cut_off(self, rec, now):
        """Whether the disk with the lanes went while this agent or check was at work. It then judged a folder that was not
        there, so it is made again, and nothing it said counts."""
        if not lanes.was_away(rec.proc_at):
            return False
        if rec.phase == "write":
            rec.handoff = lanes.read_note(rec.key) or rec.handoff
            self.keep_work(rec)
            if CUT_OFF not in rec.notes:
                rec.notes.append(CUT_OFF)
        self.used_up(rec)
        self.w.record(rec.key, "lost its folder for a while, so this turn is made again", now)
        self.save()
        return True

    def begin(self, rec, role, model, system, text, now, handoff_at=0, asks=None):
        folder = lanes.folder_of(rec.key)
        env = agent.lane_env(self.w.settings, folder)
        try:
            return agent.start(folder, text, model=model, system=prompts.read(system, settings.home()), env=env,
                               transcript=self.path(rec), chosen=self.w.settings, handoff_at=handoff_at, asks=asks)
        except SignedOut as e:
            raise Stop("signed out", e) from None

    def take(self, rec):
        number, _ = lanes.take(rec.key, self.main, clean=self.w.settings.public)
        if rec.lane != number:
            rec.lane = rec.last_lane = number
            self.save()

    def span(self, rec, kind, now, slot=None, note=""):
        """Closes what it was doing and, with a kind, opens what it does now. The same kind again changes nothing."""
        last = rec.spans[-1] if rec.spans else None
        if last and last[3] is None:
            if last[0] == kind and slot in (None, last[1]):  # a test can go from GitHub to this Mac
                return False
            last[3] = now.timestamp()
        if kind:
            rec.spans.append([kind, rec.lane if slot is None else slot, now.timestamp(), None, note])
        return bool(kind)

    @staticmethod
    def vouched(ticket):
        """Asked before every agent that reads the ticket: someone without write access may have changed it meanwhile."""
        if ticket.distrust:
            raise Stop("stopped", ticket.distrust)

    # ---- write
    def write(self, rec, ticket, now):
        if not self.adopt(rec, now):
            if why := self.cannot_start(rec):
                return why
            self.vouched(ticket)
            self.take(rec)
            rec.head = self.head(rec)
            if ticket.state != "started":
                try:
                    self.w.tracker.set_state(ticket, "started")
                except (Offline, SignedOut):
                    raise
                except Exception as e:  # its state is for people to read; the work does not need it
                    self.w.said_once(rec.key, f"the tracker would not mark it started: {first_line(str(e))}")
                self.w.wrote()
            lanes.drop_note(rec.key)  # already read into the record
            rec.writer = self.w.settings.writer_for(ticket, rec.after)
        if self.past_its_note(rec):
            return self.handed_over(rec, now)
        result = self.agent_run(rec, lambda: self.writer(rec, ticket, now), now)
        if not rec.hold and self.span(rec, "f" if rec.after else "w", now, note=f"By {rec.writer.title()}"):
            self.w.record(rec.key, page.BEGAN["f" if rec.after else "w"], now)
            self.save()
        if result:
            return self.written(rec, ticket, result, now)
        return self.at_work_here(rec, now)

    def writer(self, rec, ticket, now):
        saved = lanes.in_repo("log", "--format=%h %s", f"{self.main}..{lanes.branch(rec.key)}", "--", ok=(0, 128)).stdout \
            if self.head(rec) else ""
        text = brief.writer(ticket, self.w.rules, self.main, self.hear(rec, ticket), rec.notes, saved, rec.handoff, rec.failed, rec.points,
                            rec.cause if rec.after else "", rec.failures[:-1] if rec.after else (), whole := self.w.rules.check if self.long_check() else "",
                            sent_back=rec.sent_back, heard=not rec.denied)
        return self.begin(rec, "writer", rec.writer, "writer.md", text, now, self.w.settings.handoff_tokens, asks={
            "role": "" if "report" in ticket.labels else "write", "rule": "", "asks": {"points": brief.numbers(points.for_writer(rec.points))},
            "repair": bool(rec.after), "never": self.w.rules.never, "whole": whole, **self.around()})

    def around(self):
        return {"before": self.w.rules.before_lane, "after": self.w.rules.after_lane}

    def long_check(self):
        """Whether the project's check took more than three minutes the last times. Then no writer runs the whole of it."""
        rows = self.w.history.all('SELECT "end" - start AS took FROM spans WHERE kind = \'c\' AND "end" > start ORDER BY start DESC LIMIT 5')
        return bool(rows) and sorted(row["took"] for row in rows)[len(rows) // 2] > 180

    def past_its_note(self, rec):
        """Whether the writer was told to hand over and went on until its conversation was half as large again."""
        if not rec.proc or not agent.beside(rec.run.transcript, "handoff").exists() or not agent.running(rec.run):
            return False
        return loaded(agent.read_lines(rec.run.transcript)) > self.w.settings.handoff_tokens * 1.5

    def handed_over(self, rec, now):
        self.kill(rec, now)
        self.keep_work(rec)
        rec.handoffs, rec.handoff = rec.handoffs + 1, rec.handoff or "The writer before you was stopped because its conversation had become too long. Its work is on your branch."
        if rec.handoffs > self.w.settings.handoffs:
            raise Stop("handoffs")
        self.used_up(rec)
        self.w.record(rec.key, "was stopped after its note, and a fresh writer goes on", now)
        self.save()

    def hear(self, rec, ticket):
        """The comments on the issue and its pull request for a writer, who counts as having read them."""
        found = self.w.comments(ticket, rec.pr)
        known, rec.heard = rec.heard, [brief.mark(said) for *_, said in found]
        rec.denied = rec.denied and (known is None or all(brief.mark(said) in known for _, said in brief.trusted_ones(found)))
        return found

    def written(self, rec, ticket, result, now):
        """What the ended writer left, and what comes next."""
        left = lanes.read_note(rec.key)
        self.keep_work(rec)
        if not result.ok:
            rec.handoff = left or rec.handoff
            rec.crashes += 1
            if rec.crashes > CRASHES:
                raise Stop("died", first_line(result.text) or f"it ended with code {result.exit}")
            rec.later = now.timestamp() + (60, 300)[rec.crashes - 1]  # what made it crash may pass
            self.used_up(rec)
            return self.save()
        if left:
            rec.handoffs, rec.handoff = rec.handoffs + 1, left
            if rec.handoffs > self.w.settings.handoffs:
                raise Stop("handoffs")
            self.used_up(rec)
            return self.save()
        given = {one["n"] for one in points.for_writer(rec.points)}
        report = brief.read_report(result.text, given)
        head, denied = self.head(rec), False
        points.words(rec.points, report.points)
        for kind, new in (("part", report.not_done), ("look", report.not_checked)):
            for one in new or ():
                points.left(rec.points, kind, one)
        rec.report = report.text
        if rec.after and head == (rec.sent_from or rec.head):
            denied = not rec.denied and points.denied(rec.points)
            cannot = points.still(rec.points, "part") and not points.back(rec.points)  # it says so of each part that is missing, and that is the owner's to decide
            if not (denied or cannot or report.nothing) and head == rec.head:
                return self.changed_nothing(rec, now)
        if "report" in ticket.labels:
            if not report.text.strip():
                raise Stop("died", "its report is empty")
            self.comment_once(ticket, f"Report from {NAME}:\n\n{brief.clipped(report.text, 60_000)}")
            raise Stop("report")
        changes = lanes.changes(rec.key, self.main)
        if not changes and not rec.pr:
            if report.nothing and not points.unbuilt(rec.points):
                raise Stop("nothing")  # which closes the issue, so it has to be said and is never guessed
            raise Stop("blocked", first_line(report.text) or "it did not say why")
        rec.lines = sum(changes.values())
        fresh = [one for one in points.unbuilt(rec.points) if one["n"] not in given]  # one that it was sent for, and that it left, had its turn
        if fresh and not rec.second and not rec.after and not points.settled(rec.points, "part"):
            rec.second, rec.handoff, rec.crashes = True, "", 0
            rec.notes.append(f"{BUILD} The rest is on your branch.")
            self.used_up(rec)
            return self.save()
        rec.failed, rec.after, rec.notes, rec.handoff, rec.crashes, rec.idle = "", "", [], "", 0, denied  # which changed nothing either
        if denied:  # a review of the same commit, because only a reviewer can say that the one before was wrong
            rec.denied, rec.blocked = True, ""
            self.w.record(rec.key, "its writer says why there is no fault, so one more review looks at the same change", now)
        rec.ran_on, rec.ran = head, self.ran_by_writers(rec)
        self.used_up(rec)
        self.turn_to(rec, "publish", now)
        self.save()

    def changed_nothing(self, rec, now):
        """A repair that left the code as it was. The same check or review would only fail again, so one more writer hears of it,
        and that one is no fix round. After a second one the writer's own words end the run."""
        report, words = brief.read_report(rec.report), next((one["word"] for one in points.back(rec.points) if one["word"]), "")
        said = brief.clipped(report.nothing or words or report.cause or first_line(report.text) or "nothing", 600)
        if rec.idle:
            raise Stop("blocked", f"two repairs changed nothing. The last one said: {said}")
        rec.idle = True
        rec.notes.append(f"The last repair changed nothing, so the same failure would come again. It said: {said}. Look at the failure with fresh eyes.")
        self.used_up(rec)
        self.turn_to(rec, "write", now)
        self.save()

    def ran_by_writers(self, rec):
        """What this issue's writers built and tested on the code as it is now, so that a reviewer does not do it again. It
        only saves time, so a record that reads in no way we know holds up nothing."""
        changed = lanes.last_change(rec.key, self.main)
        try:
            said = [one for n in range(rec.n + 1) for one in agent.long_commands(self.path(rec, n), changed)]
        except (AttributeError, KeyError, TypeError, ValueError):
            return ""
        return "\n\n".join(f"$ {brief.clipped(command, 1000, end=True)}\n{'' if well else 'It ended with an error.'}\n"
                           f"{brief.clipped(text, 1500, end=True)}" for command, well, text in said[-5:])

    def comment_once(self, ticket, text):
        if not any(same(said, text) for *_, said in self.w.tracker.comments(ticket)):
            self.w.comment(ticket, text)

    # ---- publish
    def fetch(self):
        """Brings main and the branches as GitHub has them into the copy."""
        try:
            with self.w.app.push_env() as env:
                lanes.update(self.w.app.push_url, self.main, env)
        except lanes.LaneError as e:
            if REFUSED.search(str(e)):
                raise
            raise Offline(f"GitHub is not answering: {first_line(str(e))}") from None

    def sync(self, rec):
        """The branch's commit, with what was added to it on GitHub."""
        self.fetch()
        lanes.catch_up(rec.key)
        return self.head(rec)

    def publish(self, rec, ticket, now):
        head = self.sync(rec)
        if not lanes.changes(rec.key, self.main):
            if rec.pr or rec.fixes:
                raise Stop("blocked", "the last repair took the whole change away")
            raise Stop("nothing")
        if not self.bring_main(rec):  # so the check is of what goes in. A conflict is settled when the review is over
            head = self.head(rec)
        if lanes.head(f"refs/remotes/origin/{lanes.branch(rec.key)}") != head:
            self.push(rec, head)
        before, rec.pr = rec.pr, self.w.host.open_pull_request(rec.key, ticket.title, self.pull_body(rec, ticket))
        if rec.pr != before:
            rec.sent_commit = ""  # for a new pull request GitHub tests the same commit again
        self.went_out(rec, head, now)
        self.w.wrote()
        # GitHub checks it on a machine of its own, so the review runs meanwhile, and one repair is for both
        self.turn_to(rec, "review" if self.w.host.has_checks() and self.w.rules.reviews != "none" else "check", now)
        self.save()

    def bring_main(self, rec):
        """Merges main into the branch. Returns the conflicting files, and then changed nothing."""
        try:
            return lanes.merge_main(rec.key, self.main)
        except lanes.LaneError as e:
            raise Stop("base", e) from None

    def push(self, rec, head):
        branch, runs = lanes.branch(rec.key), self.for_github(rec)
        if runs and not same_change(rec.push_ok, head, self.main):
            rec.asked = head
            raise Stop("approve push", ", ".join(runs))
        try:
            with nullcontext(github.owner_push_env()) if runs else self.w.app.push_env() as env:
                lanes.push(rec.key, self.w.app.push_url, env)
        except lanes.LaneError as e:
            if not REFUSED.search(str(e)):
                raise Offline(f"GitHub is not answering: {first_line(str(e))}") from None
            if not runs:
                raise
            raise Stop("merge refused", f"GitHub would not take the push, so push the branch {branch} by hand from "
                                        f"{lanes.repo()}") from None
        lanes.in_repo("update-ref", f"refs/remotes/origin/{branch}", head)
        self.pushed[head] = self.w.current().timestamp()

    def push_commit(self, name, commit):
        """A commit of the merge line, as a branch of its own. A LaneError is a no from GitHub."""
        try:
            with self.w.app.push_env() as env:
                lanes.push(name, self.w.app.push_url, env, commit)
        except lanes.LaneError as e:
            if REFUSED.search(str(e)):
                raise
            raise Offline(f"GitHub is not answering: {first_line(str(e))}") from None
        lanes.in_repo("update-ref", f"refs/remotes/origin/{name}", commit)
        self.pushed[commit] = self.w.current().timestamp()

    def pull_body(self, rec, ticket):
        """No closing word and no live mention: the ticket is closed by the belt, and nobody is pinged."""
        review = " ".join(filter(None, (said_too(rec, 100, points.MOST), decided(rec)))) if rec.reviewed or rec.by_hand else ""  # all of it: nobody is told anywhere else
        report, review = (brief.clipped(said, most).replace("```", "'''") for said, most in ((rec.report, 8000), (review, 40_000)))  # GitHub takes 65,536 letters
        link = ticket and ticket.url or shown(rec.key)
        return (f"Issue: {link}\n\nThe writer's report:\n\n```\n{report}\n```\n"
                + (f"\nThe reviewer says too:\n\n```\n{review}\n```\n" if review else ""))

    # ---- check
    def check(self, rec, ticket, now):
        head = self.head(rec)
        if rec.proc or rec.local_failed or rec.here == head or agent.find(self.path(rec)):
            return self.local_check(rec, now)
        if rec.checked == head:
            self.turn_to(rec, "review", now)
            return self.save()
        if self.fit(lanes.changes(rec.key, self.main), self.w.rules.no_check) and not self.w.host.has_checks():
            return self.passed(rec, head, now, NO_NEED)
        if not self.w.host.has_checks():
            return self.local_check(rec, now)
        pr = self.w.pull(rec.key)
        if not pr or pr.state != "OPEN":
            return
        if self.span(rec, "c", now, slot=0):
            self.save()
        if pr.head != head:
            branch = lanes.branch(rec.key)
            if self.sync(rec) != lanes.head(f"refs/remotes/origin/{branch}"):  # what is here never went out, or was joined with a commit from there
                self.turn_to(rec, "publish", now)
                self.save()
            elif lanes.head(f"refs/heads/{branch}") == head:
                self.w.wrote()  # GitHub shows an older commit than it was given
            return
        self.went_out(rec, head, now)  # for one that somebody else pushed
        paths = lanes.changes(rec.key, self.main)
        word, said, untested = self.github_says(pr, paths, rec.sent, now)
        if word == "none" and (pr.mergeable == "CONFLICTING" or lanes.conflicts(head, lanes.head(f"refs/heads/{self.main}"))):  # GitHub starts none for such a change
            self.fetch()
            if files := self.bring_main(rec):
                raise Stop("conflict", ", ".join(files))
            self.turn_to(rec, "publish", now)  # what GitHub could not join, git here could
            self.save()
        elif word == "pass":
            self.passed(rec, head, now, said, untested)
        elif word == "here":
            rec.here = head
            return self.local_check(rec, now)
        elif word == "late":
            raise Stop("check late", self.w.settings.check_minutes)
        elif word == "broken":
            return self.unfinished(rec, now, "GitHub canceled it or ran out of time")
        elif word == "fail":
            names, why, text = self.failed_there(head)
            if self.main_fails(rec, names, head, text) is None:
                return self.w.mainline.proof()
            lanes.reset(rec.key, self.main)  # the next writer starts from what was checked, with main in it
            points.failed(rec.points, why, text)
            self.sent_back(rec, "check", why, now)
        else:
            waits = self.waits_there(word, pr, head, paths, rec.sent, now)
            if not waits:
                return self.unfinished(rec, now, "GitHub started no test for it")
            return self.ask_again(rec, now) if waits.kind == "hold" and self.overdue(rec, now) else waits

    def went_out(self, rec, commit, now):
        """Keeps when GitHub got this commit."""
        if rec.sent_commit != commit:
            rec.sent, rec.sent_commit = now.timestamp(), commit
            self.save()

    def see_tests(self):
        """Asked at each reading of GitHub: a change that merged shows no test any more."""
        began = [self.pushed[pull.head] for pull in self.w.prs.values() if pull.head in self.pushed and pull.checks not in ("", "elsewhere")]
        self.tests_until = max([self.tests_until, *began])

    def waits_there(self, word, pull, commit, paths, sent, now, known=False):
        """What a change waits for whose test on GitHub is not over, or None when GitHub started none because of the change itself, or lost it: a later
        commit has one. Else no agent can do anything about it. known: as for `awaits`."""
        if word == "waiting":
            return Proof("test", "Being tested on GitHub", self.tested_until(pull, sent))
        if word == "expected":
            return self.awaits(pull.expected, pull.tested.timestamp() if pull.tested else sent, now, known)
        if now.timestamp() < sent + MOMENT:
            return Proof("moment", "Its test starts in a moment", sent + MOMENT)
        its_own = any(map(RUN_BY_GITHUB.match, paths)) or SKIPS.search(lanes.in_repo("log", "-1", "--format=%B", commit, "--").stdout)
        return None if its_own or self.tests_until > sent else Proof("hold", "GitHub has started no test yet", tell=NO_TEST)

    def awaits(self, names, since, now, known=False):
        """The proof of a change whose tests ended well, and for which GitHub waits for a status that nobody reported. since: when the last test ended.
        known: this change waited in vain before, so no time is given to it again."""
        what = page.and_list([f"“{name}”" for name in names]) or "one more status"
        if not known and now.timestamp() < since + REPORTED:
            return Proof("moment", f"GitHub waits for {what}", since + REPORTED)
        return Proof("hold", f"GitHub waits for {what}", tell=(
            f"GitHub waits for {what}", f"The rules of {self.main} ask for it before a merge, and nobody reported it. The changes go on by themselves when it comes, and other "
                                        "changes go first. If nothing reports it any more, take it out of the rules."))

    def overdue(self, rec, now):
        """Whether GitHub is asked again for a change that holds for it: it is time, or somebody stopped the change and started it again."""
        by_hand = not rec.asks and rec.started > rec.sent + MOMENT
        return by_hand or rec.asks < ASKS and now.timestamp() >= rec.sent + ASK_AFTER * 2 ** rec.asks

    def ask_again(self, rec, now):
        rec.asks += 1
        self.send_again(rec, now, "GitHub keeps it waiting")

    def tested_until(self, pull, sent):
        """When a test on GitHub that has not ended is too old to wait for. It counts from its own start."""
        return (pull.testing.timestamp() if pull.testing else sent) + self.w.settings.check_minutes * 60

    def github_says(self, pull, paths, sent, now):
        """(one word, what the test printed, why nothing was tested) for the commit of this pull request. pass, fail, broken: it ended. waiting: one is queued
        or runs, late: for too long. expected: all ended well, and GitHub waits for one more that nobody reported. none: none was started yet. here: none comes
        from there, so this Mac has to make one."""
        said = pull.checks
        if said == "skipped" or said in ("", "elsewhere") and now.timestamp() >= sent + MOMENT:  # no workflow of the project ran, as with a path filter
            if self.fit(paths, self.w.rules.no_check):
                return "pass", NO_NEED, ""
            if self.w.rules.check:
                return "here", "", ""
            if said or not self.w.host.starts_for(paths):
                why = SKIPPED if said == "skipped" else ELSEWHERE if said else NONE_STARTED
                return "pass", f"{why}. Test the change yourself.", why
        if said in ("", "elsewhere"):
            return "none", "", ""
        if said == "waiting":
            return "late" if now.timestamp() >= self.tested_until(pull, sent) else "waiting", "", ""
        return said, "\n\n".join(f"{name}\n{log}" for name, log in self.w.host.passing_checks(pull.head)) if said == "pass" else "", ""

    def failed_there(self, head):
        """(the names of GitHub's checks that failed on this commit, that they did in words, what they printed)."""
        found = self.w.host.failing_checks(head)
        names = [name for name, _ in found]
        return set(names), f"{', '.join(names) or 'a check on GitHub'} failed", brief.telling("\n\n".join(f"{name}\n{log}" for name, log in found), 12_000)

    def unfinished(self, rec, now, why):
        """GitHub did not end its check, or never began it. That says nothing of the change, so GitHub gets an empty commit to test, one time, and no writer
        is sent."""
        if rec.nudged:
            raise Stop("check broken", f"{why}, two times")
        rec.nudged += 1
        self.send_again(rec, now, why)

    def send_again(self, rec, now, why):
        lanes.reset(rec.key, self.main)
        lanes.nudge(rec.key)
        self.w.record(rec.key, f"{why}, so its check is asked for again", now)
        self.turn_to(rec, "publish", now)
        self.save()

    @staticmethod
    def fit(paths, patterns):
        """Whether these are only files that the project named."""
        return bool(patterns) and all(settings.in_list(path, patterns) for path in paths)

    def passed(self, rec, head, now, said, untested=""):
        self.tested(rec, head, said, untested)
        self.turn_to(rec, "review", now)
        self.span(rec, "", now)
        self.save()

    def local_check(self, rec, now):
        if rec.local_failed and not rec.proc:
            return self.after_failed(rec, now)
        if not self.adopt(rec, now):
            command = self.w.rules.check
            if not command:
                raise Stop("check broken", "the project has no check command any more")
            slot, before = self.check_slot(rec)
            if not slot:
                return Proof("other", "Waits for a place to test", on=before)
            if why := self.cannot_start(rec):
                return why
            self.take(rec)
            lanes.reset(rec.key, self.main)  # exactly what will be pushed, nothing left lying about
            folder = lanes.folder_of(rec.key)
            rec.head, rec.slot = self.head(rec), slot
            self.span(rec, "c", now, slot=slot)
            self.save()
            env = agent.lane_env(self.w.settings, folder)
            self.keep(rec, agent.spawn(["/bin/sh", "-c", command], folder, env, self.path(rec), self.w.settings, **self.around()), now)
            return self.at_work_here(rec, now)
        run = rec.run
        if agent.running(run):
            if self.at_work(rec, now) >= self.w.settings.check_minutes * 60:
                agent.stop(run)
                raise Stop("check late", self.w.settings.check_minutes)
            return self.at_work_here(rec, now)
        if self.cut_off(rec, now):
            agent.stop(run)
            return
        word, said = self.check_said(run)
        if word == "cut":  # by a restart of the Mac for one
            rec.crashes += 1
            if rec.crashes > CRASHES:
                word, said = "broken", "it was cut off three times"
        if word in ("broken", "unready"):
            self.not_tested(word, said)
        head = rec.head
        self.used_up(rec)
        if word == "pass":
            self.passed(rec, head, now, said)
        elif word == "cut":
            self.save()
        elif rec.again != head and (self.of_this_mac(said) or lanes.built_before(folder := lanes.folder_of(rec.key), rec.first)):
            rec.again = head  # once more, with nothing in the lane that an earlier issue built
            lanes.clean_build(folder)
            self.w.record(rec.key, "its check failed in a way that can come from this Mac, so it runs once more", now)
            self.save()
        else:
            rec.local_failed = [head, said]
            self.save()
            return self.after_failed(rec, now)

    def check_said(self, run):
        """(one word, what it printed) of a check that ended on this Mac: pass, fail, cut, broken when it could not run, or unready."""
        agent.stop(run)  # what it left behind
        code = agent.exit_code(run)
        try:
            self.lane_was_ready(run)
        except Stop as e:
            return e.name, e.detail
        said = brief.telling("\n".join(agent.read_lines(agent.beside(run.transcript, "err")) + agent.read_lines(run.transcript)))
        if code in (126, 127):
            return "broken", first_line(said) or "the command was not found"
        return "cut" if code is None else "fail" if code else "pass", f"`{self.w.rules.check}` ended with code {code}\n{said}"

    def not_tested(self, word, said):
        raise Stop("unready", said) if word == "unready" else Stop("check late", self.w.settings.check_minutes) if word == "late" else Stop("check broken", said)

    def after_failed(self, rec, now):
        """The project's own check failed here. Whether main fails it too may have to be found out first."""
        head, said = rec.local_failed
        if self.main_fails(rec, set(), head, said) is not None:
            rec.local_failed = []
            points.failed(rec.points, "the check failed", said)
            return self.sent_back(rec, "check", "the check failed", now)
        return self.w.mainline.proof()

    def main_fails(self, rec, names, head, said):
        """False when main passes what this change fails, None while that is being found out. When main fails it too, the run ends:
        no writer of this issue can repair it. It is asked from the second failure on, of this change or of any on the same main."""
        base = lanes.in_repo("merge-base", f"refs/heads/{self.main}", head, ok=(0, 1)).stdout.strip()
        others = any(r is not rec and r.failed_on == base for r in self.records.values())
        rec.failed_on, command = base, self.w.rules.check
        if not base or rec.key in self.w.remembered()["mends"] or not (rec.failures or others):
            return False
        if names and (known := self.w.host.failed_on(base)) is not None:
            fails = bool(names & known)
        elif not command:
            return False
        elif (passed := self.w.mainline.result(base, command)) is None:
            self.w.mainline.ask(base, command)
            self.save()
            return None
        else:
            fails = not passed
        if fails:
            rec.failed, rec.local_failed = said, []
            raise Stop("main broken", ", ".join(sorted(names)) or f"`{command}`")
        return False

    def of_this_mac(self, said):
        own = [words.strip().lower() for words in self.w.rules.broken.split(",") if words.strip()]
        return bool(MACHINE.search(said)) or any(words in said.lower() for words in own)

    def tests_here(self, rec):
        """Whether this Mac tests the commit at the head of its branch, and not GitHub."""
        return not self.w.host.has_checks() or bool(rec.here) and rec.here == self.head(rec)

    def check_slot(self, rec):
        """(the check's number, the issues before it). The number is 0 while it waits its turn: the merge line first, and then as they came. One that
        waits for a lane as well is not before one that has its lane: they would wait for each other."""
        others = [r for r in self.records.values() if r is not rec and r.active and r.phase == "check" and not r.proc and not r.local_failed and self.tests_here(r)]
        ahead = [r.key for r in others if lanes.folder_of(r.key) and (r.since, r.key) < (rec.since, rec.key)]
        ahead += list(self.w.line.group["keys"])[:1] if self.w.line.wants_place() else []
        free, at_work = self.places()
        return free[len(ahead)] if len(ahead) < len(free) else 0, (*at_work, *ahead)

    def places(self):
        """(the numbers of the free places for a test on this Mac, the issues whose tests have the others)."""
        taken = {r.slot: (r.key,) for r in self.records.values() if r.active and r.phase == "check" and r.proc and agent.running(r.run)}
        if self.w.line.run():
            taken[self.w.line.group["test"]["place"]] = tuple(self.w.line.group["keys"])
        return [n for n in range(1, self.w.settings.checks + 1) if n not in taken], tuple(key for keys in taken.values() for key in keys)

    def sent_back(self, rec, after, why, now):
        """A fix round, while there is one left. The open points say what is to be repaired."""
        head, back = self.head(rec), points.back(rec.points)
        # an agent looked for the cause already, when nothing new sends back this same change
        looked = bool(rec.failures) and rec.failures[-1][0] == after and same_change(rec.sent_from, head, self.main) and all(one["seen"] or one["by"] == "check" for one in back)
        rec.failed, rec.after, rec.sent_from = why, after, head  # a repair can take more than one writer
        self.span(rec, "", now)
        rec.idle, rec.cause = rec.idle and looked, rec.cause if looked else ""
        rec.failures = [*rec.failures, [after, f"{why}\n\n{brief.listed(back, 5000)}"[:6000]]][-6:]
        if rec.fixes >= self.w.settings.fix_rounds + rec.granted:
            raise Stop("fix rounds", why)
        rec.fixes += 1
        self.turn_to(rec, "write" if looked else "cause", now)
        self.save()

    # ---- the cause of a failure, before its repair
    def find_cause(self, rec, ticket, now):
        """One agent that looks why the change was sent back and repairs nothing. A repair without that tends to treat a sign, and
        then the next check or review finds the next one. When it cannot say, the writer looks for itself."""
        if not self.adopt(rec, now):
            if why := self.cannot_start(rec):
                return why
            self.vouched(ticket)
            self.take(rec)
            lanes.reset(rec.key, self.main)
        result = self.agent_run(rec, lambda: self.begin(
            rec, "reviewer", self.w.settings.role("reviewer")["model"], "cause.md",
            brief.cause(ticket, self.w.rules, [*rec.failures[:-1], [rec.after, rec.failed]], rec.points, self.w.comments(ticket, rec.pr)), now,
            asks={"never": self.w.rules.never, **self.around()}), now)
        if not rec.hold and self.span(rec, "f", now, note="Looks for the cause"):
            self.w.record(rec.key, "is looked at for the cause of the failure", now)
            self.save()
        if not result:
            return self.at_work_here(rec, now)
        lanes.reset(rec.key, self.main)
        self.used_up(rec)
        rec.cause = brief.read_cause(result.text) if result.ok else ""
        self.span(rec, "", now)
        self.turn_to(rec, "write", now)
        self.save()

    # ---- review
    def review(self, rec, ticket, now):
        head = self.head(rec)
        if not self.adopt(rec, now):
            if self.w.rules.reviews == "none" or self.fit(lanes.changes(rec.key, self.main), self.w.rules.no_review) and self.w.history.last_merges()["broke"] < TOO_MANY_BROKE:
                points.believe(rec.points)
                rec.reviewed = head
            if same_change(rec.reviewed, head, self.main) and not points.blocking(rec.points):  # else a review has to settle that
                self.turn_to(rec, "merge" if rec.checked == head else "check", now)
                return self.save()
            if same_change(rec.blocked, head, self.main):  # a second review could only pass it by chance
                rec.head = head
                return self.judged(rec, now)
            if why := self.cannot_start(rec):
                return why
            self.vouched(ticket)
            self.take(rec)
            lanes.reset(rec.key, self.main)
            rec.head = head
            self.save()
        if rec.proc and self.at_work(rec, now) >= REVIEW_MINUTES * 60 and agent.running(rec.run) and (
                not agent.testing(rec.run) or self.at_work(rec, now) >= REVIEW_MINUTES * 120):
            self.kill(rec, now)
            rec.lacked = f"it was not done after {REVIEW_MINUTES} minutes"
            raise Stop("no verdict")
        result = self.agent_run(rec, lambda: self.reviewer(rec, ticket, now), now)
        if not rec.hold and self.span(rec, "r", now):
            self.save()
        if not result:
            return self.at_work_here(rec, now)
        folder = lanes.folder_of(rec.key)
        try:
            if not result.ok:
                raise brief.NoVerdict("it ended before it gave one")
            asks, old = self.asks_given(rec, folder)
            review = brief.verdict(result.text, self.w.rules.review, asks)
        except brief.NoVerdict as e:
            rec.lacked = str(e)
            raise Stop("no verdict") from None
        pr = self.w.pull(rec.key)
        # GitHub's check failed on the same commit, so one writer repairs both
        failed = rec.checked != rec.head and pr and pr.head == rec.head and pr.checks == "fail" and self.failed_there(rec.head)
        self.keep_proof(rec, folder, review)
        lanes.reset(rec.key, self.main)  # whatever it wrote or committed is dropped
        self.used_up(rec)
        rec.lacked, rec.screens, rec.unasked = "", review.screens, review.unasked
        points.answered(rec.points, review.points)  # before what is new, which can have the same words
        for f in review.findings:
            points.add(rec.points, "wrong", "review", f.title, f.blocks, f.before, **f.proof)
        unproven = [f"{one} (the review named it without a proof)" for one in review.dropped]
        for kind, new in (("part", review.missing), ("yes", review.needs), ("look", review.unchecked + unproven)):
            for one in new:
                points.add(rec.points, kind, "review", one)
        if failed:
            points.failed(rec.points, failed[1], failed[2])
        if rec.spans and rec.spans[-1][0] == "r":
            rec.spans[-1][4] = said_too(rec)  # the page shows it under this step, merged or not
        if old and not (review.blocking or review.missing) and (points.blocking(rec.points) or points.still(rec.points, "part")):
            return self.save()  # nobody asked it about these, so one more review of the same commit answers for them
        self.judged(rec, now)

    def judged(self, rec, now):
        """The open points say where the commit goes that was looked at: back to a writer, or on."""
        # a part goes back while there are rounds, and not when a writer says that it cannot build it: then the owner decides
        back = points.blocking(rec.points) or [one for one in points.back(rec.points) if one["kind"] == "part" and rec.fixes < self.w.settings.fix_rounds + rec.granted]
        if back:
            rec.blocked = rec.head
            why = "the review blocked it" if back[0]["blocks"] else "the review found a part of the issue that is not built"
            return self.sent_back(rec, "review", f"{why}: {points.plain(back[0]['says'])}", now)
        rec.reviewed, rec.blocked = rec.head, ""
        self.turn_to(rec, "merge" if rec.checked == rec.head else "check", now)
        self.span(rec, "", now)
        self.w.record(rec.key, "passed its review", now)
        self.save()

    def reviewer(self, rec, ticket, now):
        base = lanes.in_repo("merge-base", self.main, lanes.branch(rec.key)).stdout.strip()
        passed = rec.check_said if rec.checked == rec.head else ""
        ran = rec.ran if same_change(rec.ran_on, rec.head, self.main) else ""
        asks = brief.Asks(tuple(headings(ticket.body)), brief.numbers(points.for_review(rec.points)), bool(points.settled(rec.points, "part")), change.visible(rec.key, self.main),
                          change.tests_gone(rec.key, self.main), change.gate(rec.key, self.main, self.w.rules))
        text = brief.reviewer(ticket, self.w.rules, base, self.w.comments(ticket, rec.pr), passed, ran, rec.points, asks, rec.lacked,
                              running=not passed and self.w.host.has_checks())
        return self.begin(rec, "reviewer", self.w.settings.reviewer_for(ticket), "reviewer.md", text, now,
                          asks={"role": "review", "rule": self.w.rules.review, "asks": asdict(asks), "repair": False, "never": self.w.rules.never, **self.around()})

    # ---- lanes
    def has_lane(self, rec):
        """Whether it has a lane or can take a free one."""
        return bool(lanes.folder_of(rec.key)) or len(lanes.holders()) < self.w.settings.lanes

    def wants_lane(self, rec):
        """Whether it holds a lane, or takes the next free one. The belt starts nothing new while there are as many of these as lanes."""
        return bool(rec.lane or rec.proc or rec.phase in ("write", "cause", "review") or rec.phase == "check" and self.tests_here(rec))

    def asks_given(self, rec, folder):
        """(what this reviewer was asked for, as it was then: the issue can have changed since, whether a version before 0.3.0 asked it, which had no list of points)."""
        path, known = agent.beside(rec.run.transcript, "asks"), {f.name for f in fields(brief.Asks)}
        box = json.loads(path.read_text()).get("asks", {}) if path.exists() else {}
        old = "of_issue" in box and "points" not in box
        without = bool(box.get("not_done") or box.get("let_go")) if old else box.get("without") is True
        return brief.Asks(**{**{name: tuple(value) if isinstance(value, list) else value for name, value in box.items() if name in known}, "without": without, "folder": str(folder or "")}), old

    def keep_proof(self, rec, folder, review):
        """Copies the pictures beside the transcript, and keeps the small files that show a fault with it, before the lane is cleaned: with
        each fault whose command names the file, or with the first one when none does. One that is too long is kept without its text, so that nobody is told to run it.
        This program can read what a run in a lane cannot, and what it keeps goes into briefs and issues. So it takes nothing through a link that leaves the lane."""
        kept, proven = [], sorted(review.findings, key=lambda f: (not f.blocks, f.severity))
        lies_in_lane = lambda file: folder.resolve() in file.resolve().parents
        for n, (name, shows) in enumerate(review.screens, 1):
            path = Path(self.path(rec)).with_suffix(f".{n}{Path(name).suffix[:5]}")
            with suppress(OSError):
                if lies_in_lane(folder / name):
                    shutil.copyfile(folder / name, path)
                    kept.append([str(path), shows])
        review.screens = kept
        for file in sorted((folder / "review-proof").rglob("*")) if proven else ():
            if lies_in_lane(file) and file.is_file() and not file.is_symlink() and "before" not in file.parts:
                with suppress(OSError, UnicodeDecodeError), file.open("rb") as inside:
                    name, head = str(file.relative_to(folder)), inside.read(4001)
                    text, named = "" if len(head) > 4000 else head.decode("utf-8"), [f for f in proven if name in f.command and b"\0" not in head]  # no picture, which a command makes
                    for f in named or (proven[:1] if text else []):
                        fits = sum(len(text) for _, text in f.files) + len(text) <= 6000
                        if fits or named:
                            f.files.append((name, text if fits else ""))

    # ---- the merge. The line (line.py) tests and merges it. Here is what one change has to be for that
    def approved(self, rec):
        """Whether the owner said yes to it as it is."""
        return same_change(rec.merge_ok, self.head(rec), self.main)

    def finished(self, rec):
        """Whether nothing is left of it but its merge. Main can have come in since its test: the line tests that."""
        head = self.head(rec)
        return bool(head) and same_change(rec.checked, head, self.main) and same_change(rec.reviewed, head, self.main) and not (
            rec.result.startswith("conflicts with") or rec.notes or rec.failed or points.blocking(rec.points) or points.still(rec.points, "part"))

    def is_in(self, rec):
        return lanes.is_ancestor(self.head(rec), f"refs/heads/{self.main}")

    def for_github(self, rec):
        """What it changes of what GitHub runs. The App may not push that, so the owner's own sign-in does."""
        return sorted(p for p in touched(rec.key, self.main) if RUN_BY_GITHUB.match(p))

    def ask_first(self, rec, ticket, head, now):
        """Ends the run with the owner's question when this merge is theirs to make and they did not say yes yet. A pull
        request that somebody merged or closed on GitHub asks nothing. Nothing merges with a part or a yes that is open."""
        if (points.still(rec.points, "part", "yes") or not self.approved(rec)) and (why := self.why_ask(rec, ticket)):
            self.merge_ended(rec, ticket, self.w.host.ended(self.w.host.own(rec.pr), head), now)
            if rec.result:
                return
            rec.asked = head
            raise Stop("approve part" if points.still(rec.points, "part") else "approve", why)

    def merge(self, rec, ticket, now):
        """Whether it may stand in the merge line, looked at in each sweep and right before the merge. What takes it out of the line is seen at once: a merge
        by somebody else, a new commit, a conflict with the main branch, and a question to the owner."""
        lanes.catch_up(rec.key)
        head, pull = self.head(rec), self.w.pull(rec.key)
        if self.is_in(rec) or pull and pull.number == rec.pr and pull.state != "OPEN":
            own = self.w.host.own(rec.pr)
            if own["state"] == "open" and now.timestamp() < rec.acted + MOMENT:
                return Proof("moment", "Merged, and GitHub closes its pull request", rec.acted + MOMENT)  # its branch must stay until then
            return self.merge_ended(rec, ticket, ("merged", "") if self.is_in(rec) else self.w.host.ended(own, head), now)
        if points.blocking(rec.points) or not same_change(rec.reviewed, head, self.main):  # as when someone added a commit: check and review it
            self.turn_to(rec, "publish", now)
            return self.save()
        if files := lanes.conflicts(head, lanes.head(f"refs/heads/{self.main}")):
            raise Stop("conflict", ", ".join(files))
        self.ask_first(rec, ticket, head, now)

    def tested(self, rec, head, said, untested=""):
        """The test of this commit ended well. untested: why nothing was tested, though nothing failed."""
        if RAN_NONE.search(said) and not RAN_SOME.search(said):
            said, untested = f"It ended well and ran 0 tests, so it shows nothing about the change. Test the change yourself.\n{said}", NO_TESTS
        points.passed(rec.points, tested=not untested and said != NO_NEED)
        if untested:
            points.add(rec.points, "look", "check", untested)
        rec.checked, rec.check_said = head, said
        self.w.record(rec.key, "passed its check", self.w.current())

    def back_from_line(self, rec, head, word, said, here, now):
        """Its test in the line did not end well. What comes of that is for the step that also has the first test of a change."""
        if here and word != "fail":
            return self.attempt(rec, now, lambda: self.not_tested(word, said))
        rec.local_failed = [head, said] if here else []
        self.turn_to(rec, "check", now)
        self.save()

    def merge_ended(self, rec, ticket, outcome, now):
        if outcome and outcome[0] == "refused":
            raise Stop("merge refused", outcome[1])
        if outcome:
            self.settle(rec, ticket)
            self.end(rec, now, "merged")

    def settle(self, rec, ticket):
        """The change is in, so nothing stays open: a proven fault becomes an issue of its own, and the pull request says the rest. After a
        cut it is done again, and what was filed is not filed twice."""
        if rec.by_hand:
            points.believe(rec.points, by_hand=True)  # no review looked at what the last writer did
        for one in sorted(points.still(rec.points, "wrong"), key=lambda one: (one["proof"].get("severity", ""), not one["blocks"])):
            if one["by"] != "check":  # without a place, as in a list that was damaged, it is only told
                key = self.w.file_fault(rec, one, ticket) if one["proof"].get("file") else ""
                points.close(one, "filed" if key else "told", key)
                self.save()
        points.agreed(rec.points)
        if said_too(rec) or decided(rec):  # not before the merge: a check can start again at an edit
            with suppress(github.Refused):
                self.w.host.update(rec.pr, (ticket or rec).title, self.pull_body(rec, ticket))
        points.merged(rec.points)

    def why_ask(self, rec, ticket=None):
        """The sentence the owner reads when this merge is theirs to make, or ""."""
        mine, why = self.w.settings, ""
        if ticket and not self.w.tracker.given(ticket):
            why = "It was taken out of ready while an agent worked on it."
        elif ticket and ticket.labels & {label.lower() for label in mine.ask_labels}:
            why = "You asked to see this one before it merges."
        elif mine.merge == "ask":
            why = "You approve every merge."
        elif rec.sent_back:
            why = "You sent it back, so you see it once more."
        elif found := self.important(rec, every=mine.merge == "auto" and not mine.public):
            why = f"It changes {few(found, 1)}, which always asks first."
        rec.reason = why
        return said_too(rec, own=(missing(rec), why)) if why or points.still(rec.points, "part", "yes") else ""

    def important(self, rec, every):
        """The files of this change that ask before a merge."""
        return sorted(path for path in lanes.changes(rec.key, self.main)
                      if self.w.rules.asks(path, lambda: lanes.changed_lines(rec.key, self.main, path), every))

    # ---- the end of a run
    def stop(self, key, why, now):
        rec = self.records.get(key)
        if rec and rec.active:
            rec.stopping = why
            self.save()
            self.finish_stop(rec, now)

    def finish_stop(self, rec, now):
        self.kill(rec, now)
        self.end(rec, now, "stopped", rec.stopping)

    def end(self, rec, now, name, detail=""):
        """Saving the result is the step that counts; the rest is `close`, which can be run again."""
        self.span(rec, "", now)
        rec.result, rec.ended, rec.hold, rec.stopping = ending(name, detail), now.timestamp(), 0, ""
        rec.errors = {}
        self.save()
        self.close(rec, now)

    def close(self, rec, now):
        """Keeps what is worth keeping, frees the lane and writes the history."""
        if self.w.lanes_away():
            return  # the work is on that disk: the lane stays held until it is back
        merged = rec.result.startswith("merged")
        if lanes.folder_of(rec.key):
            # a lane that stays held for trouble with its folder would stop every other issue
            if rec.phase == "write" and rec.result != "report posted":
                try:
                    self.keep_work(rec)
                except (lanes.LaneError, OSError) as e:
                    kept = lanes.put_by(rec.key)
                    self.w.record(rec.key, f"its work could not be saved, so its folder is kept as {kept}: {first_line(str(e))}", now)
                    self.w.notify(f"{shown(rec.key)}: its work could not be saved", f"It is in {kept}. Remove that folder when you do not need it.")
            else:
                try:
                    lanes.reset(rec.key, self.main)
                except (lanes.LaneError, OSError) as e:
                    self.w.record(rec.key, f"its folder could not be cleaned, so it is removed: {first_line(str(e))}", now)
                    with suppress(OSError):
                        lanes.put_away(lanes.folder_of(rec.key))
            lanes.give(rec.key)
        if rec.result.startswith("stopped") and rec.phase == "write":
            self.put_by(rec)
        self.write_history(rec)
        if merged:
            self.w.host.delete_branch(rec.key)
        if merged or rec.result == "report posted":
            lanes.forget(rec.key)
        rec.closed, rec.lane, rec.proc, rec.n = True, 0, None, rec.n + bool(rec.proc)
        self.save()

    def put_by(self, rec):
        """The work of a writer that was stopped is on GitHub too, when that runs nothing there: this Mac can be lost."""
        branch = self.head(rec)
        if not branch or not lanes.changes(rec.key, self.main) or any(map(RUN_BY_GITHUB.match, touched(rec.key, self.main))):
            return
        try:
            with self.w.app.push_env() as env:
                lanes.push(rec.key, self.w.app.push_url, env)
        except (lanes.LaneError, Offline, SignedOut) as e:
            self.w.record(rec.key, f"the saved work is on this Mac only: {first_line(str(e))}", self.w.current())

    def write_history(self, rec):
        history = self.w.history
        history.put("spans", *[(rec.key, kind, slot, a, b or rec.ended, note) for kind, slot, a, b, note in rec.spans])
        if rec.result.startswith(ASKING):
            self.w.record(rec.key, "passed its review and waits for you" if rec.result.startswith(ASKING[0])
                          else "waits for you to let it be pushed", datetime.fromtimestamp(rec.ended).astimezone())
            return
        kind = ("merged" if rec.result.startswith("merged") else
                {"report posted": "reported", "nothing to change": "nothing"}.get(rec.result, "stopped"))
        why = ("by you" if rec.merge_ok or rec.by_hand else "") if kind == "merged" else rec.result
        row = self.row(rec, kind, why)
        history.put("tickets", row)
        self.w.record(rec.key, page.ended_words(row, self.w.settings), datetime.fromtimestamp(rec.ended).astimezone())

    def row(self, rec, result, why):
        return {"id": f"{rec.key}:{rec.first:.0f}", "ticket": rec.key, "title": rec.title, "release": rec.release,
                "lane": rec.last_lane, "start": rec.first, "end": rec.ended, "result": result, "why": why,
                "fixes": rec.fixes, "lines": rec.lines, "pr": rec.pr, "first_pass": int(not rec.fixes)}


class Phase(NamedTuple):
    step: object
    gives_up: str  # the ending when its step keeps failing
    cuts: tuple  # every call of the step that writes: the program may be killed just before or after any of them


# `end` is the tidying after any phase. The tests kill the program at every cut named here.
PHASES = {
    "write": Phase(Runner.write, "died",
                   ("lanes.take", "tracker.set_state", "agent.spawn", "logs.add_run_tokens", "lanes.save", "tracker.comment")),
    "publish": Phase(Runner.publish, "merge refused", ("lanes.update", "lanes.merge_main", "lanes.push", "host.open_pull_request")),
    "check": Phase(Runner.check, "check broken", ("lanes.reset", "agent.spawn")),
    "cause": Phase(Runner.find_cause, "died", ("lanes.reset", "agent.spawn", "logs.add_run_tokens")),
    "review": Phase(Runner.review, "no verdict", ("lanes.reset", "agent.spawn", "logs.add_run_tokens")),
    "merge": Phase(Runner.merge, "merge refused", ("lanes.give", "tracker.file", "host.update")),
}
END_CUTS = ("lanes.save", "lanes.reset", "lanes.give", "history.put", "host.delete_branch", "lanes.forget")

