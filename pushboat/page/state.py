"""What the program knows, turned into what the page is given. This is the only place that does it.

`state(view)` is GET /api/state and `past(view, days)` is GET /api/history, both as docs/design.md shows them. Neither
reads anything but the view and its history file, and neither changes anything."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median

from pushboat import BUILD, NAME, RULES, VERSION, points, prompts, ticket as parts_of
from pushboat.belt import Belt
from pushboat.history import History
from pushboat.settings import RULE_FILES, Rules, Settings
from pushboat.shapes import PRIORITY, Unit, shown
from pushboat.ticket import not_ready

DAY = 86400
UNDO_FOR = 20  # seconds the page offers to take back what was just started
BUSY_FOR = 1200  # seconds every lane is busy before one more is suggested
# who asks for a yes on finished work goes first
FINISHED = ("merge", "part", "push")
SAID = {("merge", "pick"): "Merged", ("merge", "park"): "Held", ("merge", "start"): "Sent back", ("dropped", "pick"): "Starts", ("part", "pick"): "Merged", ("part", "park"): "Held", ("push", "pick"): "Pushed", ("push", "park"): "Held",
        ("split", "pick"): "Split", ("closed", "pick"): "Dropped", ("report", "pick"): "Closed", ("choice", "pick"): "Doing that"}
ANY_SAID = {"start": "Runs again", "park": "Parked", "stop": "Stopped", "round": "One more round", "pick": "Done", "take": "Taken back", "throw": "Thrown away", "ready": "Ready again"}
DOING = {"w": "Being written", "f": "Being fixed", "r": "In review", "c": "Being tested", "h": "Holding"}
BEGAN = {"w": "started being written", "f": "went back to be fixed", "r": "passed its tests", "h": "is holding"}
COLUMNS = {"started": 0, "ready": 1, "backlog": 2, "unsorted": 3}
NO_GOAL_KEPT = "The change named in the title, and nothing else."
HOLDS = {"offline": "GitHub is not answering.", "limit": "Claude’s 5-hour limit is reached.",
         "weekly": "Claude’s weekly limit is reached.",
         "disk": "The disk is nearly full.", "lanes": "The disk with the lanes is not connected."}
HOLDING = ("offline", "limit", "weekly", "lanes")  # the others stop new work only, and tickets already begun go on
NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")


@dataclass
class Live:
    """What the runner knows about a ticket that holds a lane. `path` is its steps so far, oldest first, each
    {"k", "a", "b", "slot", "note"}; the step it is in now has no "b"."""
    key: str
    lane: int
    start: float
    path: list = field(default_factory=list)
    tokens: int = 0
    lines: int = 0
    fixes: int = 0
    holds: bool = True  # whether it holds a lane, or gets its first one now
    merging: bool = False  # whether it holds no lane because it is on its way to the merge: GitHub tests it, or it stands in the merge line


@dataclass
class View:
    """What the program knows at one moment. Times are seconds since 1970."""
    now: float
    tz: int  # this Mac's offset in minutes
    settings: Settings
    belt: Belt
    history: History
    units: list = field(default_factory=list)  # what world.units() gave last
    live: dict = field(default_factory=dict)  # key: Live
    answers: list = field(default_factory=list)  # shapes.Answer, pressed and not yet due
    tickets: list = field(default_factory=list)  # every open ticket
    releases: list = field(default_factory=list)  # (name, [Ticket]), the done ones included
    rules: Rules = field(default_factory=Rules)
    paused: bool = False
    hold: dict | None = None  # {"kind": one of HOLDS, "since", "until"}
    ages: list = field(default_factory=list)  # [["GitHub", when it was last read], ...]
    mac: dict = field(default_factory=dict)  # cores, memory, fan, each, load, pressure, now
    enough: dict = field(default_factory=lambda: {"lanes": 2, "checks": 2})
    begun: dict | None = None  # {"keys", "at"}: what was started from the page last
    fresh: bool = False  # nothing was ever started or marked ready
    disks: list = field(default_factory=list)
    lane_disk: dict = field(default_factory=lambda: {"value": "", "choices": []})  # where the lanes are, and may go
    builds: list = field(default_factory=list)
    health: list = field(default_factory=list)  # the checkup's lines
    agents: list = field(default_factory=list)
    roles: dict = field(default_factory=lambda: {"agents": [], "models": {}})
    connections: list = field(default_factory=list)
    newest: dict = field(default_factory=lambda: {"version": "", "at": 0, "newer": False, "hidden": False, "command": ""})  # Newest.known()


# ---- words
def count(n, one, many):
    return f"{n} {one if n == 1 else many}"


def and_list(items):
    return " and ".join(items) if len(items) < 3 else ", ".join(items[:-1]) + " and " + items[-1]


def number(n):
    return NUMBERS[n] if n < len(NUMBERS) else str(n)


def clock(view, when):
    t = datetime.fromtimestamp(when, timezone(timedelta(minutes=view.tz)))
    return f"{(t.hour + 11) % 12 + 1}:{t.minute:02} {'AM' if t.hour < 12 else 'PM'}"


def date(view, when):
    t = datetime.fromtimestamp(when, timezone(timedelta(minutes=view.tz)))
    return f"{t:%b} {t.day}"


def moment(view, when):
    """"at 5:10 PM", with the day when that is not within the next 24 hours."""
    return f"{'on ' + date(view, when) + ' ' if when - view.now > 86400 else ''}at {clock(view, when)}"


def span(seconds):
    m = max(1, int(seconds / 60 + 0.5))
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60} min"


def today(view, when):
    return (when + view.tz * 60) // DAY == (view.now + view.tz * 60) // DAY


def headline(asks, paused, hold, running, limit, ready, stopped, merging=0):
    """The one sentence at the top. `hold` is a kind or "", `stopped` counts what waits and does not go on by itself. The
    first case that fits wins, in this order: needs you, held by you, offline, allowance reached, disk full, a lane free
    and nothing may start, running, idle."""
    free = max(0, limit - running)
    stuck = free and not ready and stopped
    case = ("needs" if asks else "held" if paused else hold if hold else "blocked" if stuck
            else "running" if running or merging else "idle")
    lanes = count(running, "lane", "lanes")
    holding = hold in HOLDING
    lead = ("Paused." if paused else (f"{lanes} holding." if running else "Holding.") if holding else f"{lanes} running." if running
            else f"{count(merging, 'change is', 'changes are')} on the way to merge." if merging
            else "No lane is running yet." if ready else "Nothing to do.")
    open_lanes = (f"All {limit} lanes are free" if free == limit and limit > 1
                  else f"{count(free, 'lane is', 'lanes are')} free")
    finishing = count(running, "lane finishes its issue", "lanes finish their issues")
    rest = {"needs": f"{count(asks, 'question', 'questions')} for you.",
            "held": f"{finishing}, then nothing new starts." if running else "Nothing new starts.",
            **HOLDS,
            "blocked": f"{open_lanes} and nothing can start.", "running": "Nothing needs you.", "idle": open_lanes + "."}[case]
    return {"case": case, "lead": lead, "rest": rest}


# ---- questions
def open_questions(view):
    """[(ask, [keys])]: each question the belt is waiting on, stops with one cause together."""
    held = {u.key for u in view.units if u.held}
    groups = {}
    for key, kept in view.belt.state["units"].items():
        ask = kept["ask"]
        if ask and kept["waiting_on"] == "owner" and key in held:
            groups.setdefault(ask.get("group") or key, (ask, []))[1].append(key)
    return sorted(groups.values(), key=lambda g: (g[0]["kind"] not in FINISHED, g[0]["at"]))


def in_short(said):
    """The name of a part from an agent's line: its first words, without what it says in brackets and what the last review saw."""
    return re.split(r"[.:;](?:\s|$)", re.sub(r"\s*\([^)]*\)|`", "", said.split(points.REVIEW)[0]).strip(), maxsplit=1)[0][:140].strip()


