"""The made-up project larkspur/birdlist: its tickets, its day, its month, its chats and its Mac.

Everything comes from fixed random numbers, so it is the same every time. The clock stands at 2:40 PM on Dec 21,
2026. Times inside this file are minutes, where 1440 is that moment and 0 is a day before it."""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from functools import cache

from pushboat.page.state import and_list
from pushboat.shapes import SOURCES, Ticket

REPO = "larkspur/birdlist"
ZONE = timezone(timedelta(hours=-8))
NOW = datetime(2026, 12, 21, 14, 40, tzinfo=ZONE)
END = 1440
DAY = 86400
MASK = 0xFFFFFFFF


def at(minute):
    """A minute of the made-up day as seconds since 1970."""
    return NOW.timestamp() - (END - minute) * 60


def rnd(seed):
    """Small repeatable random numbers: the same 32-bit steps wherever they are run."""
    state = seed

    def draw():
        nonlocal state
        state = (state + 0x6D2B79F5) & MASK
        t = ((state ^ (state >> 15)) * (1 | state)) & MASK
        t = ((t + ((t ^ (t >> 7)) * (61 | t) & MASK)) & MASK) ^ t
        return (t ^ (t >> 14)) / 4294967296
    return draw


def rounded(x):
    return math.floor(x + 0.5)


# ---- the tickets
NAMES = {
    797: "Import photos from a camera card", 806: "Dark map tiles", 917: "Offline maps for a whole county",
    926: "Import past sightings from a file", 935: "Filter the list by season", 936: "Share one sighting as a link",
    938: "Show sunrise time on the day view", 940: "Bigger tap area on the count buttons", 937: "Edit a saved sighting",
    939: "Add a photo to a sighting", 941: "Make the map nicer", 942: "Show results while you type", 943: "Zoom to my county",
    944: "Show rain on the map", 945: "Rename a saved place", 946: "Search misses names with an accent",
    947: "Print a month of sightings", 948: "A shared list shows the wrong owner", 949: "Sort places by distance",
    950: "Pick a photo for a list", 951: "Saved maps disappear after an update", 952: "Show the last sighting on a map pin",
    953: "Add a note to a county", 954: "Hide a species from the list", 955: "Mute one shared list", 956: "Show the tide time",
    957: "Add a second home county", 958: "Undo a merged list", 959: "Show who added a sighting",
    960: "Copy a list to a new year", 961: "Save a county map to the phone", 962: "Open a saved map with no signal"}

GOALS = {
    797: "Photos on a camera card show up as sightings to confirm.", 806: "The map is easy on the eyes before dawn.",
    917: "A birder can download a county and use the map with no signal.",
    926: "Someone moving from a spreadsheet brings every past sighting with them.",
    935: "The list can show only winter birds, or only summer ones.",
    936: "A link opens one sighting for someone without an account.", 938: "The day view says when the sun comes up.",
    940: "The plus and minus buttons work with gloves on.", 937: "A wrong count or place can be corrected later.",
    939: "A sighting can carry one photo.", 941: "No goal line in the issue.", 942: "Results show while you type.",
    943: "One tap brings the map to your county.", 944: "Rain shows on the map for the next six hours.",
    946: "Typing \"cafe\" finds \"café\".", 948: "A shared list shows the person who made it.",
    951: "Saved maps are still there after the app updates.", 961: "A county map can be saved to the phone.",
    962: "A saved map opens with no signal."}

POOL = (
    "Count sightings by month", "Fix the blank species photo", "Group map pins when zoomed out", "Sort the list by date",
    "Keep the draft when a call comes in", "Show the bird of the day", "Correct the hawk range map", "Add a home screen widget",
    "Read bird names aloud", "Undo a deleted sighting", "Show wind on the day view", "Fix the count on shared lists",
    "Larger text on the species page", "Remember the last map position", "Save a sighting with no signal",
    "Search finds birds by color", "Weekly email of new species", "Show the sound of a call",
    "Warn before a sync runs on cellular", "Fix the owl silhouette", "Add wing shape to search", "Show a year on one screen",
    "Swipe between species", "Fix the time zone on trips", "Mark a sighting as unsure", "Show how rare a bird is here",
    "Add gulls to the size filter", "Keep the map still while typing", "Show a list as a table", "Faster first load of photos",
    "Fix the duck and goose mix-up", "Add a county to a trip", "Show the season on each photo", "Fix the badge count",
    "Drop old map tiles", "Say when a photo is too dark", "Fix the feeder reminder")

