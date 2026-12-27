"""The six situations the demo switches between, each put into real settings, belt and history files and handed to
page/state.py and usage.py, so the demo shows what the program itself would be given.

Each is the same made-up day with something changed at its end."""
from __future__ import annotations

import json
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path

from pushboat import VERSION, newer, usage
from pushboat.belt import Belt, new_unit, state_of
from pushboat.fakes import birdlist
from pushboat.fakes.birdlist import END, at
from pushboat.fakes.world import FakeWorld
from pushboat.history import History
from pushboat.page import state as page
from pushboat.settings import RULE_FILES, Rules, Settings, write_private
from pushboat.shapes import Proof, PullRequest, Run, Unit, ending
from pushboat.ticket import not_ready

NAMES = ("Questions waiting", "All running", "Nothing can start", "Claude limit reached", "GitHub offline", "Nothing to do")
HOURS, DAYS = (3, 6, 12, 24, 168, 720), (7, 30)
LANES = 6
STORE = "src/sightings/store.js"
ASKS = {
    "926": ("merge", "Merge “Import past sightings from a file”?", "#926 passed its check and review.", 1406),
    "927": ("part", "Build the rest of “Group map pins when zoomed out” first?", "#927 passed its check and review without this part.", 1424),
    "917": ("split", "Split “Offline maps for a whole county” into smaller issues?",
            "It went over its time: 90 minutes without a pull request. Its work is saved. One issue would save a map, the other would open "
            "it offline.", 1361)}
# what the agents said about a finished change, as the runner gives it to the page
TOLD = {
    "926": {"reason": f"It changes {STORE}, which always asks first.", "missing": [], "needs": [],
            "unasked": ["The page for the import says “Sightings” where the issue says “Records”"],
            "noted": ["A file with more than 10,000 rows takes about 20 seconds, and no progress shows"],
            "unchecked": ["Files from Windows, with their different line ends"]},
    "927": {"reason": "", "missing": ["The number on each group of pins: it needs a count that the map data does not have yet"], "needs": [],
            "unasked": [], "noted": [], "unchecked": []}}
IN_LINE = {928: 929, 929: 928}  # two finished changes, tested together at this moment
READY = {"935": (0, "09:12"), "936": (0, "09:12"), "938": (1, "16:00"), "940": (3, "11:00")}  # days ago, at what time
BLOCKED = {"937": ("935",), "939": ("937",), "962": ("961",)}
UNTRUSTED = "Marked ready by someone without write access"
PARKED = {"896": "Stopped after two fix rounds", "806": "Parked by you on Dec 18", "797": "Parked by you on Dec 16"}
WHY = {"m": "", "s": "fix rounds used up: the check failed again",
       "l": "stopped: over its time: 90 minutes without a pull request", "u": "stopped: stopped by you"}
CALM = {"All running": 0.85, "Nothing to do": 0.06, "Claude limit reached": 0.12, "GitHub offline": 0.12, "Nothing can start": 0.5}


def moment(minute):
    return datetime.fromtimestamp(at(minute), birdlist.ZONE)


def clipped(segs, end):
    return [{**g, "b": min(g["b"], end)} for g in segs if g["a"] < end]


