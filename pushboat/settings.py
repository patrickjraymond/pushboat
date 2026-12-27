"""What the owner chose, where Pushboat keeps its files, and the project's own rules in .pushboat."""
from __future__ import annotations

import fcntl
import json
import os
import re
from contextlib import suppress
from dataclasses import asdict, dataclass, field, fields
from fnmatch import fnmatchcase
from pathlib import Path

from pushboat import NAME, RULES, owners
from pushboat.guard import under

TOOLS = ("~/.local/bin", "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin")


def home():
    """Settings, state, history, the step record, transcripts and the hold file."""
    return Path(os.environ.get("PUSHBOAT_HOME") or Path.home() / "Library/Application Support" / NAME)


def named(repo):
    """The name of a repository's own folders. An owner on GitHub has no underscore in the name, so no two are alike."""
    return repo.replace("/", "__") or "no-project"


def project():
    """Pushboat's copy of the repository, and where each of its issues stands. By the repository's name, so nothing of one
    project is ever found while another is worked on. Read from the file each time, as `lanes_home` is."""
    return home() / "projects" / named(load().repo)


VOLUMES = Path("/Volumes")
LANES_NAME = f"{NAME.lower()}-lanes"


def startup_lanes():
    """Never under Desktop, Documents or Downloads: macOS can hold those shut for a background job."""
    return Path(os.environ.get("PUSHBOAT_LANES") or Path.home() / LANES_NAME)


def lanes_home():
    """Read from the file each time, so the command line and every part of the program find the same place."""
    chosen = load().lanes_folder
    return Path(chosen) if chosen else startup_lanes()


def lanes_kept():
    """The lanes folder, made if need be, with every other account of this Mac kept out. A disk that ignores who owns a
    file cannot do that, and says nothing or refuses."""
    folder = lanes_home()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with suppress(OSError):
        folder.chmod(0o700)
    return folder


def lanes_disk():
    """The name of the disk chosen for the lanes, "" for the startup disk."""
    chosen = load().lanes_folder
    return Path(chosen).parent.name if chosen else ""


def mounted(disk):
    return os.path.ismount(disk)


def lanes_away():
    """Whether the chosen disk is not connected. Then nothing may be made there: a folder of the same name would sit on
    the startup disk and pass for it."""
    chosen = load().lanes_folder
    return bool(chosen) and not (lanes_folder_form(chosen) and mounted(Path(chosen).parent))


def lanes_folder_form(folder):
    """Whether this is the one folder for lanes at the top of a disk."""
    path = Path(folder)
    return path.name == LANES_NAME and path.parent.parent == VOLUMES and path.parent.name != ".."


def default_roles():
    return {"writer": {"agent": "claude", "model": "sonnet"}, "reviewer": {"agent": "claude", "model": "opus"},
            "investigation": {"agent": "claude", "model": "opus"}, "planning": {"agent": "claude", "model": "opus"}}


def default_writers():
    """Which model writes which ticket: the first row that matches wins. The writer's own model is the last row.
    `when` is `label:<name>`, `points>=<n>`, `after:check` or `after:review`, joined by `+` when all must hold."""
    return [{"when": "label:opus", "model": "opus"}, {"when": "label:sonnet", "model": "sonnet"}, {"when": "points>=3", "model": "opus"},
            {"when": "after:review", "model": "opus"}, {"when": "after:check", "model": "opus"}]


CHOICES = {"tracker": ("github", "linear"), "account": ("", "own", "separate"), "merge": ("ask", "protected", "auto"),
           "sandbox": ("off", "light", "hidden"), "color": ("green", "blue"), "look": ("light", "dark", "auto"),
           "text_size": ("small", "standard", "large", "xlarge"),
           "limit_minutes": (60, 90, 120), "goal_minutes": (0, 30, 45, 60, 90),
           "keep_days": (7, 30, 90)}
KITS = ("apple", "watch")  # named extras for the sandbox, each with its rules in sandbox.py
RANGES = {"lanes": (1, 8), "checks": (1, 4), "lanes_enough": (0, 8)}


