"""Starts an agent in a folder, follows it, stops it and reads what it did. Also the one call with no tools.

A run is a process of its own that outlives this program. A small shell beside it writes the exit code to a file when it
ends, so a restarted program reads how a run ended. Claude Code is the only agent; another is one more entry in AGENTS."""
from __future__ import annotations

import calendar
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import suppress
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, NamedTuple
from zoneinfo import ZoneInfo

from pushboat import COMMAND, NAME, keychain, lanes, prompts, sandbox, settings
from pushboat.shapes import SignedOut

HERE = Path(__file__).resolve().parent
TOOLS = "Read,Edit,Write,Glob,Grep,Bash"
LONGEST_COMMAND = 60  # minutes an agent may give one command: a build can wait for others on a busy Mac
# Where the usual tools keep what they downloaded and compiled.
CACHES = {"XDG_CACHE_HOME": "xdg", "npm_config_cache": "npm", "YARN_CACHE_FOLDER": "yarn", "PIP_CACHE_DIR": "pip", "UV_CACHE_DIR": "uv", "GOMODCACHE": "gomod",
          "GOCACHE": "go", "CARGO_HOME": "cargo", "GRADLE_USER_HOME": "gradle", "CP_HOME_DIR": "pods", "PLAYWRIGHT_BROWSERS_PATH": "browsers"}
MODEL_SIGN_IN = ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_BASE_URL")  # one of the first two is enough
CLAUDE_TOKEN = "claude-token"  # its name in the Keychain, beside Pushboat's other secrets
NO_TOKEN = (f"Claude needs a token of its own in the sandbox, where the Keychain is closed. Run `claude setup-token` in Terminal "
            f"and give {NAME} the token in Settings, Agents")
# $0 is the exit file. The trap lets the shell outlive a polite stop long enough to write the code. The shell says its own
# number first, so a run can be found again when the program stopped before it could save it.
WRAPPER = 'trap : TERM INT HUP\necho $$ > "$0.pid"\n"$@"\necho $? > "$0.new" && mv "$0.new" "$0"'
LIMIT_MINUTES = 60  # when a limit is reached and no reset time is said
BUILDERS = re.compile(r"xcodebuild|swiftc|clang(\+\+)?|gcc|g\+\+|rustc|make|cmake|ninja|bazel|gradlew?|mvn|tsc|webpack|"
                      r"pytest|jest|vitest|tox|rspec")
RUNS = {(tool, verb) for tool, verbs in (("cargo", "build test"), ("swift", "build test"), ("go", "build test"),
                                         ("npm", "test run"), ("yarn", "test build"), ("pnpm", "test run build"),
                                         ("bun", "test run"), ("mix", "test"), ("dotnet", "build test"),
                                         ("-m", "pytest unittest"), ("node", "--test")) for verb in verbs.split()}
SIGNED_OUT = re.compile(r"not logged in|please run\W+(claude\s+)?(auth\s+)?/?login|invalid api key|authentication_error|"
                        r"oauth token (has )?(expired|been revoked)|failed to authenticate", re.I)


class AskFailed(Exception):
    """The model gave no answer that can be read."""


class LimitReached(Exception):
    def __init__(self, until):
        super().__init__(f"the model's limit is reached until {until:%H:%M} UTC")
        self.until = until


@dataclass
class Started:
    """One run, in the shape that is saved and read back after a restart."""
    agent: str
    pid: int
    born: str  # when the process started, so another one with the same number is not taken for it
    transcript: str

    def to_dict(self):
        return asdict(self)


@dataclass
class Result:
    exit: int | None  # None: it was cut off and said nothing
    ok: bool
    text: str
    tokens: object  # shapes.Tokens
    limit: datetime | None  # when the model's limit lifts, if that is what ended it
    signed_out: bool