class Day:
    """The made-up day as one situation leaves it."""

    def __init__(self, name):
        d = birdlist.day()
        self.name, self.asked = name, name == "Questions waiting"
        self.jobs = [dict(j) for j in d["jobs"]]
        self.chk = [list(m) for m in d["chk"]]
        self.hold = {"GitHub offline": "offline", "Claude limit reached": "limit"}.get(name, "")
        self.ready, self.blocked = list(READY), ["937", "939"]
        self.untrusted, self.unfit, self.parked = ["942"], ["941"], list(PARKED)
        if not self.asked:
            self.ready.insert(0, "961")
            self.blocked.insert(0, "962")
        self.line = [j for j in self.jobs if j["id"] in IN_LINE and name in ("Questions waiting", "All running")]
        for j in self.line:
            j.update(path=[*j["path"], {"k": "c", "a": END - 3, "b": END + 4, "check": 1, "with": [IN_LINE[j["id"]]]}], end=END + 4)
        if self.line:
            self.chk[0].append({"a": END - 3, "b": END + 4, "id": self.line[0]["id"], "line": True})
        self.change()
        self.releases = birdlist.releases(self.jobs)

    def live(self):
        return [j for j in self.jobs if j["end"] > END]

    def cut(self, job, when, result):
        """Ends a lane's ticket at `when`, its checks too."""
        job.update(whole=job["segs"], segs=clipped(job["segs"], when), path=clipped(job["path"], when), end=when, out=when, res=result)
        self.chk = [[{**g, "b": min(g["b"], when)} if g["id"] == job["id"] else g for g in m
                     if g["id"] != job["id"] or g["a"] < when] for m in self.chk]

    def change(self):
        if self.name == "All running":
            g = {"k": "w", "a": END - 4, "b": END + 30}
            self.jobs.append({"L": 5, "id": 961, "segs": [g], "path": [g], "start": END - 4, "end": END + 60, "out": END + 60, "res": "m",
                              "fix": False, "lines": 0})
            self.ready.remove("961")
        elif self.name == "Nothing can start":
            for i, job in enumerate([j for j in self.live() if j["L"] not in (0, 3)]):
                self.cut(job, END - 6 - i * 9, "m")
            first, second = (str(j["id"]) for j in self.live())
            self.ready, self.blocked = [], ["935", "936"]
            self.waits = {"935": (first,), "936": (second,)}
        elif self.hold:
            for job in self.live():
                self.cut(job, END - 12, "m")
                g = {"k": "h", "a": END - 12, "b": END + 30}
                job.update(segs=job["segs"] + [g], path=job["path"] + [g], end=END + 60, out=END + 60)
        elif self.name == "Nothing to do":
            for i, job in enumerate(self.live()):
                self.cut(job, END - 8 - i * 11, "m")
            self.ready, self.blocked, self.untrusted, self.unfit = [], [], [], []

    def done(self):
        """The tickets that ended today. Those that wait for a yes have not."""
        return [j for j in self.jobs if j["end"] <= END and not (self.asked and str(j["id"]) in TOLD)]


def settings():
    return Settings(repo=birdlist.REPO, lanes=LANES, checks=2, merge="protected", phone=True, phone_login="larkspur",
                    started=True, app={"slug": "birdlist-3fa9-builder"}, sandbox="hidden", sandbox_chosen=True, merged_seen=birdlist.NOW.timestamp() - 3 * 3600)


def record(history, day):
    """Writes what real work would have left in the history file."""
    birdlist.fill_tokens(history)
    birdlist.fill_month(history, day.releases)
    birdlist.fill_chats(history)
    birdlist.fill_mac(history, day.jobs, day.chk)
    birdlist.fill_limits(history, day.hold == "limit")
    tickets, spans, runs = [], [], []
    live = {j["id"] for j in day.live()}
    for job in day.jobs:
        if job["id"] in live:
            continue
        key = str(job["id"])
        spans += birdlist.span_rows(job, END)
        runs += birdlist.job_runs(job, min(job["end"], END), birdlist.writer_model(job["id"]))
    for job in day.done():
        key, why = str(job["id"]), WHY[job["res"]]
        if key == "917" and not day.asked:
            why += "; split into #961 and #962"
        result = "merged" if job["res"] == "m" else "stopped"
        tickets.append((f"{key}-{int(at(job['start']))}", key, birdlist.title(job["id"]), birdlist.release_of(job["id"], day.releases),
                        job["L"] + 1, at(job["start"]), at(job["end"]), result, why,
                        sum(g["k"] == "f" for g in job["path"]), job["lines"], 0, int(not job["fix"])))
    history.put("tickets", *tickets)
    history.put("spans", *spans)
    history.put("runs", *runs)


