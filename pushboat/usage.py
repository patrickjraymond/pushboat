"""What the Usage view shows, counted from the history file's rows. Shares are whole percent. No model runs here:
the tips are rules."""
from __future__ import annotations

import functools
import json
from statistics import median

from pushboat.history import SLOT
from pushboat.logs import split
from pushboat.shapes import SOURCES

LONG = (50_000, 100_000)  # where a run's conversation counts as longer
FRESH_AT, KEPT = 200, 10  # thousands: a fresh start at this size carries a note this much over the starting size
SHOWN = 3  # a tip must be worth this share of all re-reading
SIZES = (("20 or fewer", 20), ("21 to 100", 100), ("101 to 400", 400), ("Over 400", float("inf")))
JOBS = {"writer": "writes", "reviewer": "reviews", "investigation": "investigates", "plan": "lines up work", "ask": "answers you"}
HELPERS = {"w": "searches for writers", "r": "helps reviews", "o": "other calls"}
NO_TITLE = "A chat with no title"
MODELS = ("Fable", "Opus", "Sonnet", "Haiku")


@functools.cache  # a few names, asked for once a row
def model_name(model):
    low = str(model or "").lower()
    return next((n for n in ("Opus", "Sonnet", "Haiku", "Fable") if n.lower() in low), model or "Other")


def percent(part, whole):
    return round(100 * part / whole) if whole else 0


def shares(values):
    """Whole percents that add up to 100 (largest remainder)."""
    out = split(100, dict(enumerate(values)))
    return [out.get(i, 0) for i in range(len(values))]


def millions(tokens):
    x = tokens / 1e6
    return f"{x / 1000:.1f}B" if x >= 1000 else f"{round(x)}M" if x >= 10 else f"{x:.1f}M"


def middle(values):
    return round(median(values)) if values else 0


def total_of(row):
    return row["fresh"] + row["reread"] + row["written"]


def fresh_starts(sizes):
    """What starting over at 200K would have saved. Returns (thousands not read again, fresh starts)."""
    if not sizes:
        return 0, 0
    floor, off, saved, starts = sizes[0] + KEPT, 0, 0, 0
    for size in sizes:
        if size - off < floor:  # a summary already brought it down
            off = max(0, size - floor)
        if size - off > FRESH_AT:
            off = size - floor
            starts += 1
        saved += off
    return saved, starts


