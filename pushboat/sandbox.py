"""What a run may touch, kept by macOS itself. Whatever a run starts is held by the same rules, and nothing inside can
take them off.

The rules start closed and open what work needs, so what nobody thought of stays shut. At "light" they start open and
close what is Pushboat's own: that stops a run that wanders, not one that means to get out. Where two rules meet, the
later one holds. The language is Apple's and comes with no promise, so the tests try the ways out for real."""
from __future__ import annotations

import ctypes
import functools
import hashlib
import os
import shutil
import signal
import subprocess
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, NamedTuple

from pushboat import COMMAND, settings
from pushboat.guard import SECRETS
from pushboat.settings import wide

TOOL = "/usr/bin/sandbox-exec"
XCODE_LINK = "/private/var/db/xcode_select_link"
# What every Mac has, and where tools are installed for all of it. Git and xcodebuild look for Xcode's license.
SYSTEM = ("/usr", "/bin", "/sbin", "/System", "/private/etc", "/private/var/select", "/opt/homebrew", "/nix",
          "/Library/Developer/CommandLineTools", "/Library/Frameworks", "/Library/Java", "/Library/Perl", "/Library/Ruby",
          XCODE_LINK, "/Library/Preferences/com.apple.dt.Xcode.plist")
# In there, and not a tool: Homebrew's databases, and the whole disk under its other name.
NOT_TOOLS = ("/opt/homebrew/var", "/usr/local/var", "/System/Volumes/Data")
DARWIN_USER_DIRS = (65537, 65538)  # confstr's numbers for the temporary and the cache folder
READ = "file-read* file-map-executable file-test-existence"

CLOSED = """(version 1)
(deny default)
(import "system.sb")
(deny mach-lookup (xpc-service-name-prefix ""))  ; macOS would start a service the run wrote itself, outside
(allow process-fork process-exec)
(deny process-info*)  ; with the sysctl line this hides the other programs and the words they were started with
(allow signal process-info* (target same-sandbox))
(deny sysctl-read (sysctl-name-prefix "kern.proc"))
(allow file-read* file-test-existence (literal "/dev/stdin") (literal "/dev/stdout") (literal "/dev/stderr"))  ; links
(allow ipc-posix-sem ipc-posix-shm (ipc-posix-name-prefix "/mp-") (ipc-posix-name-prefix "/psm_"))  ; Python's workers
"""
NETWORK = """(system-network)
(allow network-outbound (remote ip) (literal "/private/var/run/mDNSResponder"))
(allow network-bind network-inbound (local ip))
(allow mach-lookup (global-name "com.apple.TrustEvaluationAgent" "com.apple.SystemConfiguration.DNSConfiguration"))
(allow system-info (info-type "net.link.addr"))
"""
OPEN = """(version 1)
(allow default)
(deny mach-lookup (global-name "com.apple.SecurityServer" "com.apple.securityd.xpc"))  ; the Keychain
"""


class NoSandbox(Exception):
    """macOS starts no sandbox here, so nothing may run. The message is for the owner."""


@dataclass(frozen=True)
class Box:
    """One run, or one piece of Pushboat's own work on a lane."""
    lane: Path
    name: str = "own-work"  # from `name_of`: `inside` knows its processes by it
    level: str = "hidden"
    own: Path | None = None  # the run's folder, with a new `home` and `tmp` in it
    path: str = ""  # the PATH it gets
    also_read: tuple = ()  # the owner's choice, which opens nothing of Pushboat's own
    files: tuple = ()  # Pushboat's files that it must read
    writes: tuple = ()  # and those it must write
    kits: tuple = ()
    port: int = 0  # the page's, closed on every address. 0: no network at all


# ---- what is open
def developer():
    """The folder of Apple's developer tools in use, Xcode's or the smaller set."""
    try:
        return os.readlink(XCODE_LINK)
    except OSError:
        return "/Applications/Xcode.app/Contents/Developer"


def direct(path):
    """PATH with Apple's own git before the stand-in in /usr/bin. That one looks the real one up at each call, and with
    its notes about that closed to it, takes seconds and complains."""
    return os.pathsep.join(f"{developer()}/usr/bin:{folder}" if folder == "/usr/bin" else folder
                           for folder in path.split(os.pathsep))


def whole(program):
    """A program, or a folder of them, and beside a `bin` the places where Node, Python and MacPorts keep the rest."""
    real = os.path.realpath(program)
    top, name = os.path.split(real if os.path.isdir(real) else os.path.dirname(real))
    return [program, *(os.path.join(top, part) for part in ("lib", "libexec", "pyvenv.cfg") if name == "bin" and not wide(top))]


def account_folders():
    """The account's own for temporary files and for caches. Every app shares them."""
    return [os.path.realpath(os.confstr(place)) for place in DARWIN_USER_DIRS]


