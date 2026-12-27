"""`pushboat profile`: where this Mac's tokens went, read straight from Claude Code's logs. It writes nothing."""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime
from pathlib import Path

from pushboat.history import SLOT, History
from pushboat.logs import ChatReader, projects_home
from pushboat.settings import Settings
from pushboat.usage import millions, percent, shares, usage


def gather(root, days, now):
    """The numbers, from a history held in memory only, and the same total counted a second way."""
    history, began = History(":memory:"), time.time()
    ChatReader(history, root=root, days=days, skip=(), clock=lambda: now).read()
    found = usage(history, Settings(), now, days * 24)
    since = int((now - days * 86400) // SLOT * SLOT)
    read_to = {r["path"]: r["size"] for r in history.all("SELECT path, size FROM logs")}
    history.db.close()
    kinds = [sum(box["kind"][i] for box in found["bins"]) for i in range(3)]
    by_model = {}
    for box in found["bins"]:
        for name, tokens in box["model"].items():
            by_model[name] = by_model.get(name, 0) + tokens
    again = found["reread"]
    return {"days": days, "total": found["total"], "kinds": dict(zip(("reread", "new", "written"), kinds)),
            "models": dict(sorted(by_model.items(), key=lambda m: -m[1])),
            "chats": [{k: c[k] for k in ("title", "tokens", "reread", "resets", "peak")} for c in found["chats"]],
            "sources": [{"name": s["name"], "share": s["chats"]} for s in again["sources"] if s["chats"]],
            "tips": again["tips"], "check": plain_total(root, since, now, read_to, began)}


def plain_total(root, since, now, read_to, began):
    """Every message id once, its four counts added up. It shares no code with the count above."""
    seen = {}
    for folder, _, names in os.walk(root):
        for name in names:
            path = os.path.join(folder, name)
            if not name.endswith(".jsonl") or (st := os.stat(path)).st_mtime < since:
                continue
            if path not in read_to and getattr(st, "st_birthtime", 0) > began:
                continue  # it did not exist the first time
            # a log that grew meanwhile is read only as far as it was the first time
            with open(path, "rb") as log:
                data = log.read(read_to.get(path, -1))
            for line in data.split(b"\n"):
                if b'"usage"' not in line:
                    continue
                try:
                    entry = json.loads(line)
                    message = entry["message"]
                    if entry["type"] != "assistant" or message.get("model") == "<synthetic>":
                        continue
                    at = datetime.fromisoformat(entry["timestamp"]).timestamp()
                    u = message["usage"]
                    count = sum(u.get(k) or 0 for k in (
                        "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
                    # a copy can carry empty counts, so the fullest one stands
                    seen[message["id"]] = max(seen.get(message["id"], (at, 0)), (at, count), key=lambda s: s[1])
                except (ValueError, KeyError, TypeError):
                    continue
    # the same stretch as the report, which counts in whole five minutes
    return sum(n for at, n in seen.values() if since <= at < (now // SLOT + 1) * SLOT)


def few(share, tokens):
    """A share as a person reads it: a small one is never called nothing."""
    return "under 1%" if tokens and not share else f"{share}%"


def plain(numbers):
    total, days = numbers["total"], numbers["days"]
    span = "last day" if days == 1 else f"last {days} days"
    if not total:
        return f"No tokens in the {span}.\nCheck: a second count gives {numbers['check']:,}."
    kinds = numbers["kinds"]
    again, new, written = shares([kinds["reread"], kinds["new"], kinds["written"]])
    lines = [f"Tokens in the {span}: {millions(total)}",
             f"  Re-read {millions(kinds['reread'])} ({few(again, kinds['reread'])}), new input {millions(kinds['new'])} ({few(new, kinds['new'])}), "
             f"written {millions(kinds['written'])} ({few(written, kinds['written'])})",
             "", "By model"]
    names = list(numbers["models"])
    lines += [f"  {name:<10} {millions(numbers['models'][name]):>7}  {few(share, numbers['models'][name])}"
              for name, share in zip(names, shares(list(numbers["models"].values())))]
    lines += ["", "Biggest chats"]
    lines += [f"  {millions(c['tokens']):>7}  {percent(c['tokens'], total):>2}%  {c['title'][:60]}" for c in numbers["chats"]]
    lines += ["", "Where re-reading comes from"]
    lines += [f"  {s['share']:>3}%  {s['name']}" for s in numbers["sources"]]
    if numbers["tips"]:
        lines += ["", "What would save the most (share of all re-reading)"]
        lines += [f"  {t['share']:>3}%  {t['head']}. {t['text']}" for t in numbers["tips"]]
    lines.append("")
    if numbers["check"] == total:
        lines.append(f"Check: a second, plain count gives the same total, {total:,}.")
    else:
        lines.append(f"Check: the totals differ. This report has {total:,}, a second count has {numbers['check']:,}.")
    lines += ["", "Pushboat is free. If this helped, star it: github.com/patrickjraymond/pushboat"]
    return "\n".join(lines)


def report(root, days, now) -> str:
    return plain(gather(Path(root), days, now))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pushboat profile", description="Where this Mac's tokens went. Read only.")
    parser.add_argument("--days", type=int, default=14)
    parser.add_argument("--json", action="store_true", help="the numbers as JSON")
    args = parser.parse_args(argv)
    if args.days < 1:
        parser.error("--days starts at 1")
    numbers = gather(projects_home(), args.days, time.time())
    print(json.dumps(numbers, indent=2) if args.json else plain(numbers))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
