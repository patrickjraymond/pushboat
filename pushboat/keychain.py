"""One named secret in this Mac account's Keychain. A secret is never an argument, printed or logged."""
from __future__ import annotations

import re
import subprocess

from pushboat import COMMAND

TOOL = "/usr/bin/security"
NOT_FOUND = 44


def put(name, secret):
    """`security -i` takes the whole command on standard input, so the secret is in no process list."""
    checked(name)
    if not re.fullmatch(r"[!-~]{1,1500}", secret):
        raise ValueError("A key is one line of letters, numbers and signs, without spaces.")
    run(["-i"], f"add-generic-password -U -s {COMMAND} -a {name} -X {secret.encode().hex()}\n")
    if get(name) != secret:  # `-i` reports success even when its command failed
        raise OSError("The Keychain did not keep the key.")


def get(name):
    """The secret, or "" when there is none."""
    out = run(["find-generic-password", "-s", COMMAND, "-a", checked(name), "-w"])
    if out.returncode not in (0, NOT_FOUND):
        raise OSError("The Keychain would not open.")
    return out.stdout.rstrip("\n") if out.returncode == 0 else ""


def drop(name):
    if run(["delete-generic-password", "-s", COMMAND, "-a", checked(name)]).returncode not in (0, NOT_FOUND):
        raise OSError("The Keychain would not drop the key.")


def checked(name):
    if not re.fullmatch(r"[\w.-]+", name):
        raise ValueError("A key's name is one word.")
    return name


def run(args, text=""):
    try:
        return subprocess.run([TOOL, *args], input=text, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:  # its message would carry the input
        raise OSError("The Keychain did not answer.") from None
