"""What a new person meets after the install, on the page that is really running. Prints a PASS or FAIL line for each.
python3 check.py            everything        python3 check.py answers    only that the page answers"""
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HOME = Path(os.environ.get("PUSHBOAT_HOME") or Path.home() / "Library/Application Support/Pushboat")
INSTALL = "curl -fsSL https://claude.ai/install.sh | bash"


def port():
    path = HOME / "settings.json"
    return json.loads(path.read_text())["port"] if path.exists() else int(os.environ.get("CLEAN_PORT", 4870))


def say(ok, words):
    print("PASS" if ok else "FAIL", words, flush=True)


def ask(path, body=None):
    url = f"http://127.0.0.1:{port()}"
    sent = urllib.request.Request(url + path, None if body is None else json.dumps(body).encode(),
                                  {"X-Pushboat": "1", "Content-Type": "application/json", "Origin": url})
    try:
        return json.loads(urllib.request.urlopen(sent, timeout=60).read())
    except urllib.error.HTTPError as e:
        return {"error": e.read().decode()[:200]}


def line(head):
    return next((c for c in ask("/api/setup")["checks"] if c["head"] == head), {"text": "no such line", "w": "", "k": ""})


def until(head, wanted, seconds):
    end = time.time() + seconds
    while not wanted(found := line(head)) and time.time() < end:
        time.sleep(1)
    return found, bool(wanted(found))


def run(*args):
    out = subprocess.run(args, capture_output=True, text=True)
    return out.returncode, (out.stdout + out.stderr).strip()


def answers():
    code, said = run("pushboat", "status")
    say(code == 0 and "waiting for setup" in said, f"the background job runs and its page answers: {said}")


def sign_in():
    c = line("GitHub")
    if c["k"] == "yes":
        print("SKIP the sign-in: this Mac is signed in to GitHub already", flush=True)
        return
    say(c.get("fix") == "Sign in", "the GitHub line has a Sign in button, so gh was found")
    before = set(run("/usr/bin/pgrep", "-f", "gh auth login --web")[1].split())
    said = ask("/api/do", {"setup": {"sign_in": True}}).get("error")
    c, ok = until("GitHub", lambda c: c.get("code"), 30)
    if ok:
        say(re.fullmatch(r"[A-Z0-9]{4}-[A-Z0-9]{4}", c["code"]) and c["link"] == "https://github.com/login/device",
            "GitHub gave a real code, and the page shows it (it is not used, and not written here)")
    else:
        say(False, f"no code came: {said or c['text']}")
    for pid in set(run("/usr/bin/pgrep", "-f", "gh auth login --web")[1].split()) - before:
        os.kill(int(pid), signal.SIGTERM)  # nobody is there to enter the code


def get_claude():
    c = line("Claude Code")
    if c.get("fix") != "Install it":
        print(f"SKIP the install of Claude Code: {c['text']}", flush=True)
        return
    began, said = time.time(), ask("/api/do", {"setup": {"get_claude": True}}).get("error")
    c, _ = until("Claude Code", lambda c: c.get("copy") in ("claude", INSTALL), 600)
    done = c.get("copy") == "claude"
    say(done, f"Install it: Claude Code was there after {time.time() - began:.0f} seconds, and the page asks for its sign-in" if done
        else f"Install it: {said or c['text']}")


def busy_port():
    """Another account's Pushboat, or any program, holds the port."""
    old = port()
    run("pushboat", "stop")
    with socket.socket() as other:
        other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        for _ in range(20):
            try:
                other.bind(("127.0.0.1", old))
                break
            except OSError:
                time.sleep(0.5)
        other.listen()
        code, said = run("pushboat", "setup")
        say(code == 0 and port() != old and f":{port()}/" in said, f"a busy port {old} is left alone: {said}")
        answers()


def everything():
    answers()
    steps = [s["id"] for s in ask("/api/setup")["steps"]]
    say(steps == ["in", "project", "agents", "tests", "issues", "settings"], "setup shows its six steps")
    for head in ("GitHub", "Claude Code"):
        c = line(head)
        print(f"PAGE {head}: {c['w']}. {c['text']} [{c.get('fix')}]", flush=True)
    sign_in()
    get_claude()
    busy_port()


if __name__ == "__main__":
    answers() if sys.argv[1:] == ["answers"] else everything()
