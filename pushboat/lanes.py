"""Pushboat's own bare copy of the repository, and the work folders agents write in.

A lane is a clone of that copy that cannot push. Whatever carries a sign-in runs only in the copy. What an agent left in
its lane is never trusted, not even to stay as it is: something it started may still be changing it. So all work on a
lane is done in a box that holds the lane and no network, and its commits come out as one file."""
from __future__ import annotations

import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
from contextlib import contextmanager, suppress
from functools import lru_cache
from pathlib import Path

from pushboat import BRANCH, LINE, NAME, mac, memory, sandbox, settings
from pushboat.handoff import NOTE
from pushboat.sandbox import remove
from pushboat.shapes import KEY

NO_PUSH = "no://push-from-a-lane"
SAFE = ("-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "commit.gpgSign=false")
LONGEST = 10 * 60  # seconds one piece of work on a lane may take: a large project's files, and nothing that waits forever
NOTE_LIMIT = 200_000  # bytes read of a note
PROOF = "review-proof"  # where agents put pictures and logs that show something. It is no part of a change
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
CONFIG = """[core]
\trepositoryformatversion = 0
\tbare = false
\tlogallrefupdates = true
\tprecomposeunicode = true
[remote "origin"]
\turl = "{url}"
\tpushurl = {no_push}
\tfetch = +refs/heads/*:refs/remotes/origin/*
"""


class LaneError(Exception):
    """git could not do it. The message carries what git said."""


AWAY = "The disk with the lanes is not connected"
WHOLE = 1_000_000  # lines around a change, which is all of any file


# ---- the disk the lanes are on
def connected_disks():
    return mac.disks(settings.VOLUMES)


def free():
    """GB free on the disk that holds the lanes, or None when that disk is not connected."""
    if settings.lanes_away():
        return None
    return shutil.disk_usage(existing(settings.lanes_home())).free / mac.GB


def least_free():
    """GB free on the disk with the lanes or on the startup disk, whichever has less. The list of issues is on the second."""
    mine = shutil.disk_usage(existing(settings.home())).free / mac.GB
    lanes_ = free()
    return mine if lanes_ is None else min(mine, lanes_)


def existing(path):
    while not path.exists():
        path = path.parent
    return path


def disk_of(disks):
    """The one of `disks` that holds the lanes, or None."""
    if settings.lanes_away():
        return None
    name = settings.lanes_disk()
    if found := next((d for d in disks if d["name"] == name), None):
        return found
    usage = shutil.disk_usage(existing(settings.lanes_home()))
    return min(disks, default=None, key=lambda d: abs(d["total"] - usage.total / mac.GB) + abs(d["free"] - usage.free / mac.GB))


def disk_choices(disks):
    """[[value, words]] to choose the lanes' disk from. "" is the startup disk; a chosen one that is away stays listed."""
    if not disks:
        return []
    found = [["" if mac.startup(d["name"], settings.VOLUMES) else d["name"], f"{d['name']}, {d['free']} GB free"]
             for d in disks]
    if "" not in (value for value, _ in found):  # it shares its space with a disk listed before it
        found.insert(0, ["", f"Startup disk, {shutil.disk_usage(Path.home()).free / mac.GB:.0f} GB free"])
    chosen = settings.lanes_disk()
    if settings.lanes_away():  # also when the list was read before it went
        found = [one for one in found if one[0] != chosen] + [[chosen, f"{chosen}, not connected"]]
    return found


def folder_on(name):
    """The lanes folder for the disk of this name, "" for the startup disk. Only a disk from the list is taken."""
    if name == "":
        return ""
    if name not in (d["name"] for d in connected_disks() if not mac.startup(d["name"], settings.VOLUMES)):
        raise ValueError("Choose a disk from the list.")
    if not os.access(settings.VOLUMES / name, os.W_OK):
        raise ValueError(f"{NAME} cannot make a folder on {name}.")
    return str(settings.VOLUMES / name / settings.LANES_NAME)


def note_away(now):
    """Remembers that the disk with the lanes was not there at this moment. In a file, so a restart does not forget it."""
    settings.write_private(settings.home() / "away", str(now))


def was_away(since):
    """Whether that disk was gone at any time after this moment, as far as anyone looked."""
    path = settings.home() / "away"
    return path.exists() and float(path.read_text() or 0) >= since


def repo():
    return settings.project() / "repo.git"


OUT_OF_SEARCH = ".noindex"  # macOS does not index a folder that ends in this, and builds write thousands of files


def lanes_here():
    """This project's lanes. Another one's are beside them, in a folder of that name. A folder from before 0.2.6 keeps its
    name until it is empty: what was built in it knows its path."""
    before = settings.lanes_home() / settings.named(settings.load().repo)
    return before if before.is_dir() else before.with_name(before.name + OUT_OF_SEARCH)


def folder(number):
    return lanes_here() / f"lane-{number}"


def branch(key):
    """The branch of an issue. A branch of the merge line has its own name."""
    if re.fullmatch(LINE + r"\d+", key):
        return key
    if not KEY.fullmatch(key):
        raise ValueError(f"{key!r} is not an issue key")
    return BRANCH + key


def checked(name):
    if not re.fullmatch(r"\w[\w./-]*", name) or ".." in name:
        raise ValueError(f"{name!r} is not a branch name")
    return name


# ---- git
# The person's own git settings reach no call. One line there can send every fetch over SSH or to another address.
NOT_THEIRS = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}