# ---- the clean environment
def lane_env(settings_, lane):
    """What an agent, and the check command, get to see. No GitHub token, no tracker key, no SSH agent."""
    number = Path(lane).name.removeprefix("lane-")
    key = next((key for n, key in lanes.holders().items() if str(n) == number), Path(lane).name)
    found = clean_env(settings.lanes_home() / ".env" / Path(lane).name, key)
    return found | own_things(number, settings_) if number.isdecimal() else found


def turns():
    """The folder where builds of every lane wait for a place."""
    return f"/private/tmp/{COMMAND}-{os.getuid()}/turns"


def turn(places):
    """One file that an agent can start, whatever its shell is: zsh takes a variable with several words for one name."""
    text = f'#!/bin/sh\nexec {shlex.join([sys.executable, "-I", str(HERE / "turn.py"), turns(), str(places)])} "$@"\n'
    file = Path(turns()).with_name(f"turn-{hashlib.sha256(text.encode()).hexdigest()[:12]}")  # another copy of this program has a file of its own
    if not file.exists():
        new = file.with_name(f"{file.name}.{os.getpid()}")
        new.write_text(text)
        new.chmod(0o700)
        new.replace(file)
    return str(file)


def own_things(number, chosen):
    """What is this lane's alone, so that no two agents meet in a simulator, a port, a database or a temporary file."""
    mine = Path(f"/private/tmp/{COMMAND}-{os.getuid()}/lane-{number}")
    if any(folder.is_symlink() or folder.exists() and folder.stat().st_uid != os.getuid() for folder in (mine.parent, mine)):  # made by somebody else
        return {}
    for folder in (mine.parent, mine, Path(turns())):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    found = {f"{NAME.upper()}_LANE_NUMBER": number, f"{NAME.upper()}_PORT": str(20_000 + int(number) * 100), "TMPDIR": f"{mine}/",
             f"{NAME.upper()}_TURN": turn(max(1, chosen.checks))}
    if chosen.sandbox == "hidden" and not chosen.public:  # its home is new each time, and with it every download and compiled part
        kept = settings.lanes_home() / ".env" / f"cache-{number}"
        kept.mkdir(mode=0o700, parents=True, exist_ok=True)
        found |= {name: str(kept / part) for name, part in CACHES.items()}
    return found


def clean_env(own, lane):
    """own: a folder for the two things that stand in for the person's git and gh settings. lane: the ticket's key, so
    that a request from an agent's own process can be told from the owner's."""
    gh = own / "gh"
    shutil.rmtree(gh, ignore_errors=True)
    gh.mkdir(parents=True)
    config = own / "gitconfig"
    config.write_text(f"[user]\n\tname = {NAME} agent\n\temail = agent@localhost\n")
    keep = ("HOME", "USER", "LOGNAME", "TMPDIR")
    return {**{k: os.environ[k] for k in keep if os.environ.get(k)},
            f"{NAME.upper()}_LANE": lane, "PATH": settings.tool_path(), "LANG": os.environ.get("LANG") or "en_US.UTF-8", "TERM": "dumb",
            "BASH_MAX_TIMEOUT_MS": str(LONGEST_COMMAND * 60_000),
            "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
            "CLAUDE_CODE_SUBPROCESS_ENV_SCRUB": "1",  # what an agent runs is not given the sign-in the agent has
            "GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
            # an empty helper set last empties the list, whatever a lane's own settings name
            "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "credential.helper", "GIT_CONFIG_VALUE_0": "",
            "GIT_SSH_COMMAND": "false", "GH_CONFIG_DIR": str(gh), "GH_PROMPT_DISABLED": "1"}


def model_sign_in(level="off"):
    """What an agent signs in with. Only a call of the agent adds it: a project's check runs what an agent wrote."""
    found = {k: os.environ[k] for k in MODEL_SIGN_IN if os.environ.get(k)}
    if level == "off" or any(k in found for k in MODEL_SIGN_IN[:2]):
        return found
    token = keychain.get(CLAUDE_TOKEN)
    if not token:
        raise SignedOut(NO_TOKEN)
    return {**found, "CLAUDE_CODE_OAUTH_TOKEN": token}