TOLD = {"missing": "Not built", "needs": "This needs your yes", "unasked": "The issue did not ask for this", "noted": "The review also noted", "unchecked": "Not checked"}


def in_plain_words(view, ask, key):
    """(the question's text, [[heading, the agents' own lines]]) for a merge. The text is Pushboat's own and short: what an
    agent wrote can be long, and can sound like an alarm. An owner who wrote questions of their own keeps those."""
    told = next((u.told for u in view.units if u.key == key), {})
    if ask["kind"] not in ("merge", "part") or not told or (view.belt.home / "prompts/questions.toml").exists():
        return ask["body"], []
    text = f"{shown(key)} passed its check" + ("" if view.rules.reviews == "none" else " and review")
    if ask["kind"] == "part":
        parts, n = [in_short(p) for p in told["missing"]], len(told["missing"])
        text += (f", but {number(n)} {'part is' if n == 1 else 'parts are'} not built: {and_list(parts if n < 5 else [*parts[:3], f'{n - 3} more'])}. "
                 f"Build the rest lets an agent go on in the same change. Merge as it is closes the issue without {'it' if n == 1 else 'them'}.")
    elif told["reason"] is None:  # a question from before 0.2.6, whose own text has it
        text = ask["body"]
    else:
        text += f". {told['reason']}" if told["reason"] else "."
    if (n := len(told["needs"])) and text != ask["body"]:
        text += f" It also does {count(n, 'thing that needs', 'things that need')} your yes, because the issue did not ask for {'it' if n == 1 else 'them'}."
    if ask["kind"] == "merge":
        text += " To have something changed, write it in a comment on the issue and press Send back."
    return text, [[head, list(told[name])] for name, head in TOLD.items() if told[name]]


