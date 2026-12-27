"""Who is at the other end of a change sent to the page. This stops an agent that wanders onto the page and presses
the owner's buttons. It is not a wall: a program that means to can get round it."""
from __future__ import annotations

import logging
import os
import subprocess

from pushboat import NAME

MARKER = f"{NAME.upper()}_LANE="  # agent.clean_env puts it in every agent's and check's environment
AGENT = "An agent may not press the owner’s buttons, so nothing was changed."
UNKNOWN = "The page could not tell who sent that, so nothing was changed."


def output(*command):
    """What a command printed. lsof exits 1 when it finds nothing, so the code says little."""
    return subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=10).stdout


def ends(client_port, server_port):
    """(the processes of this account that hold the sender's end, whether our own end was seen)."""
    found = output("/usr/sbin/lsof", "-nP", f"-iTCP@127.0.0.1:{client_port}", "-Fpn")
    senders, ours, pid = [], False, 0
    for line in found.splitlines():
        if line.startswith("p"):
            pid = int(line[1:])
        elif line == f"n127.0.0.1:{client_port}->127.0.0.1:{server_port}":
            senders.append(pid)
        elif line == f"n127.0.0.1:{server_port}->127.0.0.1:{client_port}":
            ours = ours or pid == os.getpid()
    return senders, ours


def line_up(pid):
    """The process and everything that started it, up to the first."""
    parents = dict(map(int, line.split()) for line in output("/bin/ps", "-axo", "pid=,ppid=").splitlines())
    found = []
    while pid in parents and pid > 1 and pid not in found:
        found.append(pid)
        pid = parents[pid]
    return found


def marked(pids):
    """macOS shows no environment for its own programs, such as curl, so the ones that started them are read too."""
    said = output("/bin/ps", "-E", "-ww", "-o", "command=", "-p", ",".join(map(str, pids)))
    return f" {MARKER}" in said


def refusal(client_port, server_port, remote, is_ours=lambda pid: False):
    """Why this change may not be made, or "". remote: it carries Tailscale's headers, so it must come from
    Tailscale's daemon, which runs as root and which lsof therefore does not show to this account."""
    try:
        senders, seen = ends(client_port, server_port)
        if remote:
            return AGENT if senders else "" if seen else UNKNOWN
        if not senders:
            return UNKNOWN
        for sender in senders:
            chain = line_up(sender)
            if not chain:
                return UNKNOWN
            if is_ours(sender) or marked(chain):  # is_ours looks at its parents and its group itself
                return AGENT
        return ""
    except Exception:  # whatever went wrong, nothing is changed
        logging.exception("could not tell who sent a change")
        return UNKNOWN