def cannot_run(chosen):
    """Why no agent can run under these settings, or ""."""
    if why := sandbox.problem():  # also when it is off: Pushboat's own work on a lane needs one
        return why
    try:
        model_sign_in(chosen.sandbox)
    except SignedOut as e:
        return str(e)
    return ""


# ---- the agents
def hooks(folder, transcript, handoff_at, opened=(), asks=None):
    """-I and a full path, so nothing in the agent's folder can be imported in a hook's place. A guard that cannot start refuses:
    without that word Claude Code would let the call through."""
    def hook(matcher, script, *args, **more):
        command = shlex.join([sys.executable, "-I", str(HERE / script), *map(str, args)])
        return {"matcher": matcher, "hooks": [{"type": "command", "command": command, **more}]}
    asks = asks or {}
    also = [*(f"--never={words}" for words in asks.get("never", ())), *([f"--whole={asks['whole']}"] if asks.get("whole") else [])]
    found = {"PreToolUse": [hook("Read|Grep|Glob|Bash|Edit|Write", "guard.py", folder, settings.lanes_home(), settings.home(), *also, *opened,
                                 timeout=60, onFailure="block")]}
    if handoff_at:
        found["PostToolUse"] = [hook("", "handoff.py", folder, transcript, handoff_at)]
    if asks.get("role"):
        found["Stop"] = [hook("", "answer.py", transcript, folder)]
    return {"hooks": found}


def claude_line(model, system, tools, more):
    return ["-p", "--model", model, "--system-prompt", system, "--tools", tools,
            # the empty list leaves out one server that Claude Code has built in, and `--tools ""` does not reach it
            "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--disallowedTools", "mcp__*", "--disable-slash-commands",
            "--setting-sources", "", *more, "--no-session-persistence", "--output-format", "stream-json", "--verbose"]


def claude_work(model, system, folder, transcript, handoff_at, opened, asks=None):
    return claude_line(model, system, TOOLS, [
        "--settings", json.dumps(hooks(folder, transcript, handoff_at, opened, asks)),
        # Each one by name, and the folder guard says where. A mode that accepts edits does nothing here: Claude Code goes
        # back to asking when it keeps the sign-in from what an agent runs, and nobody is there to answer
        "--allowedTools", TOOLS, "--permission-prompts", "none"])


class Agent(NamedTuple):
    title: str
    program: str
    work: Callable  # arguments for a run with tools
    answer: Callable  # arguments for a call without
    signed_in: tuple  # arguments that exit 0 when it is signed in


AGENTS = {"claude": Agent("Claude Code", "claude", claude_work, lambda model, system: claude_line(model, system, "", []),
                          ("auth", "status"))}


def program_of(agent, env):
    found = shutil.which(agent.program, path=env["PATH"])
    if not found:
        raise FileNotFoundError(f"{agent.title} is not installed")
    return found


def signed_in(name, env):
    agent = AGENTS[name]
    try:
        return subprocess.run([program_of(agent, env), *agent.signed_in], env={**env, **model_sign_in()}, capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=60).returncode == 0
    except subprocess.TimeoutExpired:
        return False


# ---- the four calls
RUN_MARK = f"{NAME.upper()}_RUN"
children = {}  # pid: Popen, so that what this program started is reaped


def beside(transcript, kind):
    return Path(transcript).with_suffix(f".{kind}")


def where(chosen):
    """What is different where an agent works, for the end of its brief. Each agent reads it each time, so it is short."""
    if chosen.sandbox == "off":
        return ""
    names = [name for name, told in (("hidden.md", chosen.sandbox == "hidden"), ("apple.md", "apple" in chosen.kits)) if told]
    return "\n" + "".join(prompts.read(name, settings.home()) for name in ("sandbox.md", *names)) if names else ""


