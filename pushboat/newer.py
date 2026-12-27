"""The newest Pushboat that can be installed. Its number is read from the recipe that Homebrew installs from, so the page
never names a version that `brew upgrade` cannot give yet. Nothing here installs anything."""
from __future__ import annotations

import json
import re
import threading
import urllib.request
from contextlib import suppress

from pushboat import ACCOUNT, COMMAND, VERSION
from pushboat import settings as places

BASE, RECIPE = "https://raw.githubusercontent.com", f"/{ACCOUNT}/homebrew-tap/HEAD/Formula/{COMMAND}.rb"
UPDATE = f"brew upgrade {ACCOUNT}/tap/{COMMAND}"
EVERY, AFTER_A_FAILURE = 86400, 3600  # seconds from one look to the next
LONGEST, SIZE = 15, 100_000  # seconds and bytes that one look takes at most
LINE = re.compile(r'^\s*version "([0-9]{1,5}(?:\.[0-9]{1,5}){2})"\s*$', re.M)
NONE = {"version": "", "at": 0, "told": "", "hidden": ""}
NOT_READ = "GitHub did not give the number of the newest version. Try again later."


def recipe():
    """What Homebrew would install from now, or "" when no answer came in time. The request has no sign-in, and says only
    that a Pushboat asks. In a thread, because the timeout of a connection starts again with each address and each piece."""
    got = []

    def ask():
        with suppress(Exception):  # whatever a bad connection does, it is no answer
            request = urllib.request.Request(BASE + RECIPE, headers={"User-Agent": COMMAND})
            with urllib.request.urlopen(request, timeout=LONGEST) as reply:
                got.append(reply.read(SIZE).decode(errors="replace"))
    asking = threading.Thread(target=ask, daemon=True)
    asking.start()
    asking.join(LONGEST)
    return got[0] if got else ""


def numbers(version):
    return tuple(map(int, re.findall(r"\d+", version)[:3]))


class Newest:
    """What the last look found, in newest.json: the version, when it was read, and which one the owner was told of or put off."""

    def __init__(self, home, read=recipe):
        self.path, self.read, self.lock, self.tried_at = home / "newest.json", read, threading.Lock(), 0.0
        try:
            kept = {**NONE, **json.loads(self.path.read_text())}
            whole = all(type(kept[name]) is str for name in ("version", "told", "hidden")) and type(kept["at"]) in (int, float)
            self.kept = {name: kept[name] for name in NONE} if whole and LINE.match(f'version "{kept["version"]}"') else NONE
        except (OSError, ValueError, TypeError):
            self.kept = NONE

    def keep(self, **new):
        with self.lock:
            self.kept = {**self.kept, **new}
            places.write_private(self.path, json.dumps(self.kept))

    def due(self, now):
        """Also when the last look lies in the future, because the clock was wrong then."""
        return not 0 <= now - self.kept["at"] < EVERY and not 0 <= now - self.tried_at < AFTER_A_FAILURE

    def look(self, now):
        """Raises ValueError, in words for the page. What the last look found stays then."""
        self.tried_at = now
        found = LINE.search(self.read())
        if not found:
            raise ValueError(NOT_READ)
        self.keep(version=found[1], at=now)

    def known(self):
        """What the page is given."""
        version = self.kept["version"]
        newer = bool(version) and numbers(version) > numbers(VERSION)
        return {"version": version, "at": self.kept["at"], "newer": newer, "hidden": newer and self.kept["hidden"] == version, "command": UPDATE}

    def news(self):
        """The newer version that the owner was not told of yet, one time, or ""."""
        version = self.kept["version"] if self.known()["newer"] else ""
        if version == self.kept["told"]:
            return ""
        if version:
            self.keep(told=version)
        return version