@dataclass
class Settings:
    repo: str = ""
    main: str = "main"
    public: bool = False
    became_public: bool = False  # it was private when it was chosen, and the owner was not told yet
    account: str = ""
    # tickets
    tracker: str = "github"
    linear: dict = field(default_factory=dict)  # team key and the names of its states
    linear_label: str = ""  # only Linear tickets with this label are seen. "" is every ticket
    strict: bool = False
    hold_labels: list = field(default_factory=lambda: ["needs-you"])
    # lanes and merging
    lanes_folder: str = ""  # <disk>/pushboat-lanes for a disk other than the startup disk
    lanes: int = 2
    checks: int = 2
    lanes_enough: int = 0  # the number of lanes at which the owner turned down one more
    limit_minutes: int = 90
    goal_minutes: int = 45
    line_up: bool = False
    merge: str = "ask"
    fix_rounds: int = 2
    night_hour: int = 3  # from when the tests of `Every night:` run on main
    day_hour: int = 18  # when one notice says what the day brought. -1 for none
    file_faults: bool = True  # a proven fault that blocks nothing becomes an issue in the backlog
    ask_labels: list = field(default_factory=lambda: ["ask-me"])  # an issue with one of these asks before it merges, at every setting
    handoff_tokens: int = 215_000
    handoffs: int = 3
    check_minutes: int = 120
    disk_floor_gb: int = 15
    keep_days: int = 30  # how long the full record of a run stays
    # agents
    roles: dict = field(default_factory=default_roles)
    writers: list = field(default_factory=default_writers)
    reviewers: list = field(default_factory=list)  # rows in the same form for the reviewer's model
    # what agents and checks are kept from. A file from before this has no such line and stays "off"
    sandbox: str = "off"  # "light" closes the page and the sign-ins, "hidden" also every file that work does not need
    also_read: list = field(default_factory=list)  # folders that "hidden" leaves open, to read only
    kits: list = field(default_factory=list)  # of KITS
    sandbox_chosen: bool = False  # the owner knows of the levels, so the page does not offer them again
    closed_again: bool = False  # Pushboat went back to "hidden" by itself, and the owner was not told yet
    # this Mac
    color: str = "green"
    look: str = "auto"
    text_size: str = "small"
    merged_seen: float = 0.0  # when the owner last opened the list of what merged, on any device
    merged_cleared: float = 0.0  # and when they last emptied it. History keeps every merge
    awake: bool = False
    notify: bool = True
    updates: bool = True  # one look each day at the number of the newest version. Nothing is installed
    mention: bool = True  # a question about a change is also a comment on its pull request that names the owner, which reaches their phone
    port: int = 4870
    phone: bool = False
    phone_login: str = ""
    # GitHub, as the agents
    app: dict = field(default_factory=dict)  # id, slug and installation of the App. Its key is a file of its own
    token_command: str = ""  # prints a GitHub token instead of the App
    # a release the project builds itself
    release_workflow: str = ""
    release_file: str = ""
    started: bool = False  # setup was finished once

    @property
    def merge_minutes(self):
        """The time limit once a pull request is open."""
        return self.limit_minutes + 60

    def change(self, **new):
        """These settings with `new` in them. Raises ValueError, in words for the page, on a value it cannot hold."""
        known = {f.name: f for f in fields(self)}
        for name, value in new.items():
            if name not in known:
                raise ValueError(f"There is no setting called {name}.")
            if type(value) is not type(getattr(self, name)):
                raise ValueError(f"{name} cannot be {value!r}.")
            if name in CHOICES and value not in CHOICES[name]:
                raise ValueError(f"{name} cannot be {value!r}.")
            if name in RANGES and not RANGES[name][0] <= value <= RANGES[name][1]:
                raise ValueError(f"{name} goes from {RANGES[name][0]} to {RANGES[name][1]}.")
        if new.get("repo") and not re.fullmatch(r"[\w.-]+/[\w.-]+", new["repo"]):
            raise ValueError("A repository is written as owner/name.")
        if new.get("lanes_folder") and not lanes_folder_form(new["lanes_folder"]):
            raise ValueError("The lanes go on a disk from the list.")
        for folder in new.get("also_read", ()):
            if not isinstance(folder, str) or not os.path.isabs(os.path.expanduser(folder)):
                raise ValueError("A folder is written in full, like ~/tools or /opt/tools.")
            if wide(folder):
                raise ValueError("The home folder, or one that holds it, is never opened to an agent. Name a folder inside it.")
        for kit in new.get("kits", ()):
            if kit not in KITS:
                raise ValueError(f"There is no kit called {kit}.")
        merged = Settings(**{**asdict(self), **new})
        if merged.public and merged.merge == "auto":
            raise ValueError("On a public repository every merge that changes protected files asks you.")
        return merged

    def start_closed(self):
        """What a project starts with: files hidden and no other folder open. For another project than before, and for one
        that became public. The page says so when that closes anything."""
        opened = self.sandbox != "hidden" or bool(self.also_read)
        return {"sandbox": "hidden", "also_read": [], "sandbox_chosen": True, "closed_again": opened}

    def role(self, name):
        return self.roles.get(name) or default_roles()[name]

    def wrong_rows(self):
        """The rows for models that say nothing this program can read, in words. Such a row never matches, and nobody would know."""
        found = []
        for name, rows in (("writers", self.writers), ("reviewers", self.reviewers)):
            for n, row in enumerate(rows, 1):
                parts = [c.strip() for c in str(row.get("when", "")).split("+")] if isinstance(row, dict) else [""]
                if not isinstance(row, dict) or not row.get("model") or not all(re.fullmatch(r"label:.+|points>=\d+(\.\d+)?|after:(check|review)", c) for c in parts):
                    found.append(f"Row {n} of {name} in settings.json cannot be read")
        return found

    def reviewer_for(self, ticket):
        return self.by_rows(self.reviewers, ticket) or self.role("reviewer")["model"]

    def writer_for(self, ticket, after=""):
        """The model that writes this ticket. after: "check" or "review" when that is what sent its change back."""
        return self.by_rows(self.writers, ticket, after) or self.role("writer")["model"]

    @staticmethod
    def by_rows(rows, ticket, after=""):
        """The model of the first row whose conditions hold, or None."""
        def holds(condition):
            kind, _, value = condition.partition(":")
            if condition.startswith("points>="):
                return ticket.points >= float(condition.removeprefix("points>="))
            return value in ticket.labels if kind == "label" else kind == "after" and value == after
        return next((row["model"] for row in rows if all(holds(c.strip()) for c in row["when"].split("+"))), None)


