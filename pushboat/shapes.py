"""The shapes every part shares. Nothing in this file reads or writes anything."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import NamedTuple

PRIORITY = {1: "Urgent", 2: "High", 3: "Medium", 4: "Low", 0: "No priority"}
KEY = re.compile(r"[A-Za-z][A-Za-z0-9]{0,9}-\d+|\d+")


class Offline(Exception):
    """GitHub or the tracker does not answer. The belt holds until it does."""


class SignedOut(Exception):
    """GitHub, the tracker or the agent refused the sign-in. Waiting does not mend this one."""


def shown(key):
    """A ticket's key as a person reads it: #926 on GitHub, BIR-12 on Linear."""
    return f"#{key}" if key.isdigit() else key


@dataclass(frozen=True)
class Ticket:
    """One ticket, the same shape from every tracker."""
    key: str
    title: str
    body: str = ""
    priority: int = 0
    created: str = ""
    labels: frozenset = frozenset()
    points: float = 0
    blockers: tuple = ()  # keys of the open tickets it waits for
    dropped: tuple = ()  # and of those it waited for that were canceled, so their work is not there
    state: str = "backlog"  # backlog, unsorted, ready, started, done, canceled
    area: str = ""
    release: str = ""
    url: str = ""
    ready_by: str = ""
    ready_since: str = ""
    project: str = ""  # Linear's id of the project it is in
    distrust: str = ""  # why its text may not reach an agent, in words for the page
    id: str = ""  # the tracker's own id, where it differs from the key

    @property
    def order(self):
        """Highest priority first, then oldest."""
        number = int(m[0]) if (m := re.search(r"\d+$", self.key)) else 0
        return (self.priority or 5, self.created, number)


class Proof(NamedTuple):
    """What shows at this moment that an issue does not stand still. Without one, the belt takes its next step.

    kind: "agent" or "test" (one is at work on it), "owner" (it is in their hands, and the page says so), "other" (another issue is
    before it), "hold" (Pause, a limit, no network, no room, or something that only GitHub or the owner can end), "moment" (something that
    comes in a while, as what Pushboat just did).
    says: the sentence for the page. until: when it ends, in seconds, and then proves nothing more. 0: it has no such time.
    on: the issues that it waits for. The belt has to know each, and a circle is no proof.
    tell: the title and the text of the notice to the owner, for a hold of the project that they hear of one time."""
    kind: str
    says: str
    until: float = 0
    on: tuple = ()
    tell: tuple = ()


@dataclass
class PullRequest:
    number: int
    state: str = "OPEN"  # OPEN, MERGED, CLOSED
    head: str = ""
    base: str = "main"
    mergeable: str = "UNKNOWN"  # MERGEABLE, CONFLICTING, UNKNOWN
    checks: str = ""  # "" when none started, else waiting, pass, fail, or expected when all ended well and GitHub waits for one that nobody reported
    testing: datetime | None = None  # when the oldest check that has not ended was started, or queued
    tested: datetime | None = None  # when the last one that has ended did
    expected: tuple = ()  # the names of those that nobody reported yet
    opened: datetime | None = None
    ended: datetime | None = None
    url: str = ""


@dataclass
class Run:
    """One time the runner took a ticket, from its start to its end."""
    started: datetime
    result: str = ""  # one of ENDINGS, or "" while it runs or when it was cut off
    ended: datetime | None = None
    writer: str = ""
    lane: int = 0
    fixes: int = 0


@dataclass
class Unit:
    """A ticket as the belt sees it: the ticket, its pull request and its last run."""
    ticket: Ticket
    ready: bool = False
    unfit: str = ""  # why a ready ticket that never ran may not start, in words for the page
    held: bool = False  # it carries the needs-you label
    pr: PullRequest | None = None
    run: Run | None = None
    refusal: str = ""  # why its last start was refused
    running: bool = False
    writing: bool = False
    testing: bool = False
    proof: Proof | None = None  # while it runs: what this Mac and GitHub show of it. Belt.proof adds the rest
    written: float = 0  # when its agent last wrote anything, in seconds
    approved: bool = False  # the owner said yes to what it waited for
    finished: bool = False  # nothing is left to write: its next run only asks about its merge
    told: dict = field(default_factory=dict)  # what its agents said, for a question about its merge: reason, missing, needs, unasked, noted, unchecked

    @property
    def key(self):
        return self.ticket.key

    @property
    def new(self):
        return self.ready and not self.run and not self.refusal

    @property
    def pr_ended(self):
        """MERGED or CLOSED when its pull request ended during or after its last run, else ""."""
        pr = self.pr
        ended = self.run and pr and pr.state != "OPEN" and pr.ended and pr.ended > self.run.started
        return pr.state if ended else ""

    @property
    def result(self):
        return self.run.result if self.run else ""

    @property
    def signs(self):
        """What changes while its work moves on. Nothing here changing is what silence means."""
        pr, run = self.pr, self.run
        return [pr and pr.head, pr and pr.checks, self.written, run and run.started.isoformat(), run and run.result]