def quiet_env():
    """For git calls that need no sign-in: nothing of the person's settings, tokens or keys."""
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TMPDIR") if k in os.environ}
    who = {f"GIT_{role}_{part}": value for role in ("AUTHOR", "COMMITTER")
           for part, value in (("NAME", NAME), ("EMAIL", f"{NAME.lower()}@localhost"))}
    return {**env, **who, **NOT_THEIRS, "GIT_SSH_COMMAND": "false"}


NETWORK, HERE = 600, 180  # seconds that a git command may take, with GitHub and without
TOO_LONG = "git gave no answer in"


def run_git(args, env=None, ok=(0,)):
    """env, when given, is added to this program's own and carries a sign-in. One that takes too long is ended with every
    program that it started: a hung connection would stop every lane."""
    longest = HERE if env is None else NETWORK
    env = quiet_env() if env is None else {**os.environ, **env, **NOT_THEIRS}
    line = ["git", *SAFE, *args]
    with subprocess.Popen(line, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
                          stdin=subprocess.DEVNULL, start_new_session=True) as process:
        try:
            out, wrong = process.communicate(timeout=longest)
        except subprocess.TimeoutExpired:
            with suppress(ProcessLookupError, PermissionError):
                os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            raise LaneError(f"{TOO_LONG} {longest // 60} minutes") from None
    done = subprocess.CompletedProcess(line, process.returncode, out, wrong)
    if done.returncode not in ok:
        raise LaneError(done.stderr.strip()[-2000:] or f"git exited with {done.returncode}")
    return done


def in_repo(*args, **how):
    return run_git(["-C", str(repo()), *args], **how)


def boxed(path, command, ok=(0,), out=subprocess.PIPE):
    """Runs a command on a lane, in a box with it: what an agent planted there may start, and reaches nothing else."""
    env = {**quiet_env(), "HOME": "/var/empty", "PATH": sandbox.direct(quiet_env().get("PATH", os.defpath))}
    git = shutil.which("git", path=env["PATH"])
    box = sandbox.Box(path, sandbox.name_of(path), files=tuple(sandbox.whole(git)) if git else ())
    try:
        line = sandbox.line(box, command)
    except sandbox.NoSandbox as e:
        raise LaneError(str(e)) from None
    with subprocess.Popen(line, cwd=path, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.PIPE, text=True,
                          errors="replace", start_new_session=True) as process:
        try:
            said, wrong = process.communicate(timeout=LONGEST)
        except subprocess.TimeoutExpired:
            raise LaneError(f"work in {path.name} was not done after {LONGEST} seconds") from None
        finally:
            with suppress(ProcessLookupError, PermissionError):
                os.killpg(process.pid, signal.SIGKILL)  # also what it started and left
    if process.returncode not in ok:
        raise LaneError(wrong.strip()[-2000:] or f"{command[0]} ended with {process.returncode}")
    return subprocess.CompletedProcess(command, process.returncode, said, wrong)