def wide(folder):
    """Whether this is the home folder or one that holds it."""
    return under(Path.home(), [folder])


def tool_path():
    """The folders of this PATH, then the usual ones: a tool installed after setup is found too."""
    mine = [p for p in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(p)]
    return os.pathsep.join(dict.fromkeys([*mine, *map(os.path.expanduser, TOOLS)]))


def load():
    path = home() / "settings.json"
    if not path.exists():
        return Settings(sandbox="hidden", sandbox_chosen=True)  # a new install
    known = {f.name for f in fields(Settings)}
    return Settings(**{k: v for k, v in json.loads(path.read_text()).items() if k in known})


def save(settings):
    write_kept(home() / "settings.json", json.dumps(asdict(settings), indent=2) + "\n")


def another():
    """Whether another process is the program that works on these files. It holds their lock (`only_one` in program.py)."""
    try:
        with open(home() / "program.lock") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return lock.read().strip() != str(os.getpid())
    except FileNotFoundError:
        pass
    return False


def write_kept(path, text):
    """What the program that runs believes at its next start: the settings, and where each issue stands. While it runs, no
    other process may write them."""
    if home().resolve() in Path(path).resolve().parents and another():  # the demo writes a belt of its own, elsewhere
        raise RuntimeError(f"{NAME} is running and keeps {path.name}. Nothing else may write it.")
    write_private(path, text)