def try_guards(level="light"):
    """Why the folder guard or the sandbox does not hold on this Mac, or "". Each is given one thing that it must refuse, and one
    that it must let through: a protection that nobody tries can be gone for days."""
    with tempfile.TemporaryDirectory() as place:
        lane, secret = Path(place).resolve() / "lane-1", settings.home() / "guard-try"
        lane.mkdir()
        settings.write_private(secret, "closed\n")
        try:
            for command, wanted in ((f"cat {secret}", 2), ("ls", 0)):
                call = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(lane)})
                done = subprocess.run([sys.executable, "-I", str(HERE / "guard.py"), str(lane), place, str(settings.home())], input=call, capture_output=True, text=True, timeout=60)
                if done.returncode != wanted:
                    return f"The folder guard {'let through what it must refuse' if wanted else 'refused what it must let through'}: {done.stderr.strip()[-150:]}"
            if level == "off":
                return ""
            box = sandbox.Box(lane, "try", level, Path(place).resolve() / "own" if level == "hidden" else None)
            sandbox.settle(box)
            for path, wanted in ((secret, False), (Path("/bin/ls"), True)):
                done = subprocess.run(sandbox.line(box, ["/bin/cat", str(path)]), capture_output=True, timeout=60)
                if (done.returncode == 0) is not wanted:
                    return f"The sandbox {'refused what it must let through' if wanted else 'let through what it must refuse'}."
        except (OSError, subprocess.TimeoutExpired, sandbox.NoSandbox) as e:
            return f"The protections could not be tried: {e}"
        finally:
            secret.unlink(missing_ok=True)
    return ""


def start(folder, brief, *, agent="claude", model, system, env, transcript, chosen, handoff_at=0, asks=None):
    """Starts a run in `folder`, under the owner's settings. The brief goes in on standard input. handoff_at is 0 for an
    agent that writes no note. asks: what its answer needs and what the project forbids it: {"role", "rule", "asks", "repair",
    "never", "whole"}."""
    transcript = Path(transcript)
    transcript.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    entry = AGENTS[agent]
    env = {**env, **model_sign_in(chosen.sandbox)}
    line = [program_of(entry, env), *entry.work(model, system, folder, transcript, handoff_at, chosen.also_read, asks)]
    beside(transcript, "asks").write_text(json.dumps(asks or {}), encoding="utf-8")
    own = prompts.read("lane.md", settings.home()).format(number=env[f"{NAME.upper()}_LANE_NUMBER"], port=env[f"{NAME.upper()}_PORT"], last=int(env[f"{NAME.upper()}_PORT"]) + 99) \
        if f"{NAME.upper()}_LANE_NUMBER" in env else ""
    beside(transcript, "brief").write_text(f"{brief}\n{own}{where(chosen)}", encoding="utf-8")
    return spawn(line, folder, env, transcript, chosen, beside(transcript, "brief"), agent, (asks or {}).get("before", ""), (asks or {}).get("after", ""))


BEFORE_FAILED = "pushboat: the command before this run failed"
UNREADY = 97  # what a run ends with when the project's command before it failed
# The trap lets this shell outlive a polite stop, so that the last command runs then too. Neither command gets the agent's sign-in
AROUND = f"""own() {{ env {' '.join(f'-u {name}' for name in MODEL_SIGN_IN)} /bin/sh -c "$1" </dev/null >&2; }}
trap : TERM
after=$1; shift
code=0
if [ -n "$0" ]; then own "$0" || {{ code={UNREADY}; echo '{BEFORE_FAILED}' >&2; }}; fi
if [ $code = 0 ]; then "$@"; code=$?; fi
if [ -n "$after" ]; then own "$after"; fi
exit $code"""


def around(line, before="", after=""):
    """The project's own commands before and after a run, inside the same box. What the first one made ready, the last one clears."""
    return ["/bin/sh", "-c", AROUND, before, after, *line] if before or after else line