PLACES = (
    "the photo viewer", "the day view", "the species page", "the trip list", "the map legend", "the search box",
    "the share sheet", "the badge screen", "the settings page", "the photo picker", "the sound player", "the count buttons",
    "the welcome screen", "the widget", "the sign-in page", "the list header", "the notes field", "the date picker",
    "the county picker", "the friends list", "the sync screen", "the export file", "the reminder page", "the rare bird alert",
    "the season chart")
CHANGES = ("Speed up ", "Larger text in ", "Dark colors for ", "Voice labels for ", "Landscape layout for ",
           "Fix the spacing in ", "Fix a crash in ")


def title(number):
    if number in NAMES:
        return NAMES[number]
    if number >= 898:
        return POOL[number % len(POOL)]
    k = 897 - number
    return CHANGES[k % 7] + PLACES[k % 25]


PRIORITIES = {935: 2, 917: 2, 961: 2, 962: 2, 936: 3, 938: 3, 951: 1, 948: 1, 946: 2, 944: 2, 943: 2}
# when each was filed, only where the order matters; the rest are filed in the order of their numbers
FILED = {961: "2026-12-10T09:00", 962: "2026-12-10T09:01", 917: "2026-12-10T08:00", 896: "2026-12-01", 806: "2026-12-02",
         797: "2026-12-03", 951: "2026-12-04", 948: "2026-12-05", 946: "2026-12-06", 944: "2026-12-07", 943: "2026-12-08"}
AREAS = ("Offline maps", "Shared lists", "Sound ID", "Website", "")
AREA = {917: "Offline maps", 961: "Offline maps", 962: "Offline maps", 806: "Offline maps", 935: "Sound ID", 938: "Offline maps",
        940: "Website", 936: "Shared lists", 937: "Shared lists", 939: "Offline maps", 941: "Offline maps", 942: "Sound ID",
        896: "Shared lists", 797: "Offline maps", 926: "Shared lists"}
# how many of the other open tickets of each area are waiting to be marked ready, and how many are not sorted
BACKLOG = {"Offline maps": (16, 2), "Shared lists": (11, 0), "Sound ID": (9, 3), "": (8, 4), "Website": (4, 0)}
OPEN = 70


def url(number):
    return f"https://github.com/{REPO}/issues/{number}"


def ticket(number, **more):
    fields = {"title": title(number), "priority": PRIORITIES.get(number, 4), "created": FILED.get(number, f"2026-12-12T{number:05}"),
              "area": AREA.get(number, AREAS[number % 5]), "url": url(number), "release": release_of(number),
              "body": f"## Goal\n{GOALS[number]}\n" if number in GOALS else "", **more}
    return Ticket(str(number), **fields)


def backlog(taken):
    """The open tickets nobody marked ready, so that with `taken` there are OPEN of them in all."""
    want = OPEN - len(taken)
    unsorted = [area for area, (_, n) in BACKLOG.items() for _ in range(n)]
    named = [n for n in range(943, 961)]
    numbers = named + list(range(963, 963 + want - len(named)))
    have = {area: 0 for area in BACKLOG}
    out = []
    for i, number in enumerate(numbers):
        if i >= want - len(unsorted):
            area, state = unsorted[i - (want - len(unsorted))], "unsorted"
        else:
            # the area furthest below its share of the backlog takes the next one
            area = max(BACKLOG, key=lambda a: BACKLOG[a][0] / (have[a] + 1))
            have[area], state = have[area] + 1, "backlog"
        name = NAMES.get(number) or POOL[number % len(POOL)]
        out.append(ticket(number, title=name, area=area, state=state))
    return out


