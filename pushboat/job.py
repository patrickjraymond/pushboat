"""The background job: a launchd agent that keeps Pushboat running, and the hold that keeps this Mac awake."""
from __future__ import annotations

import os
import plistlib
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from pushboat import COMMAND, JOB, settings

LOG_LIMIT = 5_000_000  # bytes


def plist_path():
    folder = os.environ.get("PUSHBOAT_LAUNCH_AGENTS") or Path.home() / "Library/LaunchAgents"
    return Path(folder) / f"{JOB}.plist"


def log_path():
    return settings.home() / "job.log"


def stopped_mark():
    """Left by `stop`, so the next start does not report a stop the owner asked for."""
    return settings.home() / "stopped"


def launchctl(*args):
    tool = os.environ.get("PUSHBOAT_LAUNCHCTL") or "/bin/launchctl"
    return subprocess.run([tool, *args], capture_output=True, text=True, timeout=60)


def domains():
    return (f"gui/{os.getuid()}", f"user/{os.getuid()}")


def domain():
    """The screen's domain, or the account's own when it is not on screen."""
    on_screen, off_screen = domains()
    return on_screen if launchctl("print", on_screen).returncode == 0 else off_screen


def stable(path):
    """A Homebrew upgrade removes the versioned folder, so name the link that stays."""
    found = re.match(r"(.*)/Cellar/([^/]+)/[^/]+/(.*)$", str(path))
    if not found:
        return str(path)
    prefix, formula, rest = found.groups()
    short = Path(prefix, "bin", Path(rest).name)
    return str(short) if short.exists() else str(Path(prefix, "opt", formula, rest))


def this_program():
    """The words that run this very program from where it is installed."""
    ran = Path(sys.argv[0])
    if ran.name == COMMAND and (found := shutil.which(str(ran))):
        return [stable(os.path.abspath(found))]
    return [stable(sys.executable), "-m", COMMAND]


def environment(command):
    """launchd gives a job almost no PATH, and the program needs git, gh and the agents."""
    kept = {k: os.environ[k] for k in ("PUSHBOAT_HOME", "PUSHBOAT_LANES") if os.environ.get(k)} | {"PATH": settings.tool_path()}
    if command[1:3] == ["-m", COMMAND]:
        kept["PYTHONPATH"] = stable(Path(__file__).resolve().parent.parent)
    return kept


def plist(command, target, runs=True):
    out = {"Label": JOB, "ProgramArguments": command, "RunAtLoad": runs, "KeepAlive": runs,
           "ProcessType": "Interactive",  # else macOS slows it and every agent it starts
           "AbandonProcessGroup": True,  # agents and checks outlive a restart of the job
           "StandardOutPath": str(log_path()), "StandardErrorPath": str(log_path()),
           "EnvironmentVariables": environment(command)}
    if target.startswith("user/"):
        out["LimitLoadToSessionType"] = "Background"
    return plistlib.dumps(out)


def loaded():
    """(domain, what launchctl prints) for each domain that holds the job."""
    found = [(d, launchctl("print", f"{d}/{JOB}")) for d in domains()]
    return [(d, out.stdout) for d, out in found if out.returncode == 0]


def unload():
    for target, _ in loaded():
        launchctl("bootout", f"{target}/{JOB}")


def start(command):
    """Installs the job to run `command` and starts it. Running it again replaces the job with this one."""
    command = [stable(command[0]), *command[1:]]
    unload()
    settings.home().mkdir(parents=True, exist_ok=True, mode=0o700)
    trim_log()
    target = domain()
    path = plist_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(plist(command, target))
    for attempt in range(5):  # launchd refuses while the old job is still leaving
        done = launchctl("bootstrap", target, str(path))
        if done.returncode == 0:
            break
        time.sleep(attempt * 0.5)
    else:
        raise RuntimeError(f"macOS did not start the job: {done.stderr.strip()}")
    launchctl("kickstart", f"{target}/{JOB}")


def stop():
    """Stops it, and keeps it from starting again at the next login."""
    path = plist_path()
    if path.exists():
        settings.home().mkdir(parents=True, exist_ok=True, mode=0o700)
        stopped_mark().touch()
        unload()
        kept = plistlib.loads(path.read_bytes())
        path.write_bytes(plistlib.dumps({**kept, "RunAtLoad": False, "KeepAlive": False}))
    else:
        unload()


def running_since(pid):
    """When the process started, in seconds, or None."""
    out = subprocess.run(["/bin/ps", "-o", "etime=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    if not out:
        return None
    days, _, clock = out.rpartition("-")
    seconds = 0
    for part in clock.split(":"):
        seconds = seconds * 60 + int(part)
    return time.time() - seconds - int(days or 0) * 86400


def state():
    """{"state": "not installed" | "stopped" | "running" | "failing", "since": seconds or None, "words": str}"""
    def answer(name, since=None, words=""):
        return {"state": name, "since": since, "words": words}
    found = loaded()
    if not found:
        return answer("stopped" if plist_path().exists() else "not installed")
    printed = dict(re.findall(r"^\t(state|pid|last exit code|last terminating signal) = (.+)$", found[0][1], re.M))
    if "pid" in printed:
        return answer("running", since=running_since(int(printed["pid"])))
    code = printed.get("last exit code", "0").split(":")[0]
    if code in ("0", "(never exited)") and "last terminating signal" not in printed:
        return answer("stopped")
    return answer("failing", words=last_words() or printed.get("last terminating signal") or f"exit code {code}")


def last_words(lines=3):
    path = log_path()
    if not path.exists():
        return ""
    with open(path, "rb") as f:
        f.seek(max(0, path.stat().st_size - 4000))
        said = [x for x in f.read().decode("utf-8", "replace").splitlines() if x.strip()]
    return "\n".join(said[-lines:])[-600:]


def trim_log(limit=LOG_LIMIT):
    """Keeps the newer half once the log passes the limit. Rewritten in place, since launchd holds it open."""
    path = log_path()
    if not path.exists() or path.stat().st_size <= limit:
        return
    with open(path, "r+b") as f:
        f.seek(-(limit // 2), os.SEEK_END)
        f.readline()  # the line that was cut
        kept = f.read()
        f.seek(0)
        f.write(kept)
        f.truncate()


def keep_awake(held, wanted, pid=None):
    """Holds `caffeinate` while wanted: a lane is running and the setting is on. Takes the hold of the last call, or
    None, and returns the hold there is now."""
    alive = held is not None and held.poll() is None
    if wanted and not alive:
        tool = os.environ.get("PUSHBOAT_CAFFEINATE") or "/usr/bin/caffeinate"
        # -w lets go by itself when the program ends.
        return subprocess.Popen([tool, "-i", "-w", str(pid or os.getpid())])
    if not wanted and alive:
        held.terminate()
        held.wait(timeout=10)
    return held if wanted else None