def spawn(line, folder, env, transcript, chosen, given=os.devnull, agent="", before="", after=""):
    """Any program as a run of its own: an agent, or the project's check. `chosen` is the owner's settings, which say what
    it is kept from. `given` is the file it reads from. before and after: the project's commands around it."""
    line = around(line, before, after)
    transcript = Path(transcript)
    transcript.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    for stale in (beside(transcript, "exit"), pid_file(transcript), beside(transcript, "handoff"), beside(transcript, "asked"), beside(transcript, "run"), beside(transcript, "after")):
        stale.unlink(missing_ok=True)
    if after:
        beside(transcript, "after").touch()
    env = {**env, RUN_MARK: sandbox.name_of(transcript)}
    if chosen.sandbox != "off":
        box = box_of(folder, env, transcript, chosen, given)
        line = sandbox.line(box, line)
        env.update(sandbox.settle(box))
    # the shell stands outside the box, so what a run ended with is not the run's to write
    with open(given, "rb") as stdin, open(transcript, "wb") as out, open(beside(transcript, "err"), "wb") as err:
        process = subprocess.Popen(["/bin/sh", "-c", WRAPPER, str(beside(transcript, "exit")), *line], cwd=folder, env=env,
                                   stdin=stdin, stdout=out, stderr=err, start_new_session=True)
    children[process.pid] = process
    started = Started(agent, process.pid, born(process.pid), str(transcript))
    settings.write_private(beside(transcript, "run"), json.dumps(started.to_dict()))
    return started


def own_folder(transcript):
    """The home and temporary folder of a run whose files are hidden from it."""
    return settings.lanes_home() / ".env" / sandbox.name_of(transcript)


def box_of(folder, env, transcript, chosen, given):
    python = (sys.executable, f"{sys.prefix}/pyvenv.cfg", sys.base_prefix)  # which runs the hooks
    own = own_folder(transcript) if chosen.sandbox == "hidden" else None
    return sandbox.Box(Path(folder), sandbox.name_of(transcript), chosen.sandbox, own, env["PATH"],
                       tuple(chosen.also_read), kits=tuple(chosen.kits), port=chosen.port,
                       files=(*python, HERE, beside(transcript, "asks"), env["GIT_CONFIG_GLOBAL"], env["GH_CONFIG_DIR"],
                              given, transcript, beside(transcript, "err"), *filter(None, [env.get(f"{NAME.upper()}_TURN")])),  # Node looks at the files it writes to
                       writes=(beside(transcript, "handoff"), beside(transcript, "asked"), *filter(None, (env.get(name) for name in CACHES)),
                               *([turns()] if f"{NAME.upper()}_TURN" in env else [])))


def pid_file(transcript):
    return Path(f"{beside(transcript, 'exit')}.pid")


def find(transcript):
    """The run that writes this transcript, when the program stopped before it could save it, else None."""
    path = beside(transcript, "run")
    if path.exists():
        return Started(**json.loads(path.read_text()))
    try:
        pid = int(pid_file(transcript).read_text())
    except (FileNotFoundError, ValueError):
        return None
    return Started("", pid, born(pid), str(transcript))


def exit_code(run):
    """What it ended with, or None when it has not said."""
    try:
        return int(beside(run.transcript, "exit").read_text())
    except (FileNotFoundError, ValueError):
        return None


def ps(*args):
    env = {"LC_ALL": "C", "TZ": "UTC", "PATH": "/bin:/usr/bin"}  # the same words for a start time after any restart
    return subprocess.run(["ps", *args], env=env, capture_output=True, text=True, errors="replace").stdout


def born(pid):
    """When the process started, or "" when there is none."""
    return ps("-o", "lstart=", "-p", str(pid)).strip()


def birth(pid):
    """The same in seconds since 1970, and the far future when there is none."""
    said = born(pid)
    return calendar.timegm(time.strptime(said)) if said else math.inf