# ---- the day
@cache
def day():
    """Every run of the last 24 hours: its lane, its ticket, what it did and when, and the two checks."""
    r = rnd(3869)
    free, checks, jobs, chk = [4, 0, 11, 7, 2, 18], [0, 0], [], [[], []]
    n, fixes, limit = 868, 0, False
    while True:
        lane = free.index(min(free))
        t = free[lane]
        if t >= END - 4:
            break
        if lane == 5 and t > 1400:
            free[5] = 9999
            continue
        number, segs = n, []
        n += 1

        def push(kind, length):
            nonlocal t
            segs.append({"k": kind, "a": t, "b": t + length})
            t += length

        def check():
            nonlocal t
            m = 0 if checks[0] <= checks[1] else 1
            start = max(t, checks[m]) + 1
            length = 3 + r() * 6
            chk[m].append({"a": start, "b": start + length, "id": number})
            checks[m] = start + length + 1
            t = start + length

        night = 560 < t < 900
        result, fix = "m", False
        if not limit and lane < 5 and t > 1270:
            limit, result = True, "l"
            push("w", 90)
        else:
            push("w", 13 + r() ** 1.9 * 46)
            check()
            fix = r() < 0.24
            if fix:
                fixes += 1
                push("f", 6 + r() * 13)
                check()
            if fix and fixes % 9 == 4:
                result = "s"
                push("f", 6 + r() * 9)
                check()
            else:
                push("r", 4 + r() * 8)
        lines = rounded(14 + r() ** 2.2 * 520)
        jobs.append({"L": lane, "id": number, "segs": segs, "start": segs[0]["a"], "end": t, "fix": fix, "res": result,
                     "lines": lines})
        free[lane] = t + 2 + (12 + r() * 60 if night else 14 + r() * 26 if r() < 0.16 else r() * 6)
    off = 934 - n + 1
    for one in jobs + chk[0] + chk[1]:
        one["id"] += off
    by = {j["id"]: j for j in jobs}
    for j in jobs:
        j["path"] = list(j["segs"])
    for m, lane_checks in enumerate(chk):
        for g in lane_checks:
            by[g["id"]]["path"].append({"k": "c", "a": g["a"], "b": g["b"], "check": m + 1})
    for j in jobs:
        j["path"].sort(key=lambda g: g["a"])
        j["out"] = j["end"]  # when it gave its lane away
    merge_line(jobs, chk)
    return {"jobs": jobs, "chk": chk}


LATE = (926, 927, 928, 929)  # finished last: each situation says itself where they stand
GROUP = 5


def merge_line(jobs, chk):
    """The finished changes, tested together with the newest main branch, one group after the other. One whose own test had the newest main
    branch already merges at once. Moves the end of each to its merge."""
    r, moved, free = rnd(41), 0, 0
    left = sorted((j for j in jobs if j["res"] == "m" and j["end"] <= END and j["id"] not in LATE), key=lambda j: j["end"])
    while left:
        now = max(free, left[0]["end"])
        group = [j for j in left if j["end"] <= now][:GROUP]
        left = [j for j in left if j not in group]
        if len(group) > 1 or max(g["a"] for g in group[0]["path"] if g["k"] == "c") < moved:
            length = 3 + r() * 3
            begin, place = min((first_gap(spans, now, length), m) for m, spans in enumerate(chk))
            for j in group:
                j["path"].append({"k": "c", "a": begin, "b": begin + length, "check": place + 1, "with": [one["id"] for one in group if one is not j]})
                j["end"] = begin + length
            chk[place].append({"a": begin, "b": begin + length, "id": group[0]["id"], "line": True})
            now = begin + length
        moved = free = now


def first_gap(spans, start, length):
    """The first minute from `start` at which this place to test is free for that long."""
    for g in sorted(spans, key=lambda g: g["a"]):
        if g["b"] > start and g["a"] < start + length:
            start = g["b"]
    return start


def rate(kind):
    """Millions of tokens a minute."""
    return 0.022 if kind == "r" else 0.0124