def notes():
    """What xcrun and xcodebuild wrote down about where tools are. Without them `cc` takes ten seconds. To read only: the
    owner's own tools believe them."""
    temporary, caches = account_folders()
    return [f"{temporary}/xcrun_db", f"{caches}/com.apple.DeveloperTools"]


def tools(path):
    """The folders on PATH, and the files that the links in them lead to."""
    found = []
    for folder in filter(os.path.isdir, filter(os.path.isabs, path.split(os.pathsep))):
        found += whole(folder)
        for file in (os.path.realpath(entry.path) for entry in os.scandir(folder) if entry.is_symlink()):
            found += whole(file) if os.path.isfile(file) else []
    return found


# ---- the rules
def each(kind, paths):
    return " ".join('({} "{}")'.format(kind, str(p).replace("\\", "\\\\").replace('"', '\\"')) for p in paths)


def let(what, paths):
    """Allows `what` in these. The folders above them can be passed through and not listed."""
    return (f"(allow {what} {each('subpath', paths)})\n"
            f"(allow file-read-metadata file-test-existence {each('path-ancestors', paths)})\n") if paths else ""


def readable(paths):
    """Each file or folder, and where it leads when it is a link. Never the home folder or one that holds it."""
    paths = (form(os.path.expanduser(p)) for p in paths for form in (os.path.abspath, os.path.realpath))
    return let(READ, [p for p in dict.fromkeys(paths) if not wide(p)])


def by_name(path):
    """What a run may write is opened by its own name. So a link that a run put in its place opens nothing."""
    folder, name = os.path.split(path)
    return os.path.join(os.path.realpath(folder), name)


def rules(box):
    lane = by_name(box.lane)
    mine = [lane, *(os.path.realpath(box.own / name) for name in ("home", "tmp") if box.own)]
    # Pushboat's own files, and the sign-ins
    kept = [os.path.realpath(os.path.expanduser(p)) for p in (settings.home(), *SECRETS)]
    if box.level == "light":
        text = OPEN
    else:
        kept.append(os.path.realpath(settings.lanes_home()))
        system = (*SYSTEM, developer().partition("/Contents/")[0])  # all of Xcode: its tools load parts from beside that folder
        more = [p for p in tools(box.path) if not p.startswith(tuple(f"{top}/" for top in system))]
        text = CLOSED + (NETWORK if box.port else "") + readable([*system, *notes(), *more, *box.also_read])
        # where a plain `mktemp` goes, whatever it is told. The names are random, and the folder cannot be listed
        text += f"(allow {READ} file-write* {each('prefix', [f'{account_folders()[0]}/tmp.'])})\n"
        # `diff <(a) <(b)` copies what it cannot read twice to this name, and removes it at once
        text += ('(allow file-read-metadata (subpath "/dev/fd") (literal "/private/tmp"))\n'
                 '(allow file-write-create file-write-unlink (require-all (prefix "/private/tmp/diff.") (vnode-type REGULAR-FILE)))\n')
        # where pnpm locks its store, whatever it is told. No link, which could lead the owner's own pnpm elsewhere
        locks = each("subpath", [f"/private/tmp/pnpm-store-operation-locks-{os.getuid()}"])
        text += (f"(allow file-read* file-write-create file-write-data file-write-mode {locks})\n"
                 f"(deny file-write-create (require-all {locks} (vnode-type SYMLINK)))\n")
        text += f"(deny file-read-data {each('subpath', NOT_TOOLS)})\n" + "".join(KITS[kit].rules(box) for kit in box.kits)
    text += f"(deny file-read* file-write* {each('subpath', kept)})\n"
    text += readable(box.files) + let(f"{READ} file-write*", [*mine, *map(by_name, box.writes)])
    # nor can they be moved to an open place with the folder above them, or a link be put where the lane stood
    text += f"(deny file-write-unlink {each('path-ancestors', kept)} {each('literal', [lane])})\n"
    if box.port:
        text += f"(allow network-bind network-inbound network-outbound {each('subpath', mine)})\n"  # sockets that are files
        text += f'(deny network-outbound (remote tcp "*:{box.port}"))\n'
    yes, no = marks(box.name)
    return text + f'(allow mach-lookup (global-name "{yes}"))\n(deny mach-lookup (global-name "{no}"))\n'


@functools.cache  # which keeps an answer and no exception, so a Mac that refused is asked again
def ready():
    """Raises NoSandbox when macOS cannot start one."""
    try:
        done = subprocess.run([TOOL, "-p", rules(Box(Path("/private/var/empty/lane"))), "/usr/bin/true"], capture_output=True,
                              text=True, errors="replace", timeout=60, stdin=subprocess.DEVNULL)
        said = "" if done.returncode == 0 else done.stderr.strip()[-300:] or f"it ended with code {done.returncode}"
    except (OSError, subprocess.TimeoutExpired) as e:
        said = str(e)[-300:]
    if said:
        raise NoSandbox(f"macOS did not start a sandbox, and nothing runs without one. It said: {said}")