def free_lanes(view, running, ready, waiting, cards):
    """One line that says why lanes are free and what would fill them, or None when none is or work comes by itself."""
    free = view.settings.lanes - running
    if free <= 0 or ready or view.paused or view.hold or not view.settings.started:
        return None
    asked = {c["key"] for c in cards if c["key"] and not c["said"] and c["id"].startswith(("merge-", "part-"))}
    behind = {u.key: set(u.ticket.blockers) for u, _ in waiting if u.ticket.blockers}
    then = [on for on in behind.values() if on <= asked]
    first = sorted(set().union(*behind.values()) & set(view.live)) if behind else []
    said = f"{count(free, 'lane is', 'lanes are')} free. "
    if then:
        needed = len(set().union(*then))
        return {"text": f"{said}Answer {count(needed, 'question', 'questions')}, and {count(len(then), 'issue', 'issues')} can start.", "button": None}
    if first:
        n = sum(bool(on & set(first)) for on in behind.values())
        return {"text": f"{said}{count(n, 'issue waits', 'issues wait')} for {and_list([shown(k) for k in first])}.", "button": None}
    if not waiting and len(view.tickets) > len(view.units):
        return {"text": f"{said}No issue is ready to start.", "button": {"t": "Choose issues", "do": {"go": "queue"}}}
    return None


def question_card(view, ask, keys, pending):
    kind, key = ask["kind"], keys[0]
    answer = next((pending[k] for k in keys if k in pending), None)
    text, details = in_plain_words(view, ask, key)
    if len(keys) > 1:
        text += f" The same answer covers {and_list([shown(k) for k in keys])}."
    buttons = [{"t": label, "do": {"answer": word, "key": key}, "main": i == 0}
               for i, (label, word) in enumerate(prompts.buttons(kind, view.belt.home))]
    said = "" if not answer else SAID.get((kind, answer.word)) or ANY_SAID.get(answer.word, "Done")
    return {"id": f"{kind}-{key}", "key": key, "head": ask["question"], "text": text, "buttons": buttons, "said": said,
            "undo": {"undo": answer.key} if answer else None, "details": details}


def note_card(name, head, text, button="", to=""):
    """A card that asks nothing of a ticket, so the headline does not count it."""
    buttons = [{"t": button, "do": {"go": to}, "main": False}] if button else []
    return {"id": name, "key": "", "head": head, "text": text, "buttons": buttons, "said": "", "undo": None, "details": []}


def sandbox_card(view):
    """For settings from before agents could be kept from anything. Nothing changes until the owner chooses."""
    if view.settings.sandbox_chosen or not view.settings.started:
        return []
    card = note_card("sandbox", "Choose what agents can use.",
                     f"{NAME} can now hide your files and your sign-ins from agents. Nothing changes until you choose.")
    card["buttons"] = [{"t": "See the choices", "do": {"go": "settings", "tab": "agents"}, "main": False},
                       {"t": "Leave it as it is", "do": {"set": {"sandbox_chosen": True}}, "main": False}]
    return [card]


CLOSED_AGAIN = "Agents have Files hidden again, and can read no other folder."


def public_card(view):
    """The repository became public. It stays until the owner says that it was read."""
    mine = view.settings
    if not mine.became_public:
        return []
    important = " to important files" if mine.merge == "protected" else ""
    text = f"Everyone can read it and open issues. {NAME} asks you before each change{important} goes in."
    return [told_card("public", "Your repository is public now.", f"{text} {CLOSED_AGAIN}" if mine.closed_again else text,
                      {"became_public": False, "closed_again": False})]


def closed_card(view):
    """Another project was chosen, and what the owner had opened for the one before is closed."""
    mine = view.settings
    if not mine.closed_again or mine.became_public:
        return []
    if mine.tracker != "linear" or not view.paused:
        return [told_card("closed", "You changed the project.", CLOSED_AGAIN, {"closed_again": False})]
    card = told_card("closed", "You changed the project.", f"{CLOSED_AGAIN} Pushboat is paused, because it still takes issues from the same team in "
                     "Linear. Choose the team or the label for this project, and then press Resume.", {"closed_again": False})
    card["buttons"][0]["do"]["tab"] = "issues"
    return [card]


def told_card(name, head, text, read):
    """Something Pushboat did by itself about what agents can use. read: the settings that say the owner knows."""
    card = note_card(name, head, text)
    card["buttons"] = [{"t": "OK", "do": {"set": read}, "main": False}]
    if CLOSED_AGAIN in text:
        card["buttons"].insert(0, {"t": "Open Settings", "do": {"go": "settings", "tab": "agents"}, "main": False})
    return card


def memory_card(view):
    """Only when fewer lanes would help: more of them run than it proposes, and they are what fills the memory."""
    enough, mac = view.enough.get("lanes", 0), view.mac
    lanes_gb = mac["now"][4] if mac.get("now") else 0
    if mac.get("pressure") != "high" or not 0 < enough < min(view.settings.lanes, len(view.live)) or lanes_gb < 0.4 * mac["memory"]:
        return []
    text = f"Lanes hold {lanes_gb:.1f} GB of {mac['memory']}. With {enough} lanes, checks should finish sooner."
    card = note_card("memory", "Memory is nearly full, so checks are slower.", text)
    card["buttons"] = [{"t": f"Use {enough} lanes", "do": {"fix": "lanes"}, "main": False}]
    return [card]