def running(run):
    ended = beside(run.transcript, "exit").exists()
    process = children.get(run.pid)
    if process and (ended or process.poll() is not None):
        process.wait()  # with the code written, the shell has nothing left to do
        del children[run.pid]
    if ended:
        return False
    state = ps("-o", "stat=", "-p", str(run.pid)).strip()
    return bool(state) and not state.startswith("Z") and born(run.pid) == run.born


def processes():
    """{pid: (parent, group, the command's first three words)} of everything alive. Three words: an agent's own command
    line carries its whole prompt."""
    found = {}
    for line in ps("-axo", "pid=,ppid=,pgid=,stat=,command=").splitlines():
        pid, parent, group, state, *command = line.split(None, 4)
        if not state.startswith("Z"):
            found[int(pid)] = (int(parent), int(group), (command[0].split()[:3] if command else []))
    return found


def under(table, pid):
    """Every process started, directly or not, by pid."""
    found = {pid}
    while True:
        more = {child for child, (parent, *_) in table.items() if parent in found} - found
        if not more:
            return found - {pid}
        found |= more


def strays(run):
    """What a run left behind, with no parent left to tell. Its box tells of every one. A run without a box has only the
    mark in its environment and its group, and macOS shows no environment for its own programs: such a one in a group of
    its own is missed. So is, with or without a box, what macOS started because a run asked, as with `launchctl`."""
    name, ended = sandbox.name_of(run.transcript), beside(run.transcript, "exit")
    marked = {int(line.split(None, 1)[0]) for line in ps("-Ewwxo", "pid=,command=").splitlines() if f" {RUN_MARK}={name}" in line}
    # a group outlives its first process, and then its number can become another program's: that one is younger
    at = ended.stat().st_mtime if ended.exists() else 0
    group = {pid for pid, (_, group, _) in processes().items() if group == run.pid and birth(pid) <= at}
    return marked | group | sandbox.inside(name)


def members(run, seen):
    """What is left of a run: its group and everything it started, wherever that put itself. seen grows, because a child
    whose parent died no longer says whose it was."""
    table = processes()
    if run.pid in table and born(run.pid) == run.born:  # else the number is another program's
        seen |= {pid for pid, (_, group, _) in table.items() if group == run.pid} | {run.pid}
    for pid in tuple(seen):
        seen |= under(table, pid)
    return (seen & table.keys()) - {os.getpid()}


def stop(run, grace=10):
    """Ends the run and everything it started, also what stayed when it ended by itself: asked first, then killed. A run with a
    command that cleans up after it gets a minute for that."""
    seen, grace = set(), 60 if grace == 10 and beside(run.transcript, "after").exists() else grace
    for sig in (signal.SIGTERM, signal.SIGKILL, signal.SIGKILL):  # the last is for what started as we looked
        seen |= strays(run)
        left = members(run, seen)
        if not left:
            break
        for pid in left:
            try:
                os.kill(pid, sig)
            except (ProcessLookupError, PermissionError):
                pass
        until = time.monotonic() + grace
        while left and time.monotonic() < until:
            time.sleep(0.05)
            running(run)  # reaps
            left = members(run, seen)
    running(run)
    sandbox.remove(own_folder(run.transcript))


def read_lines(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return []


def forget_old(days, now):
    """Removes what every run and every question of more than `days` ago left: what it read, what its commands printed and
    what it said. Its counts stay in the history."""
    for folder in ("runs", "asks"):
        for file in (settings.home() / folder).glob("*"):
            with suppress(FileNotFoundError):
                if file.stat().st_mtime < now - days * 86400:
                    file.unlink()


def events(lines):
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue  # the last line may be half written
        if isinstance(event, dict):
            yield event


def result_event(lines):
    return next((e for e in reversed(list(events(lines))) if e.get("type") == "result"), {})


def last_message_in(lines):
    for event in reversed(list(events(lines))):
        if event.get("type") == "result" and event.get("result"):
            return event["result"]
        if event.get("type") == "assistant":
            content = (event.get("message") or {}).get("content") or []
            if text := "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"):
                return text
    return ""