def in_lane(path, *args, **how):
    # named outright, so a lane's settings cannot point git at another folder
    return boxed(path, ["git", *SAFE, f"--git-dir={path / '.git'}", f"--work-tree={path}", "-C", str(path), *args], **how)


def head(ref):
    """The commit a ref of the copy names, or ""."""
    return in_repo("rev-parse", "--verify", "-q", f"{ref}^{{commit}}", ok=(0, 1, 128)).stdout.strip()


def is_ancestor(older, newer):
    return in_repo("merge-base", "--is-ancestor", older, newer, ok=(0, 1)).returncode == 0


# ---- the copy
def update(url, main, env):
    """Brings the main branch, and Pushboat's branches as GitHub has them, into the copy. env carries the sign-in."""
    checked(main)
    repo().parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    run_git(["init", "-q", "--bare", str(repo())])
    in_repo("config", "receive.hideRefs", "refs/")  # a lane pushing straight at the copy is refused
    in_repo("fetch", "-q", "--no-tags", "--prune", "--", url, f"+refs/heads/{main}:refs/heads/{main}",
            *(f"+refs/heads/{ours}*:refs/remotes/origin/{ours}*" for ours in (BRANCH, LINE)), env=env)


def catch_up(key):
    """Takes over commits someone added to the branch on GitHub. When an agent worked on it meanwhile, both are kept, and where
    they touch the same lines the ones from GitHub count: a person wrote them."""
    mine, theirs = head(f"refs/heads/{branch(key)}"), head(f"refs/remotes/origin/{branch(key)}")
    if theirs and (not mine or is_ancestor(mine, theirs)):
        in_repo("update-ref", f"refs/heads/{branch(key)}", theirs)
    elif theirs and mine and not is_ancestor(theirs, mine):
        done = in_repo("merge-tree", "--write-tree", "-Xtheirs", "--name-only", "--no-messages", "-z", mine, theirs, ok=(0, 1))
        if done.returncode:
            raise LaneError(f"what was pushed to {branch(key)} on GitHub does not go together with the work here")
        put_commit(key, done.stdout.split("\0")[0], (mine, theirs), "Merge what was pushed on GitHub")


def put_commit(key, tree, parents, words):
    """One more commit on the ticket's branch, made in the copy."""
    line = [part for parent in parents for part in ("-p", parent)]
    commit = in_repo("commit-tree", tree, *line, "-m", words).stdout.strip()
    in_repo("update-ref", f"refs/heads/{branch(key)}", commit, parents[0])
    return commit


def nudge(key):
    """A commit that changes no file, so that GitHub runs its checks again, or at last. Starting them there needs a right that can also
    start every other job."""
    before = head(f"refs/heads/{branch(key)}")
    return put_commit(key, f"{before}^{{tree}}", (before,), "Run the checks again: they did not start or did not finish")