def live_records(day):
    out = {}
    for job in day.live():
        waits = job in day.line
        path = [{"k": g["k"], "a": at(g["a"]), "b": None if g["b"] > END else at(g["b"]),
                 "slot": g.get("check", job["L"] + 1),
                 "note": "" if g["k"] == "c" and g["b"] > END and not waits else "" if g["k"] == "r" and g["b"] > END
                 else birdlist.note_of(job, i)} for i, g in enumerate(job["path"]) if g["a"] < END]
        minutes = sum((min(g["b"], END) - g["a"]) * birdlist.rate(g["k"]) for g in job["segs"] if g["a"] < END)
        out[str(job["id"])] = page.Live(str(job["id"]), 0 if waits else job["L"] + 1, at(job["start"]), path, round(minutes * 1e6),
                                        job["lines"], sum(g["k"] == "f" for g in path), holds=not waits, merging=waits)
    return out


def open_tickets(day):
    """({key: its unit}, every open ticket)."""
    units = {}

    def unit(number, state="ready", **more):
        release = birdlist.release_of(int(number), day.releases)
        ticket = birdlist.ticket(int(number), state=state, release=release, **more.pop("ticket", {}))
        units[number] = Unit(ticket, ready=True, **more)
        return units[number]

    for job in day.live():
        doing = next((g["k"] for g in job["path"] if g["a"] <= END < g["b"]), "")
        unit(str(job["id"]), "started", running=True, writing=doing in ("w", "f"), testing=doing == "c",
             run=Run(moment(job["start"]), lane=job["L"] + 1))
    for key in day.ready:
        ago, clock = READY.get(key, (0, "14:40"))
        since = f"{birdlist.NOW.date().fromordinal(birdlist.NOW.toordinal() - ago)}T{clock}:00-08:00"
        unit(key, ticket={"ready_since": since, "ready_by": "larkspur"})
    waits = getattr(day, "waits", {})
    for key in day.blocked:
        unit(key, ticket={"blockers": waits.get(key, BLOCKED.get(key, ()))})
    for key in day.unfit:
        unit(key, ticket={"body": ""})
    for key in day.untrusted:
        unit(key, ticket={"distrust": UNTRUSTED})
    for u in units.values():
        if not u.run:
            u.unfit = not_ready(u.ticket, settings())
    for number in map(int, day.parked):
        job = next((j for j in day.jobs if j["id"] == number), None)  # 806 and 797 were parked days ago and ran no more
        run = job and Run(moment(job["start"]), ending("stopped", "parked"), moment(job["end"]), lane=job["L"] + 1)
        unit(str(number), "backlog", held=True, run=run)
    if day.asked:
        for key, result in (("926", ending("approve", f"it changes {STORE}")), ("927", ending("approve part", "a part is not built")),
                            ("917", ending("stopped", "over its time: 90 minutes without a pull request"))):
            job = next(j for j in day.jobs if str(j["id"]) == key)
            pr = PullRequest(1000 + int(key), head=key, checks="pass", mergeable="MERGEABLE", opened=moment(job["end"] - 16)) \
                if key in TOLD else None
            unit(key, "started", held=True, pr=pr, told=TOLD.get(key, {}), run=Run(moment(job["start"]), result, moment(job["end"]), lane=job["L"] + 1))
    taken = [u.ticket for u in units.values()]
    split = () if day.asked else ("961", "962")
    taken += [birdlist.ticket(int(k), state="backlog") for k in (*READY, *BLOCKED, "941", "942", *split)
              if k not in units and (day.asked is False or k not in ("961", "962"))]
    taken = list({t.key: t for t in taken}.values())
    return units, taken + birdlist.backlog(taken)


def release_lists(day, open_by_key):
    """Each release's tickets as the tracker would list them, the done ones too."""
    out = []
    gone = {"961", "962"} if day.asked else {"917"}
    for name, numbers in day.releases.items():
        members = [open_by_key.get(str(n)) or birdlist.ticket(n, state="done") for n in numbers if str(n) not in gone]
        out.append((name, members))
    return out


