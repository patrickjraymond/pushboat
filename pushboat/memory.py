"""What Pushboat remembers of each issue: the files that say where it stands, their copies, and what was lost from them.

A wrong list is believed at the next start, and then each issue begins again and the owner's yes is forgotten. So only the
program that runs may write these files (settings.write_kept), it keeps copies, and a start compares before it moves anything."""
from __future__ import annotations

import json
import os
import shutil

FILES = ("lanes.json", "held.json", "belt.json", "filed.json", "main.json")
EVERY = 10 * 60  # seconds between two copies when nothing changed
NEWEST = 10  # that many of the last ones stay, and before them as many again, one for each ten minutes


def copies(project):
    """The folders with a copy, the newest first. Each is named for its time in seconds."""
    folder = project / "copies"
    return sorted((one for one in folder.glob("*") if one.name.isdecimal()), reverse=True) if folder.is_dir() else []


def read(path):
    """(what this file holds, the copy it came from or None). A file that is gone or cut off is read from the newest copy
    that has a whole one."""
    for copy in (None, *copies(path.parent)):
        try:
            found = json.loads(((copy or path.parent) / path.name).read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            continue
        if isinstance(found, dict):
            return found, copy
    return {}, None


def copy(project, now):
    """Keeps the files as they are now, all of them together."""
    fresh, name = project / "copies/new", f"{now.timestamp():.0f}"
    shutil.rmtree(fresh, ignore_errors=True)
    fresh.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fresh.mkdir(mode=0o700)
    for file in FILES:
        if (project / file).exists():
            shutil.copy2(project / file, fresh / file)
    shutil.rmtree(project / "copies" / name, ignore_errors=True)
    os.rename(fresh, project / "copies" / name)
    kept, by_time = copies(project), {}
    for one in kept[NEWEST:]:
        by_time.setdefault(int(one.name) // EVERY, one)
    for one in set(kept[NEWEST:]) - set(list(by_time.values())[:NEWEST]):
        shutil.rmtree(one, ignore_errors=True)