# ---- who holds which lane
@contextmanager
def held():
    """The record of held lanes, {number: key}. Read and written under one lock, so no folder is given out twice."""
    settings.home().mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(settings.home() / "lanes.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = settings.project() / "held.json"
        record = {n: key for n, key in memory.read(path)[0].items() if n.isdecimal() and isinstance(key, str)}
        before = dict(record)
        yield record
        if record != before:
            settings.write_kept(path, json.dumps(record))


def hold_again(lost, others):
    """Lanes that a copy says were held, {number: key}, for issues that were lost from the list. others: the issues that
    were not, which keep theirs."""
    with held() as record:
        for number, key in lost.items():
            if key not in record.values() and record.get(number) not in others:
                record[number] = key


def holders():
    with held() as record:
        return {int(n): key for n, key in record.items()}


def folder_of(key):
    return next((folder(n) for n, holder in holders().items() if holder == key), None)


def take(key, main, clean=False):
    """(number, folder) of this ticket's lane. A new one is clean and on the ticket's branch, carried on from its saved
    work; with `clean` it also holds no build output of the ticket before. A lane it already holds is handed back as it is."""
    branch(key), checked(main)
    with held() as record:
        number = next((int(n) for n, holder in record.items() if holder == key), None)
        if number and real_git_dir(folder(number)):
            return number, folder(number)
        if not number:
            number = next(n for n in range(1, len(record) + 2) if str(n) not in record)
        catch_up(key)
        if clean and not settings.lanes_away():
            put_away(folder(number))
        prepare(folder(number), key, main)
        record[str(number)] = key  # last, so a take that stops early leaves the lane free
    return number, folder(number)


def put_by(key):
    """For a lane whose work cannot be saved or cleaned: the folder is kept under another name, so that the lane is free. Returns that name."""
    path = folder_of(key)
    if not path or not os.path.lexists(path):
        return ""
    left = path.with_name(f"left-{key}")
    remove(left)
    path.rename(left)
    return str(left)


def give(key):
    """Frees the ticket's lane. Save or reset first: the next ticket cleans the folder."""
    with held() as record:
        for number in [n for n, holder in record.items() if holder == key]:
            del record[number]


# ---- inside a lane
def real_git_dir(path):
    git = path / ".git"
    return not path.is_symlink() and git.is_dir() and not git.is_symlink() and (git / "HEAD").is_file()


def put_away(path):
    """Removes a lane, or its .git, under a name that no run may write to: what is still at work in it is locked out first."""
    lane = path.parent if path.name == ".git" else path
    aside = lane.with_name(lane.name + ".old")
    remove(aside)
    if os.path.lexists(path):
        path.rename(aside)
        remove(aside)


# $1 is the git settings and $2 what git leaves out. The rest goes: attributes, another place for storage, stale locks.
SCRUB = """cd .git && find . -name '*.lock' ! -type d -delete
rm -rf info config config.worktree commondir objects/info/alternates && mkdir info
printf %s "$1" > config && printf %s "$2" > info/exclude"""


def scrub(path):
    """Puts the lane's git settings back and drops what a killed program left locked."""
    boxed(path, ["/bin/sh", "-c", SCRUB, "scrub", CONFIG.format(url=repo(), no_push=NO_PUSH), f"/{NOTE}\n"])


def read_note(key):
    """The note a writer left for the next one, or ""."""
    path = folder_of(key)
    return boxed(path, ["/usr/bin/head", "-c", NOTE_LIMIT, NOTE], ok=(0, 1)).stdout.strip() if path else ""


def drop_note(key):
    if path := folder_of(key):
        boxed(path, ["/bin/rm", "-rf", NOTE])


def swept(path):
    """Whether everything that git does not have is gone from this folder. What a run left without the right to change it gets that right."""
    if not in_lane(path, "clean", "-q", "-ffd", ok=(0, 1)).returncode:
        return True
    boxed(path, ["/bin/chmod", "-R", "u+rwX", "."], ok=(0, 1))
    return not in_lane(path, "clean", "-q", "-ffd", ok=(0, 1)).returncode


def prepare(path, key, main):
    """A clean checkout of the ticket's branch. Its .git is made new each time; ignored build output stays."""
    if settings.lanes_away():
        raise LaneError(AWAY)
    start = head(f"refs/heads/{branch(key)}")
    if not start or is_ancestor(start, main):
        start = head(f"refs/heads/{main}")
    if not start:
        raise LaneError(f"there is no {main} branch in the copy yet")
    if path.is_symlink() or path.is_file():
        path.unlink()
    settings.lanes_kept()
    path.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(path.name + ".new")
    remove(fresh)
    run_git(["clone", "-q", "--no-hardlinks", "--no-checkout", "--", str(repo()), str(fresh)])
    sandbox.end(sandbox.name_of(path))  # what something planted here started while we worked
    put_away(path / ".git")
    (fresh / ".git").rename(path / ".git")
    remove(fresh)
    scrub(path)
    in_lane(path, "update-ref", f"refs/heads/{branch(key)}", start)
    in_lane(path, "symbolic-ref", "HEAD", f"refs/heads/{branch(key)}")
    in_lane(path, "read-tree", "HEAD")
    in_lane(path, "update-index", "-q", "--refresh", ok=(0, 1))  # unchanged files keep their times, so builds stay quick
    in_lane(path, "reset", "-q", "--hard")
    if not swept(path):  # then the folder goes, with what nobody can clean, and a new one takes its place
        put_away(path)
        return prepare(path, key, main)
    if not in_lane(path, "ls-files", NOTE).stdout:
        boxed(path, ["/bin/rm", "-rf", NOTE])


def at_commit(path, commit):
    """A folder with this commit checked out and nothing else in it but earlier build output. For runs on main, which hold no lane."""
    if settings.lanes_away():
        raise LaneError(AWAY)
    settings.lanes_kept()
    path.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(path.name + ".new")
    remove(fresh)
    run_git(["clone", "-q", "--no-hardlinks", "--no-checkout", "--", str(repo()), str(fresh)])
    put_away(path / ".git")
    (fresh / ".git").rename(path / ".git")
    remove(fresh)
    scrub(path)
    in_lane(path, "update-ref", "--no-deref", "HEAD", commit)
    in_lane(path, "read-tree", "HEAD")
    in_lane(path, "update-index", "-q", "--refresh", ok=(0, 1))
    in_lane(path, "reset", "-q", "--hard")
    if not swept(path):
        put_away(path)
        return at_commit(path, commit)


def merges_between(good, bad):
    """[(commit, its first line)] of what came into main after `good`, up to and with `bad`, oldest first."""
    if not good or not is_ancestor(good, bad):
        return []
    said = in_repo("log", "--first-parent", "--reverse", "--format=%H%x09%s", f"{good}..{bad}").stdout
    return [tuple(line.split("\t", 1)) for line in said.splitlines()]


def built_before(path, since):
    """Whether the lane holds something that git leaves out and that is older than this moment: what an earlier issue built."""
    if not path:
        return False
    left_out = in_lane(path, "ls-files", "-z", "-o", "-i", "--exclude-standard", "--directory", "--no-empty-directory").stdout.split("\0")
    return any(os.lstat(path / name).st_mtime < since for name in left_out if name and os.path.lexists(path / name))


def clean_build(path):
    """Everything that is not in git goes, build output too."""
    if path:
        in_lane(path, "clean", "-q", "-ffdx")


def reset(key, main):
    """Drops everything in the lane that the copy does not have: a reviewer's leftovers, or a branch gone stale."""
    path = folder_of(key)
    if path:
        prepare(path, key, main)


unsaved = {}  # {ticket: what could not be saved of its last run}, for the record


def save(key, main):
    """Commits what a gone writer left, never its handoff note or its pictures, and copies the commits. Returns the branch's commit."""
    path = folder_of(key)
    if path and real_git_dir(path):
        scrub(path)
        done = in_lane(path, "add", "-A", "--ignore-errors", "--", ".", f":(exclude,top){PROOF}", ok=(0, 1, 128))
        if done.returncode:  # a folder that is a project of its own, or a file nobody may read, stays out. Anything else is trouble
            rows = in_lane(path, "status", "--porcelain", "-z", "--no-renames", "-uall").stdout.split("\0")
            left = [row[3:] for row in rows if len(row) > 3 and row[1] != " " and not row[3:].startswith(f"{PROOF}/")]
            odd = [name for name in left if name.endswith("/") or not os.access(path / name, os.R_OK)]
            if len(odd) < len(left):
                raise LaneError(done.stderr.strip()[-300:] or "git could not store the work")
            unsaved[key] = odd
        if in_repo("cat-file", "-e", f"refs/heads/{checked(main)}:{NOTE}", ok=(0, 1, 128)).returncode:
            in_lane(path, "rm", "-q", "--cached", "--ignore-unmatch", "-f", NOTE)
        if in_lane(path, "diff", "--cached", "--quiet", ok=(0, 1)).returncode:
            in_lane(path, "commit", "-q", "--no-verify", "-m", "Work saved from a run that was cut off")
        return collect(key)
    return head(f"refs/heads/{branch(key)}")


def save_left(main, running=(), reviewed=()):
    """Every held lane nobody is working in. A reviewer's holds nothing worth keeping, so it is cleaned and freed. Any
    other has its changes committed and copied, never pushed, and stays held. A running one is left as it is."""
    for key in set(holders().values()) - set(running):
        if key in reviewed:
            reset(key, main)
            give(key)
        else:
            save(key, main)


def hand_over(path):
    """Brings the lane's commits into the copy, and returns the last one. The lane packs them into one file, which the
    copy reads as it would a stranger's. Git outside never opens the lane: its storage could lead to another project's."""
    tip = in_lane(path, "rev-parse", "--verify", "-q", "HEAD^{commit}").stdout.strip()
    if not COMMIT.fullmatch(tip):
        raise LaneError(f"{path.name} names no commit")
    if head(tip):
        return tip
    with tempfile.TemporaryDirectory(dir=settings.home()) as folder:
        file = Path(folder) / "commits"
        for but in (("--not", "--remotes=origin"), ()):  # all of it when the copy lost what it once gave the lane
            ok = (0, 1, 128) if but else (0,)
            with open(file, "wb") as out:
                in_lane(path, "bundle", "create", "-q", "-", "HEAD", *but, ok=ok, out=out)
            if in_repo("fetch", "-q", "--no-tags", "--", str(file), "HEAD", ok=ok).returncode == 0:
                break
    return head("FETCH_HEAD")


def collect(key):
    """Copies the lane's commits into the copy. Returns the branch's commit."""
    ref, path = f"refs/heads/{branch(key)}", folder_of(key)
    if not path or not real_git_dir(path):
        return head(ref)
    scrub(path)
    before, after = head(ref), hand_over(path)
    if before and is_ancestor(after, before):
        return before  # the lane is only behind
    if before and not is_ancestor(before, after):
        in_repo("update-ref", f"refs/saved/{key}/{before}", before)  # rewritten history loses nothing
    in_repo("update-ref", ref, after)
    return after


# ---- the branch, read and moved in the copy
def changes(key, main):
    """{file: lines added and removed} of what the branch changes against main. A binary file counts no lines."""
    out = in_repo("diff", "--numstat", "-z", "--no-renames", "--no-ext-diff", "--no-textconv",
                  f"{checked(main)}...{branch(key)}", "--").stdout
    rows = (row.split("\t", 2) for row in out.split("\0") if row)
    return {path: sum(int(n) for n in (added, removed) if n.isdigit()) for added, removed, path in rows}


def last_change(key, main):
    """When a file of the branch last changed in its lane, in seconds. One that was removed tells it by its folder."""
    path, on_it = folder_of(key) or folder(0), f"refs/heads/{branch(key)}"
    kept = in_repo("ls-tree", "-r", "-z", "--name-only", on_it).stdout
    gone = in_repo("diff", "-z", "--name-only", "--no-renames", "--diff-filter=D", f"{checked(main)}...{on_it}", "--").stdout
    try:
        return max((*(os.lstat(path / name).st_mtime for name in kept.split("\0") if name),
                    *(existing((path / name).parent).stat().st_mtime for name in gone.split("\0") if name)), default=float("inf"))
    except OSError:
        return float("inf")  # the lane is not what the branch is


def changed_lines(key, main, path):
    """The lines the branch adds to one file or takes out of it, also of one that git is told to call binary. A line of a YAML
    file has the keys above it in front."""
    by_key = path.lower().endswith((".yml", ".yaml"))
    out = in_repo("--literal-pathspecs", "diff", "--text", f"--unified={WHOLE if by_key else 0}", "--no-renames", "--no-ext-diff",
                  "--no-textconv", f"{checked(main)}...{branch(key)}", "--", path).stdout
    _, _, hunks = out.partition("\n@@")
    if by_key:
        return "\n".join(under_keys(hunks.split("\n")[1:]))
    # all of it but git's own lines: an odd line break inside a line makes a second one, which has no sign before it
    own = re.compile(r"@@ -\d+(,\d+)? \+\d+(,\d+)? @@|\\ No newline")
    return "\n".join(line for line in hunks.split("\n")[1:] if line and not own.match(line))


def under_keys(diff):
    """The changed lines of a diff that shows the whole file, each with every line that it stands under."""
    found, above = [], {"+": [], "-": []}  # the file as it is now, and as it was
    for line in diff:
        sign, text = line[:1], line[1:]
        if sign not in above and sign != " " or not text.strip() or text.lstrip().startswith("#"):
            continue  # a comment can stand further left than what it is in
        deep = len(text) - len(text.lstrip(" -"))
        for side in above if sign == " " else sign:
            while above[side] and above[side][-1][0] >= deep:
                above[side].pop()
            above[side].append((deep, text.strip()))
        if sign != " ":
            found.append(sign + " ".join(words for _, words in above[sign]))
    return found


def merge_main(key, main):
    """Merges main into the branch without a work folder. Returns the conflicting files, and then moves nothing."""
    ref = f"refs/heads/{branch(key)}"
    ours, theirs = head(ref), head(f"refs/heads/{checked(main)}")
    if not ours or not theirs:
        raise LaneError(f"the copy has no {main if ours else branch(key)} branch")
    if files := conflicts(ours, theirs):
        return files
    if not is_ancestor(theirs, ours):
        in_repo("update-ref", ref, join(ours, theirs, f"Merge {main} into {branch(key)}"), ours)
    return []


def merged(ours, theirs):
    """(the tree that two commits make together, the files in which they conflict). Moves nothing."""
    done = in_repo("merge-tree", "--write-tree", "--name-only", "--no-messages", "-z", ours, theirs, ok=(0, 1))
    tree, *files = [part for part in done.stdout.split("\0") if part]
    return tree, sorted(set(files)) if done.returncode else []


@lru_cache(maxsize=512)
def conflicts_in(repo_, ours, theirs):
    return tuple(merged(ours, theirs)[1])  # two commits never change, and each finished change is looked at in each sweep


def conflicts(ours, theirs):
    """The files in which these two commits conflict."""
    return list(conflicts_in(str(repo()), ours, theirs))


def join(ours, theirs, words):
    """A commit that holds both of these, or "" when they conflict. No branch moves."""
    tree, files = merged(ours, theirs)
    return "" if files else in_repo("commit-tree", tree, "-p", ours, "-p", theirs, "-m", words).stdout.strip()


def push(key, url, env, commit=""):
    """Pushes the branch from the copy, or this commit as the branch. env carries the sign-in. Never forced."""
    ref = f"refs/heads/{branch(key)}"
    in_repo("push", "-q", "--no-verify", "--", url, f"{commit or ref}:{ref}", env=env)


def line_branches():
    """The branches of the merge line that GitHub had when it was read last. A person can make one whose name only begins like that."""
    found = in_repo("for-each-ref", "--format=%(refname:lstrip=3)", f"refs/remotes/origin/{LINE}", ok=(0, 128)).stdout.split()
    return [name for name in found if re.fullmatch(LINE + r"\d+", name)]


def forget(key):
    """Drops a merged or canceled ticket's branch, so a ticket opened again starts from main."""
    for ref in (f"refs/heads/{branch(key)}", f"refs/remotes/origin/{branch(key)}"):
        in_repo("update-ref", "-d", ref)


# ---- disk and crashes
def size(path):
    total = 0
    for where, dirs, files in os.walk(path):
        for name in (*dirs, *files):
            try:
                total += os.lstat(os.path.join(where, name)).st_blocks * 512
            except OSError:
                pass  # a build may delete files while they are counted
    return total


def numbered():
    here = lanes_here()
    found = (re.fullmatch(r"lane-(\d+)", p.name) for p in here.iterdir()) if here.is_dir() else ()
    return sorted(int(m[1]) for m in found if m)


def downloads(n):
    """What the agents of this lane downloaded, when their home is new each time."""
    return settings.lanes_home() / ".env" / f"cache-{n}"


def sizes():
    """{lane number: bytes on disk}."""
    return {n: size(folder(n)) + size(downloads(n)) for n in numbered()}


def clean_up():
    """Removes the lane folders nobody holds, build output and all. Returns the bytes freed."""
    freed = 0
    with held() as record:
        for n in numbered():
            if str(n) not in record:
                freed += size(folder(n)) + size(downloads(n))
                put_away(folder(n))
                remove(downloads(n))
        with suppress(OSError):
            lanes_here().rmdir()  # only when it is empty
    return freed


def leave():
    """Removes this project's lanes, before another one is worked on. Its copy, with the work of every issue, stays for when
    the owner comes back to it."""
    if not settings.lanes_away():
        clean_up()
        remove(lanes_here())
        for kept in (settings.lanes_home() / ".env").glob("cache-*"):  # the tests of main and of the merge line have one too, and hold no lane
            remove(kept)
    name = settings.named(settings.load().repo)
    for left in (name, name + OUT_OF_SEARCH):  # from before they moved to another disk
        remove(settings.startup_lanes() / left)


def adopt():
    """Once, for files from before each project had a folder of its own: its lanes move, and where its issues stand is
    copied. From the old copy, which may hold another project too, come only the branches of those issues."""
    old, new = settings.home(), settings.project()
    if (new / "lanes.json").exists() or memory.copies(new) or not (old / "lanes.json").exists() or settings.lanes_away():
        return  # with a copy there it was done long ago, and the list is only lost
    settings.lanes_kept()
    lanes_here().mkdir(exist_ok=True)
    for lane in settings.lanes_home().glob("lane-*"):
        lane.rename(lanes_here() / lane.name)
    fresh = new.with_name(new.name + ".new")
    remove(fresh)
    run_git(["init", "-q", "--bare", str(fresh / "repo.git")])
    for ref in (f"refs/heads/{branch(key)}" for key in json.loads((old / "lanes.json").read_text())):
        run_git(["-C", str(fresh / "repo.git"), "fetch", "-q", "--no-tags", "--", str(old / "repo.git"), f"{ref}:{ref}"], ok=(0, 128))
    for name in ("lanes.json", "held.json", "belt.json", "filed.json"):
        if (old / name).exists():
            shutil.copy2(old / name, fresh / name)
    if (old / "answers").is_dir():
        shutil.copytree(old / "answers", fresh / "answers")
    new.mkdir(exist_ok=True, mode=0o700)  # the history may be there, from a start with the lanes' disk away
    for one in sorted(fresh.iterdir(), key=lambda one: one.name == "lanes.json"):  # that one last, so a start that is cut off does it again
        remove(new / one.name)
        one.rename(new / one.name)
    remove(fresh)


def recover(keys, main):
    """After a crash. keys: the tickets that still have a record. Any other lane's work is saved and the lane freed."""
    if settings.lanes_away():
        return  # their work is on that disk, so they stay held
    for half in ("lane-*.new", "lane-*.old"):
        for leftover in lanes_here().glob(half):
            remove(leftover)
    for key in set(holders().values()) - set(keys):
        try:
            save(key, main)
        except LaneError:
            continue  # it stays held, so nothing cleans away work that could not be saved
        give(key)