def write_private(path, text):
    """Written whole or not at all, and readable by this Mac account only."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fresh = path.with_name(path.name + ".new")
    with open(os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())  # else a power cut can leave the new name on an empty file
    os.replace(fresh, path)


# ---- the project's own rules
RULE_FILES = {"never.txt": "What no agent may run", "check.md": "The check", "rules.md": "What agents must and must not do", "method.md": "How a writer works",
              "review.md": "What gets reviewed", "protected.txt": "Always ask before merging"}
# These ask before a merge at every setting, "Do not ask me" too. FIXED is what every later change is judged by.
FIXED = (f"{RULES}/**", ".github/**", "**/CODEOWNERS")
# What signs an app or gives it rights.
RIGHTS = ("**/*.xcconfig", "**/*.entitlements", "**/*Info.plist", "**/*.xcprivacy", "**/ExportOptions.plist", "**/*.mobileprovision",
          "**/*.provisionprofile", "**/*.p8", "**/*.p12", "**/*.keystore", "**/*.jks", "**/AndroidManifest.xml", "**/appcast.xml",
          "**/fastlane/Matchfile", "**/fastlane/Appfile")
# What runs at the next build, outside every sandbox. A project with a list of its own in CODEOWNERS says there which of these ask.
SCRIPTS = ("scripts/**", "**/*.sh", "**/Makefile", "**/Dockerfile*", "**/build.gradle*", "**/ci_scripts/**", "**/fastlane/**")
# Ordinary work changes these too, so they ask only when a changed line holds a script, a package, a right or signing.
XCODE = re.compile(r"shellScript|shellPath|PBXShellScript|PBXBuildRule|PBXLegacyTarget|buildToolPath|\bscript = |scriptText"
                   r"|ExecutionAction|SwiftPackage|repositoryURL|CODE_SIGN|PROVISIONING_PROFILE|DEVELOPMENT_TEAM"
                   r"|INFOPLIST_KEY_(NS\w*UsageDescription|UIBackgroundModes)|ENABLE_(APP_SANDBOX|HARDENED_RUNTIME|\w*ACCESS\w*|\w+_CONNECTIONS)\b")
NPM_RUNS = re.compile(r'"(pre|post)?(install|prepare|build|pack|publish)(:[^"]*)?"\s*:')
# A changed line of a YAML file comes with the keys above it, so a line inside a script is known as one.
XCODEGEN = re.compile(r"(\w*((?<!de)(?<!sub)script|command|plugin|entitlement)\w*|toolPath|legacy|(pre|post)Actions|include|packages|carthage|framework|url"
                      r"|github|\w*UsageDescription|NSAppTransportSecurity|UIBackgroundModes|RequestsOpenAccess|SUPublicEDKey|com\.apple\.[\w.-]+"
                      r"|CODE_SIGN\w*|PROVISIONING\w*|DEVELOPMENT_?TEAM|ENABLE_(APP_SANDBOX|HARDENED_RUNTIME|\w*ACCESS\w*|\w+_CONNECTIONS))"
                      r"(\[[^\]]*\])?[\"']?\s*:", re.I)
INSIDE = {"**/*.xcodeproj/**": XCODE, "**/*.xcworkspace/**": XCODE, "**/package.json": NPM_RUNS, "**/project.yml": XCODEGEN}
# These ask unless the setting is "Do not ask me".
PROTECTED = (".gitlab-ci.yml", ".circleci/**", "**/.env*", "**/*.pem", "**/*.key", "**/*secret*",
             "**/.npmrc", "**/.yarnrc*", "**/pip.conf", "**/Brewfile", "**/Mintfile", ".gitmodules", "**/.gitattributes", "**/package.json", "**/package-lock.json", "**/yarn.lock", "**/pnpm-lock.yaml", "**/bun.lock*",
             "**/requirements*.txt", "**/pyproject.toml", "**/poetry.lock", "**/uv.lock", "**/Pipfile*", "**/Cargo.toml",
             "**/Cargo.lock", "**/go.mod", "**/go.sum", "**/Gemfile*", "**/Package.swift", "**/Package.resolved", "**/Podfile*",
             "**/pom.xml", "**/build.gradle*", "**/migrations/**")


@dataclass
class Rules:
    """What .pushboat says, or the general rules that ship where a file is missing."""
    check: str = ""  # the command that must pass before a merge
    quick: str = ""  # the faster one a writer runs while working
    nightly: tuple = ()  # commands that run on main every night
    no_check: tuple = ()  # files that need no check, and none that need no review
    no_review: tuple = ()
    before_lane: str = ""  # commands that get a lane ready for each run, and clean up after it
    after_lane: str = ""
    broken: str = ""  # words in its output that mean that this Mac was in trouble, and not that the change is wrong
    rules: str = ""
    method: str = ""
    review: str = ""
    reviews: str = "every change"  # or "none"
    never: tuple = ()  # words that no command of an agent may hold
    own: tuple = ()  # the project's lines in protected.txt, on top of the lists above
    excused: tuple = ()  # and its lines that start with !, which take a file off them
    owned: tuple = ()  # and its CODEOWNERS file, as owners.py reads it
    files: tuple = ()  # the rule files the project has
    unread: tuple = ()  # lines that name a rule and say nothing that could be read

    def asks(self, path, lines, every=False):
        """Whether a change to this file asks before a merge. lines() gives the lines it adds or takes out. every: also
        at "Do not ask me". The project's own lists ask at every setting."""
        def on(patterns):
            return any(matches(path, pattern) for pattern in patterns)
        if on(FIXED):
            return True
        if on(self.excused):
            return False
        if in_list(path, self.own) or on(RIGHTS + (() if self.owned else SCRIPTS)) or owners.owned(path, self.owned) or not every and on(PROTECTED):
            return True
        return any(matches(path, pattern) and held.search(lines()) for pattern, held in INSIDE.items())