def belt_of(folder, world, day, units):
    """The belt as its last sweep left it, with its two questions asked."""
    belt = Belt(folder, world, birdlist.NOW)
    for key, u in units.items():
        kept = new_unit()
        if key in ASKS and day.asked:
            kind, question, body, asked = ASKS[key]
            kept.update(waiting_on="owner", ask={"kind": kind, "question": question, "body": body, "pick": "", "parts": [],
                                                 "group": "", "cause": u.result, "at": moment(asked).isoformat()})
        elif u.held:
            kept.update(waiting_on="owner", parked=PARKED[key])
        elif u.running:
            doing = next((g["k"] for job in day.live() if str(job["id"]) == key for g in job["path"] if g["a"] <= END < g["b"]), "c")
            kept["proof"] = (Proof("test", f"Being tested with #{IN_LINE[int(key)]}, then merged") if u.key in map(str, (j["id"] for j in day.line))
                             else Proof("agent", f"{page.DOING[doing]} in lane {u.run.lane}"))
        kept["seen"] = [state_of(u, kept["waiting_on"]), u.signs]
        belt.state["units"][key] = kept
    if day.hold == "offline":
        belt.state["offline"] = moment(END - 12).isoformat()
    belt.save()
    return belt


def mac_now(day, history, calm):
    last = history.all("SELECT * FROM mac ORDER BY at DESC LIMIT 2")
    now = {k: (last[0][k] + last[1][k]) / 2 for k in last[0] if k not in ("at", "who", "heat")}
    for name in ("cpu_lanes", "cpu_checks", "mem_lanes", "mem_checks"):
        now[name] *= calm
    st = birdlist.slots()
    heat = (40 if calm < 0.2 else 62) if calm < 0.6 else (st[-1]["heat"] + st[-2]["heat"]) / 2
    q = {"cl": now["cpu_lanes"], "cc": now["cpu_checks"], "ml": now["mem_lanes"], "mc": now["mem_checks"]}
    who = birdlist.who_used(q, END - 0.001, day.jobs, day.chk)
    cpu = birdlist.rounded(now["cpu_lanes"] + now["cpu_checks"] + now["cpu_other"])
    each = [max(6, min(100, cpu + (12 if i < 4 else -10) + i * 37 % 17 - 8)) for i in range(10)]
    used = now["mem_lanes"] + now["mem_checks"] + now["mem_other"]
    return {"cores": 10, "memory": 32, "fan": False, "each": each, "load": round(cpu / 100 * (2.1 if cpu > 80 else 1.1), 1),
            "pressure": "high" if used > 28 else "fine",
            "now": [at(END), *[now[n] for n in ("cpu_lanes", "cpu_checks", "cpu_other", "mem_lanes", "mem_checks",
                                               "mem_other")], birdlist.heat_level(heat), who]}


def line(k, word, head, text, fix="", do=""):
    return {"k": k, "w": word, "head": head, "text": text, "fix": fix, "do": {"fix": do} if do else None}


def checkup(day, mac):
    used = sum(mac["now"][4:7])
    memory = (line("warn", "Overloaded", "Memory has been nearly full for 40 minutes", "4 lanes would finish sooner than 6.",
                   "Use 4 lanes", "lanes") if used > 28 and day.asked
              else line("yes", "Good", "Memory", f"{used:.0f} of 32 GB in use with {page.count(sum(j not in day.line for j in day.live()), 'lane', 'lanes')}."))
    github = (line("no", "No answer", "GitHub", "No answer for 12 minutes. It is asked again every 2 minutes.")
              if day.hold == "offline" else line("yes", "Good", "GitHub", "Signed in as larkspur."))
    return [memory,
            line("warn", "Can be freed", "36 GB sits in old lane folders", "412 GB free. New issues are refused below 15 GB.",
                 "Clean up", "clean"),
            line("warn", "May pause", "This Mac can fall asleep during a run",
                 "It slept for 18 minutes in the last day while a lane was running.", "Keep it awake", "awake"),
            github,
            line("yes", "Good", "Claude Code", "Signed in."),
            line("yes", "Good", "The check command", "npm test takes about 4 minutes and last passed at 2:35 PM."),
            line("yes", "Good", "Phone access", "Tailscale is on. Your own devices can open this page.")]