@cache
def slots():
    """This Mac and the tokens used, over each five minutes of the day."""
    d, q, out, heat = day(), rnd(7), [], 0.0
    for i in range(END // 5):
        x = i * 5

        def on(g):
            return g["a"] < x + 5 and g["b"] > x
        w = sum(1 for j in d["jobs"] for g in j["segs"] if on(g) and g["k"] != "r")
        v = sum(1 for j in d["jobs"] for g in j["segs"] if on(g) and g["k"] == "r")
        c = sum(1 for m in d["chk"] if any(map(on, m)))
        cl = w * 8.2 + v * 3 + q() * 7
        cc = c * (13 + q() * 8)
        co = 6 + q() * 7
        s = min(1, 98 / (cl + cc + co))
        heat = heat * 0.88 + ((cl + cc + co) * s) * 0.12
        daytime = x < 500 or x > 940
        chat = (q() * 0.95 if q() < 0.42 else 0.05) if daytime else 0.01
        out.append({"cl": cl * s, "cc": cc * s, "co": co * s, "ml": w * 3.3 + v * 1.4, "mc": c * 2.9,
                    "mo": 8.6 + math.sin(i / 40) * 0.7, "heat": heat, "tw": w * 0.062 + q() * 0.03, "tr": v * 0.11, "tc": chat})
    return out


@cache
def month():
    """The 29 days before today: merged, stopped, millions of tokens by job and the middle time to merge."""
    r, out = rnd(19), []
    for i in range(1, 30):
        week = 0.7 if i % 7 in (1, 2) else 1
        g = 1 - i * 0.011
        merged = rounded((92 + r() * 34) * week * g)
        stopped = math.floor(r() * 4)
        w = (50 + r() * 16) * week * g
        v = (24 + r() * 9) * week * g
        c = 18 + r() * 34
        out.append({"ago": i, "m": merged, "s": stopped, "w": w, "r": v, "c": c,
                    "mid": rounded(56 + r() * 16 - (30 - i) * 0.2)})
    return out


# ---- the chats
# name, first minute, last minute, weight, the longest it got (thousands), times it was summarized
CHATS = (("Plan version 1.5", 1000, 1440, 5, 480, 1), ("Design offline maps", 1120, 1440, 3.2, 360, 0),
         ("Sort the backlog", 940, 1180, 3, 290, 0), ("Read the crash reports", 1290, 1440, 2, 172, 0),
         ("Answer tester feedback", 960, 1060, 2.4, 148, 0), ("Reply to a bug report", 1250, 1400, 1.1, 118, 0),
         ("Try three icons", 1330, 1440, 1.4, 104, 0), ("Choose a map provider", 0, 260, 4, 455, 1),
         ("Write the 1.3.2 notes", 180, 420, 2.5, 330, 0), ("Name the badge levels", 300, 500, 1.5, 214, 0),
         ("", 0, 1440, 0.9, 80, 0))


def chat_slots():
    """{chat index: {slot: millions of tokens}}: each five minutes of chat shared out by weight among the open chats."""
    out = {i: {} for i in range(len(CHATS))}
    for i, q in enumerate(slots()):
        x = i * 5
        on = {k: c[3] for k, c in enumerate(CHATS) if c[1] <= x < c[2]}
        for k, weight in on.items():
            out[k][i] = q["tc"] * weight / sum(on.values())
    return out


def grow(name, top, cut_count, millions):
    """The size one chat had at each step, in thousands, and the steps right after a summary."""
    r, begin = rnd(top * 7 + len(name)), 62
    segs = []
    for i in range(cut_count + 1):
        low = begin + 14 if i else begin
        high = top * 0.55 if cut_count and i == cut_count else top * (0.8 + 0.12 * (i % 2)) if i else top
        segs.append((low, max(low + 20, high)))
    way = sum(b - a for a, b in segs)
    mean = sum((b - a) / way * (a + b) / 2 for a, b in segs)
    steps = max(6, rounded(millions * 1000 / mean))
    sizes, cuts = [], []
    for i, (low, high) in enumerate(segs):
        m = max(3, rounded(steps * (high - low) / way))
        added = [0.35 + r() ** 6 * 7 for _ in range(m - 1)]
        total, y = sum(added), low
        if i:
            cuts.append(len(sizes))
        sizes.append(y)
        for d in added:
            y += d / total * (high - low)
            sizes.append(y)
    return sizes, cuts


# ---- which release each ticket is in
def releases(jobs=None):
    """{release name: ticket numbers}, as the tracker would list them once today's `jobs` stand as they do."""
    jobs = jobs or day()["jobs"]
    ended = sorted((j for j in jobs if j["end"] <= END), key=lambda j: j["end"])
    merged = [j["id"] for j in ended if j["res"] == "m" and j["end"] >= 720 and j["id"] != 926]
    live = [j["id"] for j in jobs if j["end"] > END and j["id"] < 935]
    second = [n for i, n in enumerate(merged) if i % 5 == 2]
    first = [n for i, n in enumerate(merged) if i % 5 != 2]
    return {"Version 1.4": first + live[:4] + [896, 917, 961, 962, 926, 935, 943, 944, 946, 948, 951, 952],
            "Version 1.5": second + live[4:] + [936, 938, 940, 937, 939, 941, 942, 945, 947, 949, 950, *range(953, 961)],
            "Version 1.3.2": list(range(752, 774))}


def release_of(number, listed=None):
    return next((name for name, numbers in (listed or releases()).items() if number in numbers), "")


def old_tokens(number):
    """Millions of tokens for a ticket merged before today."""
    return 0.35 + (number * 37 % 60) / 100


# ---- the history file
def spread(total, shares):
    """`total` shared out in proportion to `shares`, in whole numbers that add up to it."""
    whole, running, done, out = sum(shares), 0, 0, []
    for share in shares:
        running += share
        upto = round(total * running / whole) if whole else 0
        out.append(upto - done)
        done = upto
    return out


# what a ticket's lanes and a chat re-read, in percent, in the order of SOURCES
CHAT_SOURCES, LANE_SOURCES = (22, 14, 26, 11, 13, 11, 3), (36, 26, 22, 14, 0, 2, 0)


def mix(hour, w, r, c):
    """Which model did it, and what kind of token it was, for the writers, reviewers and chats of one hour."""
    opus = w * (0.1 + 0.022 * (hour * 37 % 11))
    haiku = w * (0.05 + 0.006 * (hour * 13 % 7))
    sonnet_chat = c * (0.18 + 0.035 * (hour * 29 % 9))
    written = 0.009 + 0.001 * (hour * 11 % 5)
    return {"w": {"Opus": opus, "Haiku": haiku, "Sonnet": w - opus - haiku}, "r": {"Opus": r},
            "c": {"Sonnet": sonnet_chat, "Opus": c - sonnet_chat},
            "reread": {"w": 0.93 + 0.004 * (hour * 23 % 7), "r": 0.91, "c": 0.955 + 0.003 * (hour * 17 % 6)}, "written": written}


def token_rows(when, hour, w, r, c):
    """Rows of the tokens table for one stretch of time. w, r and c are millions of tokens."""
    split, rows = mix(hour, w, r, c), []
    for who in ("w", "r", "c"):
        shares = CHAT_SOURCES if who == "c" else LANE_SOURCES
        for model, millions in split[who].items():
            total = round(millions * 1e6)
            reread = round(total * split["reread"][who])
            written = round(total * split["written"])
            for i, (source, part) in enumerate(zip(SOURCES, spread(reread, shares))):
                if part or not i:
                    rows.append((when, who, model, source, 0 if i else total - reread - written, part, 0 if i else written))
    return rows


def parts(total, share_reread, share_written):
    """(new input, re-read, written) of `total` tokens."""
    reread, written = round(total * share_reread), round(total * share_written)
    return total - reread - written, reread, written


def run_row(number, role, model, start, end, tokens, peak, attempt, result):
    """One agent run. start and end are seconds; a lane holds 10K before any work."""
    fresh, reread, written = parts(tokens, 0.91 if role == "reviewer" else 0.94, 0.011)
    steps = max(2, rounded((end - start) / 30))
    sources = {"start": 10_000 * (steps - 1)}
    return (f"{number}-{role}-{int(start)}", str(number), role, "claude", model, start, end, fresh, reread, written,
            round(peak), steps, attempt, result, json.dumps(sources))


def peak_of(job, i, g):
    """How long a run's conversation got, in thousands: longer the longer it ran."""
    begin = {"r": 22, "f": 40}.get(g["k"], 12)
    return begin + (g["b"] - g["a"]) * 1.9 + (job["id"] * 31 + i * 17) % 23


def job_runs(job, upto, model):
    """The runs of one ticket today, up to the minute `upto`. A ticket's tokens are shared out among its runs by how long
    each conversation got. A ticket a situation cut short keeps the tokens of its whole day, in `whole`."""
    agents = [g for g in job["segs"] if g["k"] in "wfr" and g["a"] < upto]
    writers = [(i, g) for i, g in enumerate(agents) if g["k"] != "r"]
    out = []
    for group, review in ((writers, False), ([(i, g) for i, g in enumerate(agents) if g["k"] == "r"], True)):
        counted = [g for g in job.get("whole", job["segs"]) if g["k"] in "wfr" and (g["k"] == "r") == review and g["a"] < END]
        total = round(sum((min(g["b"], END) - g["a"]) * rate(g["k"]) for g in counted) * 1e6)
        for (i, g), tokens in zip(group, spread(total, [peak_of(job, i, g) ** 2 for i, g in group])):
            out.append(run_row(job["id"], "reviewer" if review else "writer",
                               "Opus" if review else model if g["k"] == "w" else "Sonnet", at(g["a"]), at(min(g["b"], upto)),
                               tokens, peak_of(job, i, g) * 1000, "again" if g["k"] == "f" else "first", ""))
    return out


def writer_model(number):
    """About one ticket in five is hard enough for the stronger model."""
    return "Opus" if number % 9 in (2, 6) else "Sonnet"


def fill_tokens(history):
    """Everything used today and on the 29 days before, by who, model and source."""
    rows = []
    for i, q in enumerate(slots()):
        rows += token_rows(int(at(i * 5)), i // 12, q["tw"], q["tr"], q["tc"])
    for d in month():
        rows += token_rows(int(at(END) - d["ago"] * DAY - DAY / 2), d["ago"], d["w"], d["r"], d["c"])
    others = {}  # chats of other projects on this Mac: two for each five of this one
    for when, who, _, _, *n in rows:
        others[when] = others.get(when, 0) + (sum(n) if who == "c" else 0)
    history.put("tokens", *rows, *((when, "x", "", "", *parts(round(n * 0.4), 0.96, 0.01)) for when, n in others.items() if n))


def fill_month(history, listed):
    """The tickets that ended on the 29 days before today, with their runs. Numbers below 752 are used again and again."""
    r, tickets, runs, merged_before, stopped_before = rnd(23), [], [], 0, 0
    release_days = {4: list(range(752, 774))}
    for d in month():
        middle = at(END) - d["ago"] * DAY - DAY / 2
        count = d["m"] + d["s"]
        named = release_days.get(d["ago"], [])  # merged late in the day, so on the date the release shows
        numbers = []
        while len(numbers) < d["m"] - len(named):
            merged_before += 1
            numbers.append(751 - (merged_before - 1) % 650)
        numbers += named
        for _ in range(d["s"]):  # numbers of their own, so a ticket that stopped never counts as merged
            stopped_before += 1
            numbers.append(100 - (stopped_before - 1) % 100)
        lengths = [(0.6 + 0.8 * r()) for _ in range(count)]
        lengths[count // 2] = 1
        fixed = [r() < 0.24 for _ in range(count)]
        for i, number in enumerate(numbers):
            start = middle - 11 * 3600 + i * 22 * 3600 / count
            took = d["mid"] * 60 * lengths[i]
            end = start + took
            result = "merged" if i < d["m"] else "stopped"
            # no bigger than today's, so today's stay the biggest
            millions = old_tokens(number) if number in named else 0.66 if result == "stopped" else 0.3 + 0.3 * lengths[i] / 1.4
            tokens = round(millions * 1e6)
            writes = spread(round(tokens * 0.68), [4, 3] if fixed[i] else [1])
            stretches = [("writer", writer_model(number), 0, 0.5, writes[0], "first")]
            if fixed[i]:
                stretches.append(("writer", "Sonnet", 0.5, 0.75, writes[1], "again"))
            stretches.append(("reviewer", "Opus", 0.86, 1, tokens - sum(writes), "first"))
            for role, model, a, b, n, attempt in stretches:
                peak = (22 if role == "reviewer" else 40 if attempt == "again" else 12) + took / 60 * (b - a) * 1.9
                runs.append(run_row(number, role, model, start + a * took, start + b * took, n, (peak + i % 23) * 1000,
                                    attempt, ""))
            tickets.append((f"{number}-{int(start)}", str(number), title(number), release_of(number, listed), 1 + i % 6, start, end,
                            result, "" if result == "merged" else "fix rounds used up: the check failed again",
                            int(fixed[i]), rounded(14 + r() ** 2.2 * 520), 0, int(not fixed[i])))
    history.put("tickets", *tickets)
    history.put("runs", *runs)


def fill_chats(history):
    """Today's named chats with their five-minute counts, and the chats of the weeks before."""
    counted, rows, slot_rows = chat_slots(), [], []
    ranks = {0: 0, 1: 1, 3: 2}
    for k, (name, first, last, _, top, cut_count) in enumerate(CHATS):
        if not name:
            continue
        total = sum(counted[k].values())
        sizes, cuts = grow(name, top, cut_count, total)
        reread = 0.972 - 0.004 * ranks.get(k, 3)
        for i, millions in counted[k].items():
            slot_rows.append((name, int(at(i * 5)), *parts(round(millions * 1e6), reread, 0.011)))
        rows.append(chat_row(name, at(first), at(last), round(total * 1e6), reread, top, sizes, cuts))
    history.put("chats", *rows)
    history.put("slots", *slot_rows)
    fill_older_chats(history)


def chat_row(name, start, end, tokens, reread, top, sizes, cuts):
    fresh, again, written = parts(tokens, reread, 0.011)
    sources = dict(zip(SOURCES, spread(again, CHAT_SOURCES)))
    models = dict(zip(("Opus", "Sonnet"), spread(tokens, (7, 3))))
    return (name, name, start, end, fresh, again, written, top * 1000, json.dumps(models), json.dumps(sources),
            json.dumps([round(s, 1) for s in sizes]), json.dumps(cuts))


# name, its share of all chat tokens of its stretch, how long it got (thousands), times it was summarized
WEEK_CHATS = (("Redesign the species page", 0.23, 560, 1), ("Move photos to new storage", 0.16, 430, 1),
              ("Write the help pages", 0.12, 380, 0), ("Try the maps with no signal", 0.08, 290, 0), ("Choose a photo picker", 0.06, 180, 0))
MONTH_CHATS = (("Plan version 1.4", 0.23, 720, 3), ("Rebuild the sync", 0.16, 610, 2), ("Plan version 1.3", 0.12, 560, 1),
               ("Sort the fall backlog", 0.08, 430, 1), ("Compare map styles", 0.06, 310, 0))


def fill_older_chats(history):
    """The five biggest chats of the last week and of the month before it. Each is its own chat, so its steps and its
    tokens tell one story."""
    week = sum(q["tc"] for q in slots()) + sum(d["c"] for d in month()[:6])
    months = sum(q["tc"] for q in slots()) + sum(d["c"] for d in month())
    for chats, all_tokens, days in ((WEEK_CHATS, week, range(1, 7)), (MONTH_CHATS, months, range(7, 30))):
        for name, share, top, cut_count in chats:
            millions = all_tokens * share
            sizes, cuts = grow(name, top, cut_count, millions)
            history.put("chats", chat_row(name, at(END) - days[-1] * DAY, at(END) - days[0] * DAY, round(millions * 1e6), 0.965,
                                          top, sizes, cuts))
            history.put("slots", *((name, int(at(END) - ago * DAY - DAY / 2), *parts(n, 0.965, 0.011))
                                   for ago, n in zip(days, spread(round(millions * 1e6), [1] * len(days)))))


def heat_level(heat):
    return 3 if heat > 74 else 2 if heat > 56 else 1


# processor and memory each kind of work takes, to share a five minutes' total among lanes
SHARE = {"w": (8.2, 3.3), "f": (8.2, 3.3), "r": (3, 1.4), "c": (0.6, 1), "h": (0, 1)}


def who_used(q, minute, jobs, chk):
    """{"Lane 1": [processor, memory]} of one moment."""
    active = []
    for j in jobs:
        if j["start"] <= minute < j["out"]:
            g = next((g for g in j["path"] if g["a"] <= minute < g["b"]), None)
            active.append((j["L"], g["k"] if g else "c"))
    cpu = sum(SHARE[k][0] for _, k in active) or 1
    memory = sum(SHARE[k][1] for _, k in active) or 1
    out = {f"Lane {lane + 1}": [round(q["cl"] * SHARE[k][0] / cpu, 1), round(q["ml"] * SHARE[k][1] / memory, 1)]
           for lane, k in sorted(active)}
    checking = [m for m, spans in enumerate(chk) if any(g["a"] <= minute < g["b"] for g in spans)]
    for m in checking:
        out[f"Check {m + 1}"] = [round(q["cc"] / len(checking), 1), round(q["mc"] / len(checking), 1)]
    return out


def fill_mac(history, jobs, chk):
    history.put("mac", *[(int(at(i * 5)), q["cl"], q["cc"], q["co"], q["ml"], q["mc"], q["mo"], heat_level(q["heat"]),
                          json.dumps(who_used(q, i * 5 + 2.5, jobs, chk))) for i, q in enumerate(slots())])


def fill_limits(history, reached):
    """How far the 5-hour limit had gone, and when it resets."""
    st = slots()

    def used(a, b):
        return sum(q["tw"] + q["tr"] + q["tc"] for q in st[a:b])

    def line(steps, percent):
        total, running, out = sum(steps), 0, [0]
        for step in steps:
            running += step
            out.append(percent * running / total)
        return out

    five = line([0 if reached and i > 27 else used(258 + i, 259 + i) for i in range(30)], 100 if reached else 43)
    resets = at(1290) + 5 * 3600
    rows = [(at(1290 + i * 5), "session", p, resets) for i, p in enumerate(five) if i and not (reached and i >= 28)]
    if reached:
        rows += [(at(1428), "session", 100, resets), (at(END), "session", 100, resets)]
    history.put("limits", *rows)


def note_of(job, i):
    """What the runner recorded about one step, in the made-up day's words."""
    g, later = job["path"][i], job["path"][i + 1:]
    if "with" in g:
        others = [f"#{n}" for n in g["with"]]
        return "In the merge line" + (f", with {and_list(others)}" if others else "")
    if g["k"] == "c":
        if later and later[0]["k"] == "f":
            return "Failed: 2 tests, both about saving"
        return "Failed again" if job["res"] == "s" and not later else "Passed"
    if g["k"] == "f":
        return "Cause: the save ran before the count was set"
    if g["k"] == "r":
        return "Nothing to fix"
    if g["k"] == "w":
        return "No pull request yet, the work is saved" if job["res"] == "l" else "By Sonnet"
    return ""


def span_rows(job, upto):
    """The finished and running steps of one ticket before the minute `upto`, as rows of the spans table."""
    return [(str(job["id"]), g["k"], g.get("check", job["L"] + 1), at(g["a"]), at(min(g["b"], upto)), note_of(job, i))
            for i, g in enumerate(job["path"]) if g["a"] < upto]