LONG = 20  # seconds from which a command is worth not running a second time
AT_ONCE = 10  # seconds in which a command that edits a file and then tests it does the first


def long_commands(transcript, changed, most=5):
    """(command, whether it ended well, what it printed) for the longest commands of a run that worked on the code as it is now. changed: when a
    file of it last changed. One in the background is left out, because its result is not with it."""
    asked, found = {}, []
    for event in events(read_lines(transcript)):
        message = event.get("message")  # a line about a refusal has text there
        content = message.get("content") if isinstance(message, dict) else None
        for part in content if isinstance(content, list) and event.get("timestamp") else ():
            at = datetime.fromisoformat(event["timestamp"]).timestamp()
            if not isinstance(part, dict):
                continue
            if part.get("type") == "tool_use" and part.get("name") == "Bash" and not part["input"].get("run_in_background"):
                asked[part["id"]] = at, part["input"].get("command", "")
            elif part.get("type") == "tool_result" and part.get("tool_use_id") in asked:
                began, command = asked[part["tool_use_id"]]
                said = part.get("content") or ""
                if at - began >= LONG and began + AT_ONCE >= changed:
                    found.append((at - began, at, command, not part.get("is_error"), said if isinstance(said, str) else "".join(
                        one.get("text", "") for one in said if isinstance(one, dict))))
    return [tuple(rest) for _, _, *rest in sorted(sorted(found, reverse=True)[:most], key=lambda one: one[1])]


def result(run, now=None):
    """What the run did, as far as its files say. Good to ask while it runs, too."""
    from pushboat.logs import read_run
    lines, said = read_lines(run.transcript), read_lines(beside(run.transcript, "err"))
    code, end = exit_code(run), result_event(lines)
    ok = code == 0 and bool(end) and not end.get("is_error")
    limit = None if ok else usage_reset([*lines, *(s for s in said if not s.startswith("{"))], now)
    errors = "\n".join([*said, str(end.get("result", "")) if end.get("is_error") else ""])
    return Result(code, ok, last_message_in(lines), read_run(lines), limit, not ok and bool(SIGNED_OUT.search(errors)))


def last_message(run):
    return last_message_in(read_lines(run.transcript))


def silent(run, now=None):
    """Seconds since it last wrote anything."""
    try:
        written = Path(run.transcript).stat().st_mtime
    except FileNotFoundError:
        return 0
    return max(0, (now or time.time()) - written)


def unanswered(transcript, most=400_000):
    """Whether its last command has not answered yet, whatever that command is called."""
    try:
        with open(transcript, "rb") as f:
            f.seek(max(0, os.path.getsize(transcript) - most))
            lines = f.read().decode(errors="replace").splitlines()
    except OSError:
        return False
    asked = set()
    for event in events(lines):
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for part in content if isinstance(content, list) else ():
            if isinstance(part, dict) and part.get("type") == "tool_use" and part.get("name") == "Bash":
                asked.add(part.get("id"))
            elif isinstance(part, dict) and part.get("type") == "tool_result":
                asked.discard(part.get("tool_use_id"))
    return bool(asked)


def testing(run):
    """True when a build or a test runs under it, or a command has not answered yet, which is why it may be quiet for long."""
    if unanswered(run.transcript):
        return True
    table = processes()
    for pid in under(table, run.pid):
        names = [os.path.basename(word) for word in table[pid][2]]
        if any(BUILDERS.fullmatch(n) for n in names) or RUNS & set(zip(names, names[1:])):
            return True
    return False