def undo_card(view):
    """What was just started, with one press to take it all back."""
    if not view.begun or view.now - view.begun["at"] >= UNDO_FOR:
        return []
    keys = [k for k in view.begun["keys"] if k in {u.key for u in view.units} | set(view.live) | {a.key for a in view.answers if a.word == "ready"}]
    if not keys:
        return []
    where = "They are in Ready in Linear now." if view.settings.tracker == "linear" else "They have the ready label on GitHub now."
    if len(keys) == 1:
        where = where.replace("They are", "It is").replace("They have", "It has")
    card = note_card("begun", f"You started {count(len(keys), 'issue', 'issues')}.", where)
    card["buttons"] = [{"t": "Undo", "do": {"take": keys}, "main": False}]
    return [card]


def faster_card(view, running, ready):
    """One more lane, when issues wait and what this Mac measured says that it fits."""
    lanes, enough, mac = view.settings.lanes, view.enough.get("lanes", 0), view.mac
    if not (ready and running >= lanes and lanes < enough and view.settings.lanes_enough != lanes) or view.paused or view.hold:
        return []
    rows = view.history.all("SELECT * FROM mac WHERE at >= ? AND at <= ?", view.now - BUSY_FOR, view.now)
    since = [live.start for live in view.live.values()]
    if len(rows) < BUSY_FOR // 300 or view.now - min(since) < BUSY_FOR or mac.get("pressure") == "high" or not mac.get("memory"):
        return []

    def with_one_more(ours, other):
        used = sum(r[ours[0]] + r[ours[1]] for r in rows) / len(rows)
        return used * (lanes + 1) / lanes + sum(r[other] for r in rows) / len(rows), used
    cpu, cpu_now = with_one_more(("cpu_lanes", "cpu_checks"), "cpu_other")
    memory, memory_now = with_one_more(("mem_lanes", "mem_checks"), "mem_other")
    if cpu > 85 or memory > 0.85 * mac["memory"]:
        return []
    text = (f"In the last {BUSY_FOR // 60} minutes, {count(lanes, 'lane', 'lanes')} used {cpu_now:.0f}% of the processor and "
            f"{memory_now:.0f} of {mac['memory']} GB of memory, and {count(len(ready), 'issue', 'issues')} waited.")
    card = note_card("faster", f"This Mac has room for {lanes + 1} lanes.", text)
    card["buttons"] = [{"t": f"Use {lanes + 1} lanes", "do": {"set": {"lanes": lanes + 1}}, "main": False},
                       {"t": "Not now", "do": {"set": {"lanes_enough": lanes}}, "main": False}]
    return [card]


def newer_card(view):
    """A newer version, until it is installed or the owner puts it off. The next one after it has its own card."""
    new = view.newest
    if not (view.settings.updates and new["newer"]) or new["hidden"]:
        return []
    card = note_card("newer", f"{NAME} {new['version']} is ready to install.",
                     f"This Mac has {VERSION}. Press Pause, and wait until no lane runs. Then run the command below in Terminal, and press Resume.")
    card["command"] = new["command"]
    card["buttons"] = [{"t": "Not now", "do": {"later": new["version"]}, "main": False}]
    return [card]


def why_nothing_starts(waiting):
    """"Two wait for another ticket to merge, one has no goal line." from the reasons on the queue."""
    groups = {}
    for why in waiting:
        if why.startswith("Waits for "):
            said = ("waits for another issue to merge", "wait for another issue to merge")
        elif why.startswith("Has "):
            rest = why.removeprefix("Has ").split(",")[0]
            said = (f"has {rest}", f"have {rest}")
        elif why.startswith("Marked "):
            rest = why[0].lower() + why[1:]
            said = (f"was {rest}", f"were {rest}")
        else:
            rest = why[0].lower() + why[1:]
            said = (f"says: {rest}", f"say: {rest}")
        groups[said] = groups.get(said, 0) + 1
    clauses = [f"{number(n)} {said[n > 1]}" for said, n in groups.items()]
    if len(clauses) > 1:
        clauses[-1] = "and " + clauses[-1]
    text = ", ".join(clauses) if len(clauses) > 2 else " ".join(clauses)
    return text[0].upper() + text[1:] + "."


