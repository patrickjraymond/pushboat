#!/usr/bin/env python3
"""Runs one heavy command when there is room for it: the builds of every lane wait in one line, so they do not all slow each other.

Usage: turn.py <folder with the places> <number of places> <command ...>. It holds a place until the command ends, however it ends,
and passes on its exit code. What the command leaves running holds no place. The command runs at a lower priority than what the owner
does on this Mac."""
import fcntl
import os
import re
import signal
import subprocess
import sys
import time

HAS_TURN = "PUSHBOAT_HAS_TURN"  # a build that starts another one would wait for itself


def main(argv):
    folder, places, command, more = argv[1], int(argv[2]), argv[3:], {}
    while command and (given := re.fullmatch(r"(\w+)=(.*)", command[0], re.S)):  # CI=1 npm test
        more[given[1]], command = given[2], command[1:]
    if not command:
        print("turn: name the command to run", file=sys.stderr)
        return 2
    if len(command) == 1 and re.search(r"\s", command[0]):  # 'a && b'
        command = ["/bin/sh", "-c", command[0]]
    env = {**os.environ, **more, HAS_TURN: "1"}
    if os.environ.get(HAS_TURN):
        return run(command, env)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    said = False
    while True:
        for n in range(places):
            held = open(os.path.join(folder, f"place-{n}"), "a")
            try:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                held.close()
                continue
            try:
                os.nice(5)
            except OSError:  # not allowed in the sandbox
                pass
            return run(command, env)
        if not said:
            said = True
            print("turn: another build is under way, so this one waits for its turn", file=sys.stderr, flush=True)
        time.sleep(1)


def run(command, env):
    try:
        child = subprocess.Popen(command, env=env)
    except OSError as e:
        print(f"turn: {command[0]}: {e.strerror}", file=sys.stderr)
        return 127
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda number, _: child.send_signal(number))
    code = child.wait()
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