def usage(history, settings, now, hours) -> dict:
    """The answer to GET /api/usage?hours=."""
    start = now - hours * 3600
    since = int(start // SLOT * SLOT)
    rows = history.all("SELECT * FROM tokens WHERE at >= ? AND at <= ? AND who != 'x'", since, now)
    others = history.one("SELECT sum(fresh + reread + written) AS n FROM tokens WHERE at >= ? AND at <= ? AND who = 'x'", since, now)["n"] or 0
    runs = history.all("SELECT * FROM runs WHERE end >= ?", since)
    tickets = history.since("tickets", since)
    used = spent(history, tickets)
    chats, grow, biggest = top_chats(history, since, now)
    total = sum(map(total_of, rows))
    chat_tokens = sum(total_of(r) for r in rows if r["who"] == "c")
    reread = reread_view(history, rows, runs, biggest, total, hours)
    return {"hours": hours, "total": total, "others": others, "limits": limits(history, now), "bins": bins(rows, start, now, hours),
            "models": models(history, rows, runs, since), "tries": tries(history, runs), "long": long_runs(runs),
            "chats": chats, "chatTokens": chat_tokens,
            "chatNote": "Pushboat runs in its own Mac account, so your chats are not counted here."
            if settings.account == "separate" else "",
            "big": big_tickets(tickets, used), "sizes": ticket_sizes(tickets, used), "reread": reread, "grow": grow}


def limits(history, now):
    """The 5-hour limit, when a run has named it since it last reset. Nobody says how far the week has gone in time."""
    last = history.one("SELECT * FROM limits WHERE kind = 'session' AND at <= ? ORDER BY at DESC LIMIT 1", now)
    if not last or not last["resets"] or last["resets"] <= now:
        return []
    opened = last["resets"] - 5 * 3600
    seen = history.all("SELECT at, used FROM limits WHERE kind = 'session' AND at >= ? AND at <= ? ORDER BY at", opened, now)
    return [{"name": "5-hour limit", "from": opened, "resets": last["resets"], "used": round(last["used"]),
             "points": [[opened, 0]] + [[r["at"], r["used"]] for r in seen],
             "reached": next((r["at"] for r in seen if r["used"] >= 100), None)}]


def bins(rows, start, now, hours):
    count = 12 if hours <= 24 else hours // 24
    width = (now - start) / count
    out = [{"a": start + i * width, "b": start + (i + 1) * width, "job": [0, 0, 0], "model": {}, "kind": [0, 0, 0]}
           for i in range(count)]
    for row in rows:
        box = out[min(count - 1, max(0, int((row["at"] - start) // width)))]
        n = total_of(row)
        box["job"][{"c": 0, "r": 1}.get(row["who"], 2)] += n  # other calls are lane work, beside the writers
        name = model_name(row["model"])
        box["model"][name] = box["model"].get(name, 0) + n
        box["kind"] = [a + b for a, b in zip(box["kind"], (row["reread"], row["fresh"], row["written"]))]
    return out


def models(history, rows, runs, since):
    """What each model was used for. A run's own helpers have no run of their own, so they are named for its job."""
    used = {}
    for row in rows:
        key = (row["who"], model_name(row["model"]))
        used[key] = used.get(key, 0) + total_of(row)
    chat_models = [{model_name(m) for m in json.loads(r["models"] or "{}")} for r in history.all(
        "SELECT models FROM chats WHERE id IN (SELECT chat FROM slots WHERE at >= ?)", since)]
    out = []
    for (who, name), tokens in used.items():
        if not tokens:
            continue
        if who == "c":
            out.append((name, "chats of this project", "c", sum(name in m for m in chat_models), tokens))
            continue
        same = [r for r in runs if who_of(r["role"]) == who]
        jobs = {}
        for run in same:
            if model_name(run["model"]) == name:
                job = "fixes" if run["role"] == "writer" and run["attempt"] == "again" else JOBS.get(run["role"], "other calls")
                jobs.setdefault(job, []).append(total_of(run))
        if not jobs:
            out.append((name, HELPERS[who], "r" if who == "r" else "w", len(same), tokens))
            continue
        # the rows say when and by which model, the runs say for what: share the first out by the second
        parts = split(tokens, {job: sum(n) or 1 for job, n in jobs.items()})
        out += [(name, job, "r" if who == "r" else "w", len(jobs[job]), parts.get(job, 0)) for job in jobs]
    keys = ("model", "job", "who", "runs", "tokens")
    return [dict(zip(keys, row)) for row in sorted(out, key=lambda r: (rank(r[0]), -r[4]))]


def rank(model):
    """The strongest model first, then any this list does not know."""
    return MODELS.index(model) if model in MODELS else len(MODELS)


def who_of(role):
    return {"writer": "w", "reviewer": "r"}.get(role, "o")


def tries(history, runs):
    """First try, later tries, and every run on a ticket that never merged."""
    ended = {}
    for row in history.all("SELECT ticket, result FROM tickets"):
        ended.setdefault(row["ticket"], set()).add(row["result"])
    out = [{"tokens": 0, "runs": 0} for _ in range(3)]
    for run in runs:
        if run["role"] != "writer":
            continue
        results = ended.get(run["ticket"], set())
        group = 2 if "stopped" in results and "merged" not in results else 1 if run["attempt"] == "again" else 0
        out[group]["tokens"] += total_of(run)
        out[group]["runs"] += 1
    return out


def long_runs(runs):
    groups = [[], [], []]
    for run in runs:
        if run["role"] in ("writer", "reviewer"):
            groups[sum(run["peak"] >= edge for edge in LONG)].append(run)
    return [{"runs": len(g), "tokens": sum(map(total_of, g)), "typical": middle([(r["end"] - r["start"]) / 60 for r in g])}
            for g in groups]


def top_chats(history, since, now):
    """The five biggest chats of this stretch, how each grew, and what the tips need to know about them."""
    used = history.all("SELECT chat, sum(fresh + reread + written) AS tokens, sum(reread) AS reread FROM slots "
                       "WHERE at >= ? AND at <= ? GROUP BY chat ORDER BY tokens DESC, chat LIMIT 5", since, now)
    chats, grow, biggest = [], {}, []
    for row in used:
        chat = history.one("SELECT * FROM chats WHERE id = ?", row["chat"])
        if not chat or not row["tokens"]:
            continue
        sizes, cuts = json.loads(chat["sizes"] or "[]"), json.loads(chat["cuts"] or "[]")
        saved, starts = fresh_starts(sizes)
        cut = saved / sum(sizes) if sum(sizes) else 0
        title = chat["title"] or NO_TITLE
        whole = chat["fresh"] + chat["reread"] + chat["written"]
        saved = round(min(saved * 1000, cut * whole))  # the sizes are of the whole chat, the tokens of what the project used
        chats.append({"id": chat["id"], "title": title, "tokens": row["tokens"], "peak": chat["peak"], "resets": len(cuts),
                      "reread": percent(row["reread"], row["tokens"]), "all": whole})
        grow[chat["id"]] = {"sizes": sizes, "cuts": cuts, "saved": saved, "cut": round(100 * cut), "starts": starts}
        biggest.append({"tokens": row["tokens"], "cut": cut, "sizes": sizes, "saved": saved, "starts": starts,
                        "peak": chat["peak"]})
    return chats, grow, biggest


def spent(history, tickets):
    """{ticket row's id: the tokens of every run of the time it was worked on}. One question for all of them."""
    since = min((t["start"] for t in tickets), default=0) - 1
    rows = history.all("SELECT t.id, sum(r.fresh + r.reread + r.written) AS n FROM tickets t JOIN runs r ON r.ticket = t.ticket "
                       "AND r.start >= t.start - 1 AND r.start <= t.end WHERE t.start >= ? GROUP BY t.id", since)
    return {row["id"]: row["n"] or 0 for row in rows}


def big_tickets(tickets, used):
    ranked = sorted((t for t in tickets if used.get(t["id"])), key=lambda t: -used[t["id"]])
    typical = median(used[t["id"]] for t in ranked) if ranked else 1
    return [{"key": t["ticket"], "title": t["title"], "times": round(used[t["id"]] / typical, 1), "tokens": used[t["id"]]}
            for t in ranked[:5]]


def ticket_sizes(tickets, used):
    merged = [t for t in tickets if t["result"] == "merged"]
    out, low = [], -1
    for label, high in SIZES:
        group = [t for t in merged if low < (t["lines"] or 0) <= high]
        out.append({"label": label, "merged": len(group), "tokens": middle([n for t in group if (n := used.get(t["id"]))]),
                    "minutes": middle([(t["end"] - t["start"]) / 60 for t in group])})
        low = high
    return out


def lane_start(runs):
    """What a lane holds before any work, as each run's own re-reading of it says."""
    sizes = []
    for run in runs:
        start = json.loads(run["sources"] or "{}").get("start", 0)
        if start and run["steps"] > 1:
            sizes.append(start / (run["steps"] - 1))
    return middle(sizes)


def reread_view(history, rows, runs, biggest, total, hours):
    kinds = {k: sum(r[k] for r in rows) for k in ("fresh", "reread", "written")}
    again = kinds["reread"]
    chats = sum(r["reread"] for r in rows if r["who"] == "c")
    by_source = {who: dict.fromkeys(SOURCES, 0) for who in ("c", "lanes")}
    for row in rows:
        if row["source"] in SOURCES:
            by_source["c" if row["who"] == "c" else "lanes"][row["source"]] += row["reread"]
    chat_share, lane_share = (dict(zip(SOURCES, shares(list(by_source[w].values())))) for w in ("c", "lanes"))
    order = sorted(SOURCES, key=lambda s: -(by_source["c"][s] + by_source["lanes"][s]))
    # what a token costs next to each other: read again, new, written
    weighed = again * 0.05 + kinds["fresh"] * 1.75 + kinds["written"] * 5

    steps = [size for c in biggest for size in c["sizes"]]
    past = percent(sum(size > FRESH_AT for size in steps), len(steps))
    chat_begins = middle([c["sizes"][0] for c in biggest if c["sizes"]])
    lane_begins = round(lane_start(runs) / 1000)
    long_share = shares([g["runs"] for g in long_runs(runs)])[2]
    facts = {"again": again, "chats": chats, "lanes": again - chats, "chat": chat_share, "lane": lane_share, "biggest": biggest,
             "past": past, "chat_begins": chat_begins, "lane_begins": lane_begins,
             "chat_total": sum(total_of(r) for r in rows if r["who"] == "c")}
    return {"tokens": again, "share": percent(again, total), "weight": percent(again * 0.05, weighed), "chats": chats,
            "lanes": again - chats,
            "sources": [{"name": SOURCES[s][0], "note": SOURCES[s][1], "chats": chat_share[s], "lanes": lane_share[s]}
                        for s in order],
            "tips": tips(facts), "question": question(facts, total, hours, order, long_share)}


def tips(f):
    """Rules, shown from 3% of all re-reading, three at most, biggest first."""
    if not f["again"]:
        return []
    held = max(sum(c["tokens"] for c in f["biggest"]), f["chat_total"], 1)
    cut = sum(c["tokens"] * c["cut"] for c in f["biggest"]) / held

    def half(share, part):
        return round(50 * share / 100 * part / f["again"])

    begins = [f"A chat holds {f['chat_begins']}K before any work begins"] if f["chat_begins"] else []
    if f["lane_begins"]:
        begins.append(f"a lane {f['lane_begins']}K")
    found = [
        (round(100 * cut * f["chats"] / f["again"]), "Start a fresh chat at 200K",
         f"{f['past']}% of the steps in your biggest chats came after that point. This assumes a short handoff note is enough.", ""),
        (half(f["lane"]["files"], f["lanes"]), "Say in each issue where to look",
         f"Files and searches are {f['lane']['files']}% of what lanes re-read. This assumes half as much.", ""),
        (half(f["lane"]["commands"], f["lanes"]), "Have the check print only what failed",
         f"Checks and commands are {f['lane']['commands']}% of what lanes re-read. This assumes half as much.", "rules"),
        (half(f["chat"]["start"], f["chats"]), "Trim what every chat starts with",
         (", ".join(begins) + ". " if begins else "") +
         "This assumes half. Type /context in Claude Code to see what fills it.", ""),
    ]
    best = sorted((t for t in found if t[0] >= SHOWN), key=lambda t: -t[0])[:3]
    return [{"share": share, "head": head, "text": text, "link": link} for share, head, text, link in best]


def question(f, total, hours, order, long_share):
    """What is sent when the owner asks a model about it: counts and nothing else."""
    if not total:
        return []
    stretch = f"{hours} hours" if hours <= 24 else f"{hours // 24} days"

    def say(share):
        return ", ".join(f"{SOURCES[s][0][0].lower()}{SOURCES[s][0][1:]} {share[s]}%" for s in order if share[s])

    lines = [f"Here is where the tokens of one project went in the last {stretch}, as counts.",
             f"Re-read: {millions(f['again'])} of {millions(total)}. Chats {millions(f['chats'])}, lanes {millions(f['lanes'])}."]
    lines += [f"What {who} re-read: {say(f[key])}." for who, key in (("chats", "chat"), ("lanes", "lane")) if say(f[key])]
    if f["biggest"]:
        first = f["biggest"][0]
        starts = f"A chat starts at {f['chat_begins']}K" + (f", a lane at {f['lane_begins']}K." if f["lane_begins"] else ".")
        lines.append(f"{f['past']}% of the steps in my biggest chats came after the chat passed 200K. {starts}")
        saved = f" Fresh starts at 200K would have avoided {millions(first['saved'])}." if first["starts"] else ""
        lines.append(f"My biggest chat used {percent(first['tokens'], f['chat_total'])}% of my chat tokens and grew to "
                     f"{round(first['peak'] / 1000)}K.{saved}")
    if f["lanes"]:
        lines.append(f"{long_share}% of lane runs passed 100K.")
    lines.append("Name up to three changes that would cut the most re-reading. For each, give the number behind it, what to "
                 "do, the likely saving and what I might lose. If something is already fine, say so.")
    return lines