def problem():
    """Why nothing can run here, in words for the page, or ""."""
    try:
        ready()
    except NoSandbox as e:
        return str(e)
    return ""


def line(box, command):
    """The command line that runs `command` in the box. Raises NoSandbox."""
    ready()
    return [TOOL, "-p", rules(box), *map(str, command)]


# ---- the run's own folders
def remove(path):
    """Removes a file, a folder or a link, never what a link leads to."""
    if path.is_symlink() or not path.is_dir():
        return path.unlink(missing_ok=True)
    try:
        shutil.rmtree(path)
    except PermissionError:  # Go makes what it downloads read-only
        for command in (("/usr/bin/chflags", "-R", "nouchg"), ("/bin/chmod", "-R", "u+rwx")):
            subprocess.run([*command, str(path)], capture_output=True)
        shutil.rmtree(path)


def settle(box):
    """Makes the box's folders new, and returns what the run must be told of them."""
    if not box.own:
        return {}
    remove(box.own)
    home, tmp = box.own / "home", box.own / "tmp"
    for folder in (home, tmp):
        folder.mkdir(parents=True, mode=0o700)
    found = {"PATH": direct(box.path), "HOME": str(home), "TMPDIR": f"{tmp}/", "TMPPREFIX": f"{tmp}/zsh",
             "CLAUDE_CODE_TMPDIR": f"{tmp}/"}  # it takes /tmp on a Mac, whatever TMPDIR says
    for kit in box.kits:
        found |= KITS[kit].settle(box)
    return found


# ---- who is inside
def name_of(path):
    """One name for each run, by its transcript, or lane, by its folder. The same after a restart."""
    return hashlib.sha256(str(path).encode()).hexdigest()[:12]


def marks(name):
    """Two services that do not exist. A run's rules allow it the first and refuse it the second, and no other program's
    rules tell those two apart."""
    return f"{COMMAND}.run.{name}", f"{COMMAND}.not.{name}"


def may_look_up(pid, service):
    check = ctypes.CDLL(None).sandbox_check
    check.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int)  # what follows is passed as C passes a varying list
    by_name, unlogged = 2, 0x40000000
    return check(pid, b"mach-lookup", by_name | unlogged, ctypes.c_char_p(service.encode())) == 0


def inside(name):
    """The processes in the box of this name, wherever they moved and whoever their parent is now."""
    listed = subprocess.run(["/bin/ps", "-axo", "pid="], capture_output=True, text=True).stdout.split()
    yes, no = marks(name)
    return {pid for pid in map(int, listed) if may_look_up(pid, yes) and not may_look_up(pid, no)}


def end(name):
    """Kills everything in the box of this name."""
    for pid in inside(name):
        with suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)


# ---- kits: named extras, off until a project needs one
class Kit(NamedTuple):
    rules: Callable  # more rules for a box
    settle: Callable = lambda box: {}  # makes ready what it opened, and returns what the run must be told


def apple_folders(box):
    """A part of each for the lane, where its tools are sent. macOS makes these and lets nobody remove them, so there is
    one for each lane and not one for each run."""
    return [Path(place) / f"{COMMAND}-{box.lane.name}" for place in account_folders()]


def apple_rules(box):
    return (readable(["/Library/Developer"]) + let(f"{READ} file-write*", apple_folders(box))
            # where Swift links, whatever it is told
            + f"(allow {READ} file-write* {each('prefix', [f'{account_folders()[0]}/TemporaryDirectory.'])})\n"
            + '(allow mach-lookup (global-name "com.apple.lsd.mapdb"))\n')  # the list of file types, to read


def apple_settle(box):
    for folder in apple_folders(box):
        for old in folder.iterdir() if folder.is_dir() and not folder.is_symlink() else ():  # a run can leave a link there, and this runs outside the box
            with suppress(OSError):  # one of them is macOS's too
                remove(old)
    built = str(box.own / "tmp/modules")
    return {"DIRHELPER_USER_DIR_SUFFIX": f"{COMMAND}-{box.lane.name}", "CFFIXED_USER_HOME": str(box.own / "home"),
            "SWIFTPM_MODULECACHE_OVERRIDE": built, "CLANG_MODULE_CACHE_PATH": built}


def watch_rules(box):
    # a name that `mktemp` made is no secret any more, and with the name another program's file could be read
    return (f"(deny {READ} file-write* {each('prefix', [f'{account_folders()[0]}/tmp.'])})\n"
            + '(allow mach-lookup (global-name "com.apple.FSEvents"))\n')


KITS = {"apple": Kit(apple_rules, apple_settle),
        "watch": Kit(watch_rules)}