def builds():
    """The release the project builds itself: three builds and their steps."""
    names = ("Cut", "Unit tests", "Map tests", "Package", "Upload", "Approved", "Testers")
    raw = (("1.4, build 212", "2:05 PM", "Package failed.", ("y20 sec", "y3 min", "y6 min", "n2 min", "o", "o", "o")),
           ("1.4, build 211", "9:40 AM", "Waiting for Apple to approve it.",
            ("y20 sec", "y3 min", "y7 min", "y4 min", "y5 min", "o", "o")),
           ("1.3.2, build 209", "Dec 18", "With testers.",
            ("y20 sec", "y3 min", "y6 min", "y4 min", "y5 min", "y19 h", "y1 min")))
    note = "The signing certificate expired on Dec 20. Renew it, then run this step again."
    out = []
    for name, when, words, results in raw:
        steps = [{"t": t, "k": {"y": "yes", "n": "no", "o": "off"}[r[0]], "took": r[1:], "note": note if r[0] == "n" else "",
                  "do": {"rerun": f"{name}/{t}"} if r[0] == "n" else None} for t, r in zip(names, results)]
        out.append({"name": name, "when": when, "words": words, "steps": steps})
    return out


RULES = Rules(check="npm test", quick="npm run test:quick", own=(STORE,), never=("scripts/reset-db.sh",),
              rules="Leave the sample data alone. Keep every screen usable with no signal.",
              method="Find the cause first, make the smallest change, prove it on the running app.",
              review="Every change. A lost sighting or a broken screen blocks the merge.",
              files=tuple(RULE_FILES))

AGENTS = [{"k": "yes", "w": "Proven", "head": "Claude Code", "text": "Agents use a token of their own. It is in the Keychain of this Mac."}]
ROLES = {"agents": ["Claude Code"], "models": {"Claude Code": ["Opus", "Sonnet", "Haiku"]}}


def connection(k, word, head, text, **more):
    return {"k": k, "w": word, "head": head, "text": text, **more}


CONNECTIONS = [
    connection("yes", "Connected", "GitHub",
               "You are larkspur. The agents’ work is opened as birdlist-3fa9-builder, on this one repository."),
    connection("yes", "On", "Your phone", "Tailscale shares this page with your own devices. Do not turn this on if other people have an account on this Mac. They could then press the buttons here.", phone=True),
    connection("yes", "Files hidden", "Mac account", "The agents see only their copy of the project and the tools on this Mac. Everyone with an account on this Mac can read this page.")]
DISKS = [{"name": "Macintosh HD", "free": 412, "total": 994, "parts": [61, 118, 403], "floor": 15},
         {"name": "Work drive", "free": 1200, "total": 2000, "parts": [90, 240, 470], "floor": 15}]
DISK_CHOICES = [["", "Macintosh HD, 412 GB free"], ["Work drive", "Work drive, 1200 GB free"]]


def newest_of(name, now):
    """What the last look for a newer version found. When nothing runs, there is one, because that is the moment to install it."""
    *first, last = newer.numbers(VERSION)
    found = name == "Nothing to do"
    version = ".".join(map(str, (*first, last + found)))
    return {"version": version, "at": now - 3 * 3600, "newer": found, "hidden": False, "command": newer.UPDATE}


