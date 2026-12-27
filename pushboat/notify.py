"""Mac notifications, and the one that says Pushboat was down."""
from __future__ import annotations

import os
import re
import subprocess
import time
from datetime import datetime

from pushboat import NAME

DOWN_AFTER = 15 * 60  # seconds without a sweep
# The words arrive as arguments, so no title can become code.
SCRIPT = ("on run argv", "display notification (item 2 of argv) with title (item 1 of argv)", "end run")


def send(title, text):
    """Shows one notification. Returns False when macOS would not, which never stops the program."""
    tool = os.environ.get("PUSHBOAT_OSASCRIPT") or "/usr/bin/osascript"
    command = [tool]
    for line in SCRIPT:
        command += ["-e", line]
    words = [str(x).replace("\0", "")[:500] for x in (title, text)]
    try:
        return subprocess.run([*command, "--", *words], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def awake_since():
    """When this Mac last woke or started, in seconds, or None when it cannot be read."""
    try:
        out = subprocess.run(["/usr/sbin/sysctl", "-n", "kern.boottime", "kern.waketime"],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return max(map(int, re.findall(r"\bsec = (\d+)", out)), default=None)


def tell_if_it_was_down(home, now, woke=awake_since, tell=send):
    """Called once as the program starts, before its first sweep. Says it was down when the last sweep is over 15
    minutes old, this Mac was awake all of those 15 minutes and the owner did not stop it. Returns whether it said so."""
    stopped, told, beat = home / "stopped", home / "told", home / "beat"
    if stopped.exists():
        stopped.unlink()
        return False
    try:
        last = beat.read_text().strip()
        swept = datetime.fromisoformat(last).timestamp()
    except (OSError, ValueError):
        return False
    since = woke()
    if now.timestamp() - swept <= DOWN_AFTER or since is None or now.timestamp() - since < DOWN_AFTER:
        return False
    if told.exists() and told.read_text() == last:  # a program that dies before its first sweep says it once
        return False
    told.write_text(last)
    at = time.strftime("%H:%M", time.localtime(swept))
    tell(f"{NAME} was not running", f"Its last sweep was at {at}. It is running again now.")
    return True