def usage_reset(texts, now=None, default_minutes=LIMIT_MINUTES):
    """When a usage limit lifts, from a run's transcript lines and error text; None if no limit was hit.
    Reads the rate_limit_event first, then the program's own words ("... limit · resets 3pm (Zone)") in its errors and
    in an error result. The rest of a transcript is the agent's and its tools' words, and is never read for this."""
    now = now or datetime.now(timezone.utc)
    hit, said = None, []
    for line in texts:
        if not line.startswith("{"):
            said.append(line)
            continue
        for event in events([line]):
            if event.get("type") == "result" and event.get("is_error"):
                said.append(str(event.get("result", "")))
            elif event.get("type") == "rate_limit_event":
                info = event.get("rate_limit_info") or {}
                if info.get("status") == "rejected":
                    at = info.get("resetsAt")
                    later = moment(at) if at else now + timedelta(minutes=default_minutes)
                    hit = max(hit or later, later)
    if hit:
        return hit
    blob = "\n".join(said)
    if m := re.search(r"usage limit reached\|(\d{9,13})", blob, re.I):
        return moment(int(m[1]))
    if not re.search(r"hit your (session |weekly |opus |sonnet |fable )?limit|usage limit reached", blob, re.I):
        return None
    m = re.search(r"resets (?:([A-Z][a-z]{2}) (\d{1,2}),? (?:at )?)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)(?: \(([^)]+)\))?", blob, re.I)
    if not m:
        return now + timedelta(minutes=default_minutes)
    month, day, hour, minute, half, zone = m.groups()
    try:
        here = now.astimezone(ZoneInfo(zone) if zone else None)
    except (KeyError, ValueError):
        here = now.astimezone()
    at = here.replace(hour=int(hour) % 12 + (12 if half.lower() == "pm" else 0), minute=int(minute or 0), second=0, microsecond=0)
    if month:
        at = at.replace(month=datetime.strptime(month, "%b").month, day=int(day))
        if at < here - timedelta(days=1):
            at = at.replace(year=at.year + 1)
    elif at <= here:
        at += timedelta(days=1)
    return at.astimezone(timezone.utc)


def moment(seconds):
    return datetime.fromtimestamp(seconds / 1000 if seconds > 1e12 else seconds, timezone.utc)


# ---- one call with no tools
def read_json(text):
    """The JSON object or list in a model's answer: the last fenced block that is one, else the longest one in the text."""
    for raw in reversed(re.findall(r"```(?:json)?[ \t]*\n(.*?)^[ \t]*```", text, re.S | re.M)):
        try:
            found = json.loads(raw)
        except ValueError:
            continue
        if isinstance(found, (dict, list)):
            return found
    decoder, best, size, end = json.JSONDecoder(), None, 0, 0
    for start_ in (m.start() for m in re.finditer(r"[\[{]", text)):
        if start_ < end:
            continue
        try:
            found, end = decoder.raw_decode(text, start_)
        except ValueError:
            continue
        if end - start_ > size:
            best, size = found, end - start_
    if best is None:
        raise AskFailed("the answer holds no JSON")
    return best


def ask(role, system, text, timeout=600, transcript=None):
    """One call with no tools, for investigation, planning and questions. role: {"agent", "model"} from the settings.
    Returns the JSON in the answer. transcript, when given, keeps the stream so its tokens can be counted."""
    agent = AGENTS[role["agent"]]
    with tempfile.TemporaryDirectory() as empty:
        env = clean_env(Path(empty) / "env", "ask")
        env.update(model_sign_in())
        line = [program_of(agent, env), *agent.answer(role["model"], system)]
        process = subprocess.Popen(line, cwd=empty, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, errors="replace", start_new_session=True)
        try:
            out, err = process.communicate(text, timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            raise AskFailed(f"no answer within {timeout} seconds") from None
    if transcript:
        settings.write_private(Path(transcript), out)
    end = result_event(out.splitlines())
    if process.returncode == 0 and end and not end.get("is_error"):
        return read_json(str(end.get("result", "")))
    if until := usage_reset([*out.splitlines(), *err.splitlines()]):
        raise LimitReached(until)
    said = f"{err}\n{end.get('result', '')}".strip()
    if SIGNED_OUT.search(said):
        raise SignedOut(said[-300:])
    raise AskFailed(said[-300:] or "the agent ended without an answer")