def build(name, folder) -> page.View:
    """One situation as real files in `folder`, and what the program would know from them."""
    folder = Path(folder)
    day, chosen = Day(name), settings()
    write_private(folder / "settings.json", json.dumps(asdict(chosen), indent=2) + "\n")
    history = History(folder / "history.db")
    record(history, day)
    units, tickets = open_tickets(day)
    belt = belt_of(folder, FakeWorld(folder, chosen, birdlist.NOW), day, units)
    mac = mac_now(day, history, CALM.get(name, 1))
    hold = {"offline": {"kind": "offline", "since": at(END - 12), "until": None},
            "limit": {"kind": "limit", "since": at(1428), "until": at(1290) + 5 * 3600}}.get(day.hold)
    github = 12 * 60 if day.hold == "offline" else 20
    now = at(END)
    return page.View(
        now=now, tz=-480, settings=chosen, belt=belt, history=history, units=list(units.values()), live=live_records(day),
        tickets=tickets, releases=release_lists(day, {t.key: t for t in tickets}), rules=replace(RULES), hold=hold,
        ages=[["Lanes", now - 6], ["GitHub", now - github], ["Issues", now - 120], ["Tokens", now - 21]],
        mac=mac, enough={"lanes": 4, "checks": 2}, disks=DISKS, lane_disk={"value": "", "choices": DISK_CHOICES}, builds=builds(), health=checkup(day, mac), agents=AGENTS,
        roles=ROLES, connections=CONNECTIONS, newest=newest_of(name, now))


def data(name, folder):
    """Everything the page can ask for in one situation."""
    view = build(name, folder)
    state = {**page.state(view), "demo": True, "situation": name, "situations": list(NAMES)}
    out = {"state": state,
            "history": {"days": {str(n): page.past(view, n) for n in DAYS}},
            "usage": {"hours": {str(n): usage.usage(view.history, view.settings, view.now, n) for n in HOURS}},
            "setup": setup_state()}
    view.history.db.close()
    return out


def check(k, word, head, text, fix="", **more):
    return {"k": k, "w": word, "head": head, "text": text, "fix": fix, "main": False, **more}


def setup_state():
    """The first-time setup page on a Mac that is signed in and has chosen its project, as static/setup.js describes it."""
    def at(step, *row, **more):
        return {**check(*row, **more), "main": bool(more), "step": step}
    return {
        "account": "own", "login": "larkspur", "repo": birdlist.REPO, "repos": [birdlist.REPO, "larkspur/website", "sam/fieldnotes"],
        "shared": ["sam/fieldnotes"], "main": "main", "branches": ["main", "next"],
        "checks": [
            at("in", "yes", "Signed in", "GitHub", "You are larkspur."),
            at("in", "yes", "Signed in", "Claude Code", "Agents use a token of their own. It is in the Keychain of this Mac."),
            at("agents", "warn", "Needs you", "Create the name", "GitHub opens with everything filled in. Press the green button there.",
               "Create it", do={"setup": {"identity": True}}),
            at("agents", "mu", "Next", "Allow it to use your repository",
               f"On GitHub, choose Only select repositories and pick {birdlist.REPO}."),
            at("issues", "warn", "Needs you", "The ready label and an issue form",
               "The label says what can start. The form asks for what an agent needs. It adds a few labels and one file on main.",
               "Add them", do={"setup": {"prepare": True}})],
        "steps": [{"id": "in", "need": ""}, {"id": "project", "need": ""}, {"id": "agents", "need": "create the agents’ name"},
                  {"id": "tests", "need": "choose how a change is tested"}, {"id": "issues", "need": "add the ready label"},
                  {"id": "settings", "need": ""}],
        "test": {"how": "found", "command": "npm test", "corrected": False, "better": "", "source": "package.json", "trial": None},
        "sandbox": {"level": "hidden", "read": [], "apple": False, "watch": False, "token": "saved"},
        "tracker": "github",
        "linear": {"key_url": "https://linear.app/settings/account/security", "saved": False, "label": "", "team": "", "teams": []},
        "ready": {"text": "Three people can add the ready label.", "warning": ""},
        "lanes": 2, "disk": {"value": "", "choices": DISK_CHOICES}, "merge": "ask", "public": False,
        "needs": ["create the agents’ name", "choose how a change is tested", "add the ready label"], "started": False}