TAKEN_BACK = "Taken out of ready"  # why a stopped ticket does not start again

# Every way a run can end. The runner writes no other. {} is filled with what happened.
GAP = timedelta(minutes=5)  # a longer time between two sweeps was sleep, and counts against no ticket


class Later(Exception):
    """A model thinks about it. Ask again at the next sweep; nothing is lost by that and nothing waits for it."""


ENDINGS = {
    "merged": "merged",
    "report": "report posted",
    "nothing": "nothing to change",
    "approve": "waits for approval to merge: {}",
    "approve part": "waits for approval to merge a part: {}",
    "approve push": "waits for approval to push: {}",
    "fix rounds": "fix rounds used up: {}",
    "merge refused": "merge refused: {}",
    "check late": "check not finished after {} minutes",
    "check broken": "check could not run: {}",
    "unready": "the project's `Before a lane` command failed: {}",
    "no verdict": "review gave no verdict",
    "conflict": "conflicts with its base: {}",
    "base": "base not merged in: {}",
    "blocked": "writer could not do it: {}",
    "died": "writer stopped early: {}",
    "handoffs": "too many handoffs",
    "lost": "GitHub lost during {}",
    "main broken": "the main branch fails the same check: {}",
    "signed out": "agent not signed in: {}",
    "stopped": "stopped: {}",
}


def ending(name, detail=""):
    most = 4800 if name in ("approve", "approve part") else 300  # what a review lists is there for the owner to read, so all of it stays
    return ENDINGS[name].format(" ".join(str(detail).split())[:most])


@dataclass
class Tokens:
    """What one run or one chat used. Sizes only."""
    fresh: int = 0  # new input, cache writes counted in
    reread: int = 0
    written: int = 0
    peak: int = 0  # the most any one message read
    steps: int = 0
    by_model: dict = field(default_factory=dict)  # model: [fresh, reread, written]
    sources: dict = field(default_factory=dict)  # source of re-reading: tokens

    @property
    def total(self):
        return self.fresh + self.reread + self.written


# Where re-reading comes from, in the page's words.
SOURCES = {
    "wrote": ("What the agent wrote", "Its replies, its thinking and the code it sent."),
    "files": ("Files and searches", "Files it opened and searches it ran, to understand the code."),
    "start": ("Starting instructions", "Loaded before any work: Claude Code’s own instructions, its tools and your notes files."),
    "commands": ("Checks and commands", "What tests, builds and other commands printed."),
    "tools": ("Connected tools", "Results from the browser, the web and connected apps."),
    "added": ("Added by Claude Code", "Reminders and lists it puts in by itself."),
    "you": ("Your messages", "What you typed."),
}


@dataclass
class Answer:
    """What the owner pressed on the page. It can be taken back until it is due."""
    key: str
    word: str  # one of ANSWERS or MARKS
    by: str = "you"
    at: datetime | None = None
    due: datetime | None = None


SENT_BACK = ("The owner read this change and sent it back. What they want is in the comments on the issue, and the newest ones count. "
             "Change that and nothing else. If no comment says what to change, change nothing and say so in your report.")
ANSWERS = ("pick", "start", "round", "park", "back", "first", "stop")
# What the owner does with the ready mark itself: put it on, take it off, or take it off and drop the work with it.
MARKS = ("ready", "take", "throw")


@dataclass
class Sample:
    """This Mac over five minutes. Processor in percent of all cores, memory in GB."""
    at: float
    cpu_lanes: float = 0
    cpu_checks: float = 0
    cpu_other: float = 0
    mem_lanes: float = 0
    mem_checks: float = 0
    mem_other: float = 0
    heat: int = 1  # 1 Cool, 2 Warm, 3 Hot
    who: dict = field(default_factory=dict)  # "Lane 1": [processor, memory]