def note_cards(view, case, hold, running, ready, stopped):
    out = []
    free = view.settings.lanes > running
    if hold in ("limit", "weekly"):
        when = moment(view, view.hold["until"]) if view.hold.get("until") else "when the limit resets"
        out.append(note_card("limit", f"Work carries on by itself {when}.", "Every lane keeps its place and its work.", "See usage", "usage"))
    elif hold == "offline":
        silent = max(1, int((view.now - view.hold["since"]) // 60))
        out.append(note_card("offline", "Work carries on by itself when GitHub answers.",
                             f"No answer for {count(silent, 'minute', 'minutes')}. It is asked again every 2 minutes."))
    elif hold == "lanes":
        out.append(note_card("lanes", "Work carries on by itself when the disk is back.",
                             f"Nothing starts until {Path(view.settings.lanes_folder).parent.name} is connected again."))
    elif hold == "disk":
        out.append(note_card("disk", "Work carries on by itself when there is room.",
                             f"New issues are refused below {view.settings.disk_floor_gb} GB."))
    elif not view.paused and free and not ready and stopped:
        head, _ = prompts.question("idle", view.belt.home, count=len(stopped))
        out.append(note_card("idle", head, why_nothing_starts([why for _, why in stopped]), "See the queue", "queue"))
    elif case == "idle" and not ready and view.tickets:
        backlog = count(len(view.tickets), "issue is", "issues are")
        out.append(note_card("empty", "Mark an issue ready and it starts here.", f"{backlog} in the backlog.",
                             "See the queue", "queue"))
    return out


# ---- the queue
def queue_of(view, pending):
    """(ready, waiting, parked), each [(unit, why)], with what was just pressed already shown."""
    lists = dict(zip(("ready", "waiting", "parked"), view.belt.queue(view.units)))
    units = {u.key: u for u in view.units}

    def take(key):
        for name in lists:
            lists[name] = [(u, why) for u, why in lists[name] if u.key != key]

    asked = {k for _, keys in open_questions(view) for k in keys}
    backlog = {t.key: t for t in view.tickets}
    for key, answer in pending.items():
        unit = units.get(key)
        if answer.word == "ready" and not unit and key in backlog:
            lists["ready"].append((Unit(replace(backlog[key], state="ready"), ready=True), ""))
        if not unit or key in asked and answer.word not in ("take", "throw"):
            continue
        if answer.word in ("take", "throw"):
            take(key)
        if answer.word in ("park", "stop"):
            take(key)
            lists["parked"].insert(0, (unit, "Stopped by you, work saved" if answer.word == "stop" else "Parked by you just now"))
        elif answer.word in ("back", "start"):
            take(key)
            lists["ready"].append((unit, ""))
        elif answer.word == "first":
            take(key)
            lists["ready"].insert(0, (unit, ""))
    return lists["ready"], lists["waiting"], lists["parked"]


# ---- one ticket
class Records:
    """The history rows behind the tickets the page mentions, read once."""

    def __init__(self, history, keys, since):
        marks = ",".join("?" * len(keys))
        self.rows, self.spans, self.runs, self.waits = {}, {}, {}, {}
        self.broke = {row["ticket"] for row in history.all(f"SELECT ticket FROM broke WHERE ticket IN ({marks})", *keys)}
        for row in history.all(f"SELECT * FROM asked WHERE ticket IN ({marks})", *keys):
            self.waits.setdefault(row["ticket"], []).append(row)
        for row in history.all(f"SELECT * FROM tickets WHERE ticket IN ({marks}) OR end >= ? ORDER BY end", *keys, since):
            self.rows[row["ticket"]] = row
        for row in history.all(f"SELECT * FROM spans WHERE ticket IN ({marks}) ORDER BY start", *keys):
            self.spans.setdefault(row["ticket"], []).append(row)
        for row in history.all(f"SELECT ticket, start, fresh + reread + written AS n FROM runs WHERE ticket IN ({marks})", *keys):
            self.runs.setdefault(row["ticket"], []).append(row)

    def path(self, key, start, end):
        return [{"k": s["kind"], "a": s["start"], "b": s["end"], "slot": s["slot"], "note": s["note"]}
                for s in self.spans.get(key, ()) if s["start"] >= start - 1 and (end is None or s["start"] <= end)]

    def waited(self, key, start, end):
        """The seconds in which it waited for the owner: they are not the agents' time."""
        return sum(max(0, min(row["answered"] or end, end) - max(row["at"], start)) for row in self.waits.get(key, ()))

    def tokens(self, key, start=0, end=None):
        return sum(r["n"] for r in self.runs.get(key, ()) if r["start"] >= start - 1 and (end is None or r["start"] <= end))


def work(records, key, unit=None, live=None, row=None):
    """What a ticket did the last time it was worked on."""
    none = {"lane": None, "start": None, "end": None, "result": "", "first": True, "path": [], "fixes": 0, "lines": 0,
            "tokens": 0, "why": "", "waited": 0, "broke": False}
    if live:
        return {**none, "lane": live.lane, "start": live.start, "path": [dict(g) for g in live.path], "first": not live.fixes,
                "fixes": live.fixes, "lines": live.lines, "tokens": live.tokens}
    run = unit and unit.run
    if run and (not row or run.started.timestamp() > row["end"]):  # it ran since the last time it ended
        start = run.started.timestamp()
        end = run.ended.timestamp() if run.ended else None
        path = records.path(key, start, end)
        end = end or max((g["b"] for g in path), default=start)
        return {**none, "lane": run.lane or None, "start": start, "end": end, "path": path, "fixes": run.fixes,
                "first": not run.fixes, "tokens": records.tokens(key, start, end)}
    if row:
        return {"lane": row["lane"] or None, "start": row["start"], "end": row["end"], "result": row["result"],
                "first": bool(row["first_pass"]), "path": records.path(key, row["start"], row["end"]), "fixes": row["fixes"] or 0,
                "lines": row["lines"] or 0, "tokens": records.tokens(key, row["start"], row["end"]), "why": row["why"] or "",
                "waited": records.waited(key, row["start"], row["end"]), "broke": key in records.broke}
    return none


def stopped_words(why, settings):
    if "over its time" in why:
        return f"reached the {settings.limit_minutes}-minute limit"
    if "stopped by you" in why:
        return "was stopped by you"
    if why.startswith("fix rounds"):
        rounds = settings.fix_rounds
        return f"stopped after {number(rounds)} fix {'round' if rounds == 1 else 'rounds'}"
    return "stopped" if not why else f"stopped: {why.removeprefix('stopped: ')}"


def ended_words(row, settings):
    if row["result"] == "merged":
        return "merged by you" if row["why"] == "by you" else "merged"
    if row["result"] == "stopped":
        return stopped_words(row["why"], settings)
    return {"reported": "got its report", "nothing": "needed no change"}.get(row["result"], row["result"])


def standing(view, key, done, spot, ticket):
    """(kind, the sentence that says where this ticket stands, the buttons that fit)."""
    def act(label, word, main=False):
        return {"t": label, "do": {"answer": word, "key": key}, "main": main}
    undo = {"t": "Undo", "do": {"undo": key}, "main": False}
    name, value = spot.get(key, ("", None))
    if key in view.live:
        proof = view.belt.state["units"].get(key, {}).get("proof")
        says = proof[1] if proof else "Goes on in a moment"
        text = f"{says}{'. ' if ',' in says else ', '}{span(view.now - done['start'])} so far"
        return "live", text, [undo] if value and value[1] else [act("Stop it", "stop")]
    if name == "ask":
        ask, card = value
        if card["said"]:
            return "done", card["said"], [undo]
        text = {"merge": "Waiting for you to merge it", "part": "A part is not built, waiting for you", "push": "Waiting for you to let it be pushed",
                "split": f"Stopped at {view.settings.limit_minutes} minutes, waiting for you"}.get(ask["kind"], "Waiting for your answer")
        return "ask", text, card["buttons"]
    if name in ("ready", "wait", "park"):
        place, pressed, why = value
        worked = any(u.key == key and (u.run or u.pr) for u in view.units)
        back = act("Park", "park") if worked else {"t": "Take back", "do": {"take": [key]}, "main": False}
        if name == "ready":
            text = f"Ready, {place + 1} in line" if place else "Ready, starts in the next free lane"
            acts = ([act("Start next", "first")] if place else []) + [back]
        elif name == "wait":
            text, acts = why, [back]
        else:
            text, acts = why, [act("Continue", "back"), {"t": "Throw away", "do": {"throw": key}, "main": False}]
        return name, text, [undo] if pressed else acts
    if "split into " in done["why"]:
        return "done", "Split into " + done["why"].split("split into ")[1], []
    if done["result"] == "merged" or ticket and ticket.state == "done" and not done["result"]:
        if not done["end"]:
            return "merged", "Merged", []
        said = {"t": "It broke nothing" if done["broke"] else "This broke something", "do": {"broke": key, "is": not done["broke"]}, "main": False}
        also = ". You said that it broke something" if done["broke"] else ""
        if not today(view, done["end"]):
            return "merged", f"Merged {date(view, done['end'])}{also}", [said]
        took = span(done["end"] - done["start"])
        return "merged", f"Merged at {clock(view, done['end'])}, {took} after it started{also}", [said]
    if done["result"] == "stopped":
        words = stopped_words(done["why"], view.settings)
        return "park", words.removeprefix("was ").capitalize(), []
    if done["result"]:
        return "done", ended_words({"result": done["result"], "why": done["why"]}, view.settings).capitalize(), []
    return "back", "Not marked ready yet", []


def ticket_row(view, key, ticket, done, spot):
    kind, text, acts = standing(view, key, done, spot, ticket)
    repo = view.settings.repo
    goal = parts_of.parts(ticket.body)["goal"] if ticket and ticket.body else "" if ticket else NO_GOAL_KEPT
    url = ticket.url if ticket and ticket.url else f"https://github.com/{repo}/issues/{key}" if repo and key.isdigit() else ""
    priority = PRIORITY[ticket.priority] if ticket and ticket.priority else ""
    return {"show": shown(key), "goal": goal, "url": url, "priority": priority, "kind": kind, "state": text, "acts": acts,
            **{name: done[name] for name in ("lane", "start", "end", "result", "first", "path", "fixes", "lines", "tokens", "waited")}}


def titled(ticket, row):
    return {"title": ticket.title if ticket else row["title"] if row else "",
            "release": ticket and ticket.release or row and row["release"] or ""}


# ---- the rest
def events_of(view, since):
    """[[time, key, words]] of the last day, newest first."""
    out = {(s["start"], s["ticket"], BEGAN[s["kind"]])
           for s in view.history.all("SELECT * FROM spans WHERE start >= ?", since) if s["kind"] in BEGAN}
    out |= {(g["a"], k, BEGAN[g["k"]]) for k, live in view.live.items() for g in live.path if g["k"] in BEGAN and g["a"] >= since}
    ended = view.history.since("tickets", since)
    out |= {(row["end"], row["ticket"], ended_words(row, view.settings)) for row in ended}
    merged = {row["ticket"] for row in ended if row["result"] == "merged"}
    for u in view.units:
        run = u.run
        if run and run.ended and run.result.startswith("waits for approval to merge") and u.key not in merged:
            if run.ended.timestamp() >= since:
                out.add((run.ended.timestamp(), u.key, "passed its review and waits for you"))
    return [list(e) for e in sorted(out, key=lambda e: (-e[0], e[1], e[2]))]


def merged_of(view):
    """What the bell counts: the merges since the list of them was opened last. The list goes back 30 days."""
    seen, cleared = view.settings.merged_seen, view.settings.merged_cleared
    row = view.history.one("SELECT count(*) AS n FROM tickets WHERE result = 'merged' AND end > ?", max(seen, cleared, view.now - 30 * DAY))
    return {"seen": seen, "cleared": cleared, "new": row["n"]}


def token_rows(history, since):
    out = {}
    for r in history.all("SELECT at, who, sum(fresh + reread + written) AS n FROM tokens WHERE at >= ? GROUP BY at, who", since):
        row = out.setdefault(r["at"], [r["at"], 0, 0, 0, 0])
        row[{"r": 2, "c": 3, "x": 4}.get(r["who"], 1)] += r["n"]
    return [out[at] for at in sorted(out)]


def mac_of(view, since):
    rows = view.history.all("SELECT * FROM mac WHERE at >= ? AND at <= ? ORDER BY at", since, view.now)
    return {"cores": 0, "memory": 0, "fan": False, "each": [], "load": 0, "pressure": "fine", "now": None, **view.mac,
            "rows": [[*list(r.values())[:-1], json.loads(r["who"] or "{}")] for r in rows]}


def backlog_of(tickets):
    areas = {}
    for t in tickets:
        if t.state in COLUMNS:
            areas.setdefault(t.area or "No area", [0, 0, 0, 0])[COLUMNS[t.state]] += 1
    return [{"name": name, "n": n} for name, n in sorted(areas.items(), key=lambda one: -sum(one[1]))]


def soon_of(view):
    """The most pressing tickets nobody marked ready."""
    taken = {u.key for u in view.units}
    waiting = [t for t in view.tickets if t.state in ("backlog", "unsorted") and t.priority in (1, 2) and t.key not in taken]
    return [[PRIORITY[t.priority], t.key] for t in sorted(waiting, key=lambda t: t.order)[:5]]


def open_of(view, pending):
    """The issues that nobody marked ready, most pressing first, with what keeps one from starting."""
    taken = {u.key for u in view.units} | set(view.live) | {k for k, a in pending.items() if a.word == "ready"}
    found = [t for t in view.tickets if t.state in ("backlog", "unsorted") and t.key not in taken]
    return [{"key": t.key, "show": shown(t.key), "title": t.title, "release": t.release, "url": t.url,
             "priority": PRIORITY[t.priority] if t.priority else "", "stop": not_ready(t, view.settings),
             "after": [shown(k) for k in t.blockers]} for t in sorted(found, key=lambda t: t.order)[:300]]


def first_words(text):
    return next((" ".join(p.split()) for p in text.split("\n\n") if p.strip() and not p.startswith("#")), "")


def rules_of(rules, merge="ask"):
    run = f"Runs {rules.check} before a merge" if rules.check else ""
    if run and rules.quick:
        run += f", and {rules.quick} while the writer works"
    asks = f"Checks, these rules, {'' if rules.owned else 'build scripts, '}signing and permission files"
    asks += (". “Do not ask me” is on, so lists of packages, saved data and files that hold secrets do not ask." if merge == "auto" else
             ", the list of packages, saved data and anything that holds secrets.")
    asks += f" Also {', '.join(rules.own)}." if rules.own else ""
    asks += " Also the files that have an owner in CODEOWNERS. A build script that is not in it does not ask." if rules.owned else ""
    asks += f" Not {', '.join(rules.excused)}." if rules.excused else ""
    said = {"check.md": run + "." if run else "",
            "rules.md": first_words(rules.rules), "method.md": first_words(rules.method),
            "review.md": first_words(rules.review),
            "protected.txt": asks,
            "never.txt": (f"No agent may run a command with {', '.join(rules.never)} in it. " if rules.never else "")
            + "In every project an agent may stop only what it started, and may not publish or deploy."}
    general = "The general rule that ships with Pushboat."
    return [{"head": head, "text": said[name] or general, "file": f"{RULES}/{name}"} for name, head in RULE_FILES.items()]


def release_cells(view, records, spot):
    out = []
    for name, members in view.releases:
        cells, tokens = [], 0
        for t in members:
            row = records.rows.get(t.key)
            where, value = spot.get(t.key, ("", None))
            if t.key in view.live:
                cell = "w"
            elif where == "ask":
                said = value[1]["said"]
                cell = "q" if not said else "m" if said == "Merged" else "o"
            elif t.state == "done" or row and row["result"] == "merged":
                cell = "m"
            else:
                cell = "s" if row and row["result"] == "stopped" and where != "ready" else "o"
            cells.append([t.key, cell])
            tokens += view.live[t.key].tokens if t.key in view.live else records.tokens(t.key)
        out.append({"name": name, "tokens": tokens, "cells": cells})
    return out


def state(view) -> dict:
    """The answer to GET /api/state."""
    since = view.now - DAY
    pending = {a.key: a for a in view.answers}
    questions = open_questions(view)
    cards = [question_card(view, ask, keys, pending) for ask, keys in questions]
    ready, waiting, parked = queue_of(view, pending)

    # where each ticket stands: in a question, in line, waiting or parked
    spot = {}
    for name, listed in (("ready", ready), ("wait", waiting), ("park", parked)):
        for place, (u, why) in enumerate(listed):
            spot[u.key] = (name, (place, u.key in pending, why))
    for (ask, keys), card in zip(questions, cards):
        for key in keys:
            spot[key] = ("ask", (ask, card))
    for key in view.live:
        spot[key] = ("live", (0, key in pending))

    known = {t.key: t for _, members in view.releases for t in members}
    known.update({t.key: t for t in view.tickets})
    known.update({u.key: u.ticket for u in view.units})
    soon, events = soon_of(view), events_of(view, since)
    keys = {u.key for u in view.units} | set(view.live) | {t.key for _, members in view.releases for t in members}
    keys |= {key for _, key in soon} | {key for _, key, _ in events}
    records = Records(view.history, sorted(keys), since)
    units = {u.key: u for u in view.units}
    tickets = {}
    for key in sorted(keys | set(records.rows)):
        row, ticket = records.rows.get(key), known.get(key)
        done = work(records, key, units.get(key), view.live.get(key), row)
        tickets[key] = {**titled(ticket, row), **ticket_row(view, key, ticket, done, spot)}

    kind = view.hold["kind"] if view.hold else ""
    until = view.hold and view.hold.get("until")
    hold = view.hold and {"until": until, **view.hold, "words": HOLDS[kind], "holds": kind in HOLDING,
                          "after": moment(view, until) if until else ""}
    limit = view.settings.lanes
    running, merging = sum(live.holds for live in view.live.values()), sum(live.merging for live in view.live.values())
    asks = sum(not c["said"] for c in cards)
    on = view.belt.goes_on(view.units)
    stopped = [(u, why) for u, why in waiting if u.key not in on]
    top = headline(asks, view.paused, kind, running, limit, len(ready), len(stopped), merging)
    free = None if stopped else free_lanes(view, running, ready, waiting, cards)  # what stops has a card of its own
    cards = undo_card(view) + cards + sandbox_card(view) + public_card(view) + closed_card(view) + memory_card(view) + faster_card(view, running, ready) + newer_card(view) + note_cards(view, top["case"], kind, running, ready, stopped)

    def since_of(u):
        return datetime.fromisoformat(u.ticket.ready_since).timestamp() if u.ticket.ready_since else view.now
    checking = sum(any(g["k"] == "c" and g["b"] is None for g in live.path) for live in view.live.values())
    return {
        "now": view.now, "tz": view.tz, "name": NAME, "version": VERSION, "build": BUILD, "repo": view.settings.repo, "demo": False, "situation": "",
        "situations": [], "paused": view.paused, "late": 0, "free": free, "hold": hold, "headline": top, "ages": view.ages, "limit": limit,
        "running": running, "merging": merging, "checks": view.settings.checks, "checking": checking, "questions": cards, "tickets": tickets,
        "queue": {"ready": [[u.key, since_of(u)] for u, _ in ready], "waiting": [[u.key, why] for u, why in waiting],
                  "parked": [[u.key, why] for u, why in parked]},
        "tokens": token_rows(view.history, since), "mac": mac_of(view, since), "disks": view.disks,
        "releases": release_cells(view, records, spot), "builds": view.builds, "backlog": backlog_of(view.tickets),
        "last": view.history.last_merges(),
        "open": open_of(view, pending), "fresh": view.fresh and not pending, "soon": soon, "events": events, "merged": merged_of(view), "health": view.health,
        "settings": {**asdict(view.settings), "enough": view.enough, "lane_disk": view.lane_disk}, "roles": view.roles, "agents": view.agents,
        "rules": rules_of(view.rules, view.settings.merge), "connections": view.connections, "newest": view.newest,
    }


def past(view, days) -> dict:
    """The answer to GET /api/history: each of the last `days` days, and their tickets, newest first."""
    since = view.now - days * DAY
    rows = [r for r in view.history.since("tickets", since) if r["result"] in ("merged", "stopped")]
    latest = rows[::-1][:500]
    records = Records(view.history, sorted({r["ticket"] for r in latest}), since)
    out = []
    for ago in range(days):
        at = view.now - (ago + 1) * DAY
        day = [r for r in rows if at < r["end"] <= at + DAY]
        took = [(r["end"] - r["start"] - records.waited(r["ticket"], r["start"], r["end"])) / 60 for r in day if r["result"] == "merged"]
        out.append({"at": at, "merged": len(took), "stopped": len(day) - len(took),
                    "typical": round(median(took)) if took else 0})
    known = {t.key: t for t in view.tickets}
    tickets = []
    for row in latest:
        key = row["ticket"]
        ticket = known.get(key)
        done = work(records, key, row=row)
        tickets.append({"key": key, **titled(None, row), **ticket_row(view, key, ticket, done, {})})
    return {"days": out, "tickets": tickets}