def matches(path, pattern):
    """A pattern with ** crosses folders, and `**/x` also matches x at the top."""
    path, pattern = path.lower(), pattern.lower().removeprefix("./").lstrip("/")
    if pattern.endswith("/"):
        pattern += "**"
    return fnmatchcase(path, pattern) or pattern.startswith("**/") and fnmatchcase(path, pattern[3:])


CHECK_LINES = ("Before a merge", "While working", "Every night", "Broken when", "No check", "Before a lane", "After a lane")


WORD_LINES = ("No check", "No review", "Broken when")


def line_of(label):
    """The pattern of a line `Label: value`, also in a list or in bold."""
    return (rf"^(?P<lead>[ \t]*(?:[-*+][ \t]+)?(?P<bold>\*\*)?){label}[ \t]*(?:\*\*)?[ \t]*:(?(bold)(?:\*\*)?)[ \t]*(?P<said>.*)$")


def values(text, label):
    """What the lines `Label: value` of a rule file say, also in a list, in bold, or with the command in a block below. A command between
    backticks ends there, whatever stands behind it, and several of them are several commands."""
    found = []
    for m in re.finditer(line_of(label), text, re.M | re.I):
        said = m["said"].strip()
        if not said and (block := re.match(r"\s*```[^\n]*\n(.*?)\n[ \t]*```", text[m.end():], re.S)):
            said = " && ".join(line.strip() for line in block[1].splitlines() if line.strip() and not line.strip().startswith("#"))
        elif not said and (below := re.match(r"\s*(`[^`\n]+`)", text[m.end():])):
            said = below[1]
        found += re.findall(r"`([^`]+)`", said) if said.startswith("`") and label not in WORD_LINES else [said if label in WORD_LINES else said.strip(" `")]
    return found


def in_list(path, patterns):
    """Whether one of the patterns names this file, or a folder that it is in."""
    return any(matches(path, p) or "*" not in p and matches(path, f"{p.rstrip('/')}/**") for p in patterns)


def entries(text):
    """The lines of a list in a rule file: with no dash, backticks or remark, and no line that is only a remark."""
    lines = (re.sub(r"\s+#.*$", "", line).strip() for line in (text or "").splitlines() if not line.lstrip().startswith("#"))
    return [found for line in lines if (found := re.sub(r"^[-*+]\s+", "", line).strip(" `"))]


def read_rules(read, default):
    """The project's rules. read(path) gives the text of a file on the main branch, or None; default(name) gives the
    general text that ships. They are read from the main branch, never from a lane, so no change can loosen the rule it
    is judged by."""
    found = {name: read(f"{RULES}/{name}") for name in RULE_FILES}
    found = {name: text and re.sub(r"<!--.*?-->", "", text, flags=re.S) for name, text in found.items()}
    check = found["check.md"] or ""

    def line(label):
        return next(filter(None, values(check, label)), "")
    def words(text, label):
        return tuple(filter(None, (one.strip("` ") for said in values(text, label) for one in re.split(r"\s*,\s*|\s+and\s+|\s+", said))))
    def together(label):
        return " && ".join(filter(None, values(check, label)))
    review = found["review.md"] or default("review.md")
    own = entries(found["protected.txt"])
    return Rules(check=together("Before a merge"), quick=together("While working"), broken=line("Broken when"),
                 nightly=tuple(filter(None, values(check, "Every night"))),
                 no_check=words(check, "No check"), no_review=words(review, "No review"), before_lane=together("Before a lane"), after_lane=together("After a lane"),
                 rules=found["rules.md"] or "",
                 method=found["method.md"] or default("method.md"), review=review,
                 reviews="none" if re.search(r"^Reviews?:\s*none\b", review, re.M | re.I) else "every change",
                 never=tuple(filter(None, (one.strip("*") for one in entries(found["never.txt"])))), own=tuple(p for p in own if not p.startswith("!")),
                 excused=tuple(p[1:].strip() for p in own if p.startswith("!")),
                 owned=owners.lines(next(filter(None, map(read, owners.PLACES)), "")),
                 files=tuple(name for name, text in found.items() if text is not None),
                 unread=tuple(f"{name}: {label}" for name, text, labels in (("check.md", check, CHECK_LINES), ("review.md", review, ("No review",)))
                              for label in labels if "" in values(text, label)))
