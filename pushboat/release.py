"""The steps of a release the project builds itself, for the page: a GitHub Actions workflow the settings name, or a
JSON file the project's own script writes (docs/release-file.md)."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

SIZE, BUILDS, STEPS, WORDS = 1_000_000, 3, 30, 200
RESULTS = {"passed": "yes", "failed": "no", "running": "run", "waiting": "off"}


def builds(settings, host):
    """The latest builds, newest first, as the page draws them."""
    if settings.release_workflow:
        return host.builds()
    if not settings.release_file:
        return []
    path = Path(settings.release_file).expanduser()
    try:
        with open(path, "rb") as f:
            data = f.read(SIZE + 1)
    except FileNotFoundError:
        return []
    except OSError:
        return unread("it cannot be opened")
    try:
        if len(data) > SIZE:
            return unread("it is over 1 MB")
        return [build(b) for b in json.loads(data)["builds"][:BUILDS]]
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return unread("it is not in the shape docs/release-file.md shows")


def unread(why):
    return [{"id": "file", "name": "Release file", "when": "", "words": f"It could not be read: {why}.", "steps": []}]


def said(value):
    if not isinstance(value, str):
        raise TypeError("not words")
    return " ".join(value.split())[:WORDS]


def took(seconds):
    if type(seconds) not in (int, float) or not 0 <= seconds < 10**7:
        return ""
    return f"{seconds:.0f} s" if seconds < 60 else f"{seconds / 60:.0f} min"


def day(text):
    if not text:
        return ""
    when = datetime.fromisoformat(said(text))
    return f"{when:%b} {when.day}"


def build(found):
    steps = [{"t": said(s["name"]), "k": RESULTS[s["result"]], "took": took(s.get("took_seconds")),
              "note": said(s.get("note", "")), "do": None} for s in found["steps"][:STEPS]]
    name = said(found["name"])
    return {"id": name, "name": name, "when": day(found.get("when", "")), "words": said(found.get("words", "")), "steps": steps}


def rerun(shown, run_id, host):
    """Runs a failed step again, only one the page was just given a button for."""
    offered = {step["do"]["rerun"] for b in shown for step in b["steps"] if step["do"]}
    if run_id not in offered:
        raise ValueError("That step is not one that can run again.")
    host.rerun(run_id)
