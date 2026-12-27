#!/usr/bin/env python3
"""PreToolUse hook that keeps an agent to its own folder. It is not a wall: it reads commands as a shell would split
them and lets through what it cannot read, so a program the agent writes and runs can still reach anything that the
sandbox leaves open, and with that off anything this Mac account can.

Usage: guard.py <lane folder> <lanes folder> <settings folder> [--never=<words>] [--whole=<command>] [folders the owner
opened to read], with Claude Code's hook input on stdin.

Exits 2, with the reason on stderr for the agent, when
  a read, search or reading command names a path outside the lane (temporary folders count as inside, and so do the
  folders that the owner opened, except for what is private in them, and the agent's own long output);
  Edit, Write, a redirect or a writing command changes a path outside the lane, or inside the lane's .git;
  any command names ssh keys, gh's settings, the Keychains, another lane or the program's own settings folder;
  a git command pushes or changes a remote;
  a command stops programs by name, publishes or deploys something, empties what all lanes share, or deletes at a place that
  cannot be read from the command;
  a command holds words that the project forbids (--never), or is the whole check that the program runs itself (--whole);
  or the hook's input cannot be read.
Exits 0 otherwise."""
import glob
import json
import os
import re
import shlex
import sys
from typing import NamedTuple

SCRATCH = ("/tmp", "/var/folders", "/dev")
SECRETS = ("~/.ssh", "~/.config/gh", "~/Library/Keychains", "~/.netrc")
PUNCTUATION = "();<>|&\n"
PREFIXES = ("sudo", "command", "time", "nice", "env", "then", "do", "else", "nohup", "exec", "xargs", "arch", "caffeinate", "!", "{")
SHELLS = ("sh", "bash", "zsh", "eval")
GREP_VALUES = ("-e", "-f", "-m", "-A", "-B", "-C", "-d", "-g", "-t", "-M", "--glob", "--type")
GIT_VALUES = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env")


DELETERS = ("rm", "rmdir", "unlink", "shred", "rimraf", "trash")
BY_NUMBER = "Keep the number of what you start (`cmd & pid=$!`) and stop that one (`kill \"$pid\"`)."
# Installed software, which holds nothing of the owner's: agents read the source of what a project uses.
TOOLS = ("/usr", "/opt", "/Library/Developer", "/Library/Frameworks", "/Library/Java", "/Applications", "/System/Library", "~/go/pkg/mod", "~/.cargo/registry",
         "~/.rustup/toolchains", "~/.nvm/versions", "~/.pyenv/versions", "~/.rbenv/versions", "~/.m2/repository", "~/.gradle/caches", "~/Library/Caches/ms-playwright")
VALUED = {"nice": ("-n",), "sudo": ("-u", "-g"), "timeout": ("-k", "-s"), "env": ("-u",), "xargs": ("-n", "-P", "-I", "-L")}  # wrappers whose option has a value
RUNNERS = {"npx": (), "bunx": (), "pnpx": (), "npm": ("exec",), "pnpm": ("exec", "dlx"), "yarn": ("exec", "dlx"), "bundle": ("exec",), "uv": ("run",), "poetry": ("run",),
           "pipx": ("run",), "python": ("-m",), "python3": ("-m",)}  # they run the program that comes next
# What leaves this Mac or replaces what people use: the first words of a command that are no options.
SHIPS = re.compile(r"(npm|yarn|pnpm|bun|cargo|poetry|flit|uv|vsce|ovsx|hatch|changeset|lerna) publish|yarn npm publish|(dart|flutter) pub publish|gem push|twine upload|pod trunk push"
                   r"|semantic-release|release-it|np$|goreleaser release|cargo release|dotnet nuget push|mvnw? (deploy|release:perform)|gradlew? publish(?!ToMavenLocal)\w*|docker (push|compose push|image push)"
                   r"|gh (release (create|upload|edit|delete)|pr (merge|close)|workflow run|repo (delete|edit)|secret)"
                   r"|fastlane (\S+ )?\w*(release|beta|deploy|upload|publish|submit|distribut|deliver|pilot|testflight|store)\w*|xcrun (altool|notarytool)|altool|notarytool|eas (submit|update)"
                   r"|vercel( deploy|$)|netlify deploy|wrangler (pages |versions )?(deploy|publish)|firebase deploy|fly(ctl)? deploy|heroku (?!local|help|logs|version)|eb deploy|(serverless|sls|cdk|sam) deploy"
                   r"|gcloud (run|app|functions) deploy|aws (s3 (sync|cp|mv|rm|rb)|cloudformation deploy)|az \S+ deploy|railway up|supabase (db push|functions deploy)"
                   r"|(terraform|tofu|terragrunt) (apply|destroy)|(ssh|scp|sftp|crontab)( |$)|diskutil (erase|partition)\w*|launchctl (bootout|bootstrap|kickstart|load|unload|remove)|security (find|dump|add|delete)\S*|(pulumi|cdk) (up|destroy)|kubectl (apply|create|delete|rollout|scale|patch|replace)|helm (install|upgrade|uninstall|rollback)|ansible-playbook"
                   r"|(npm|yarn|pnpm|bun) (run )?(deploy|publish|release)(:\S+)?$|(make|just|task|rake) (deploy|publish)$")
DRY = ("--dry-run", "--dryrun", "--check", "--syntax-check", "--list", "--help", "-h", "--version")  # it only says what it would do
SHARED = re.compile(r"(xcrun )?simctl (delete|erase|shutdown) (all|unavailable)|docker (system|volume|container|image|network|builder) prune")


class Lane(NamedTuple):
    folder: str
    lanes: str
    settings: str
    opened: tuple = ()
    never: tuple = ()
    whole: str = ""


def under(path, roots):
    real = os.path.realpath(path).lower()  # a Mac's disk does not tell ssh from SSH
    roots = (os.path.realpath(os.path.expanduser(r)).lower() for r in roots)
    return any(real == root or real.startswith(root.rstrip(os.sep) + os.sep) for root in roots)


def own(lane):
    """What the program gave this agent outside its lane: a temporary folder, what it downloads and, with its files hidden, a home."""
    home, number = os.path.expanduser("~"), os.environ.get("PUSHBOAT_LANE_NUMBER")
    return [*filter(None, (os.environ.get("TMPDIR"), os.environ.get("PUSHBOAT_TURN"))), *([os.path.join(lane.lanes, ".env", f"cache-{number}")] if number else []),
            *([home] if under(home, [os.path.join(lane.lanes, ".env")]) else [])]


def private(path, lane):
    """Another lane's, the program's own, or a place that holds sign-ins. Such a place can hold one that is this agent's own."""
    closed = [root for root in (*SECRETS, lane.lanes, lane.settings, f"/private/tmp/pushboat-{os.getuid()}") if under(path, [root])]
    return any(not any(under(path, [mine]) and under(mine, [root]) for mine in (lane.folder, *own(lane))) for root in closed)


def scratch(path, lane):
    """A temporary folder, where commands leave their output. Never a part of the home folder that lies in one."""
    return (under(path, own(lane)) or under(path, SCRATCH) and not under(path, ["~"])) and not private(path, lane)


def own_output(path, lane):
    """What a command of this lane's agent printed, when it was long: Claude Code keeps it in a folder that it names after the
    lane's, and tells the agent to read it there."""
    kept = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "projects",
                        re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(lane.folder)))
    return under(path, [kept]) and os.path.basename(os.path.dirname(os.path.realpath(path))) == "tool-results"


def read_reason(path, lane):
    if (under(path, [lane.folder]) or scratch(path, lane) or own_output(path, lane)
            or under(path, (*lane.opened, *TOOLS)) and not private(path, lane)):
        return None
    return f"{path} is outside your folder {lane.folder}. Read only inside it."


def write_reason(path, lane):
    if under(path, [lane.folder]):
        if under(path, [os.path.join(lane.folder, ".git")]):
            return f"{path} is inside .git. Change it only through git commands."
        return None
    if scratch(path, lane):
        return None
    return f"{path} is outside your folder {lane.folder}. Write only inside it."


def commands(command):
    """The command as a list of (words, files read with <, files written with >), one for each program in it.
    Raises ValueError on what shlex cannot split."""
    kept, ends = [], []
    for line in command.replace("\\\n", " ").split("\n"):
        if ends:
            if line.strip() == ends[0]:
                ends.pop(0)
            continue
        if line.lstrip().startswith("#"):
            continue
        ends += [m[2] for m in re.finditer(r"(?<!<)<<(?!<)-?\s*(['\"]?)(\w+)\1", line)]
        kept.append(line)
    lexer = shlex.shlex("\n".join(kept), posix=True, punctuation_chars=PUNCTUATION)
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    stages, words, inputs, outputs, pending = [], [], [], [], None
    for token in [*lexer, ";"]:
        if not token or not set(token) <= set(PUNCTUATION):
            if pending is None:
                words.append(token)
            elif pending == "<":
                inputs.append(token)
            elif ">" in pending and not (token.isdigit() or token == "-"):
                outputs.append(token)
            pending = None
        elif "<" in token or ">" in token:
            if words and words[-1].isdigit():
                words.pop()
            pending = token
        else:
            if words or inputs or outputs:
                stages.append((words, inputs, outputs))
            words, inputs, outputs, pending = [], [], [], None
    return stages


def program(words):
    """(program name, its arguments), past assignments, wrappers such as sudo or timeout, and what runs another program."""
    words = list(words)
    while words:
        name = os.path.basename(words[0])
        if re.match(r"\w+=", words[0]) or name in PREFIXES or words[0].startswith("-") or re.fullmatch(r"\$\{?PUSHBOAT_TURN\}?", words[0]):
            words.pop(0)
            while words and words[0] in VALUED.get(name, ()):
                words = words[2:]
        elif name == "timeout":
            words.pop(0)
            while words and words[0].startswith("-"):
                words = words[2 if words[0] in VALUED[name] else 1:]
            words = words[1:]  # the time
        elif name in RUNNERS and (not RUNNERS[name] or words[1:2] and words[1] in RUNNERS[name]):
            rest = words[2 if RUNNERS[name] else 1:]
            while rest and rest[0].startswith("-"):
                rest = rest[1:]
            if not rest:
                return name, words[1:]
            words = rest
        else:
            return name, words[1:]
    return "", []


def verbs(name, args):
    """The command without its options, as SHIPS reads it. What follows an option can be its value or the verb, so both are tried."""
    plain, either, after = [], [], False
    for a in args:
        if a.startswith(("-", "+")):
            after = a.startswith("-") and "=" not in a
            continue
        plain.append(a)
        if not after:
            either.append(a)
        after = False
    return {" ".join([name, *found]) for found in (plain, either)}


def split_args(args, value_flags=()):
    """(flags as (flag, value) pairs, operands)."""
    flags, operands, rest = [], [], list(args)
    while rest:
        a = rest.pop(0)
        if a == "--":
            operands += rest
            break
        if not a.startswith("-") or a == "-":
            operands.append(a)
        elif a in value_flags:
            flags.append((a, rest.pop(0) if rest else ""))
        elif a[:2] in value_flags:
            flags.append((a[:2], a[2:]))
        else:
            flags.append((a, ""))
    return flags, operands


def operands(args):
    return split_args(args)[1]


def pattern_reader(value_flags):
    """For commands whose first operand is a pattern or program, unless a flag gives it."""
    def files(args):
        flags, found = split_args(args, value_flags)
        return found if any(f in ("-e", "-f") for f, _ in flags) else found[1:]
    return files


def sed_parts(args):
    """(whether it edits in place, the files)."""
    flags, found = split_args(args, ("-e", "-f"))
    given = any(f in ("-e", "-f") for f, _ in flags)
    found = [a for a in found if a]  # a Mac's sed takes an empty word after -i
    return any(f.startswith(("-i", "--in-place")) for f, _ in flags), found if given else found[1:]


READERS = {
    **dict.fromkeys(("cat", "nl", "less", "more", "bat", "sort", "strings", "cut", "wc", "diff", "xxd", "od", "base64",
                     "source", "."), operands),
    **dict.fromkeys(("grep", "egrep", "fgrep", "rg"), pattern_reader(GREP_VALUES)),
    **dict.fromkeys(("head", "tail"), lambda args: split_args(args, ("-n", "-c"))[1]),
    "sed": lambda args: [] if sed_parts(args)[0] else sed_parts(args)[1],
    "awk": pattern_reader(("-F", "-v", "-f")),
    "jq": pattern_reader(("-f",)),
    **dict.fromkeys(("cp", "install", "rsync"), lambda args: operands(args)[:-1]),
}
WRITERS = {
    **dict.fromkeys(("cp", "ln", "install", "rsync"), lambda args: operands(args)[-1:]),
    **dict.fromkeys(("mv", "rm", "rmdir", "touch", "mkdir", "tee", "truncate", "unlink", "shred", "rimraf", "trash"), operands),
    **dict.fromkeys(("chmod", "chown"), lambda args: operands(args)[1:]),
    "sed": lambda args: sed_parts(args)[1] if sed_parts(args)[0] else [],
    "dd": lambda args: [a[3:] for a in args if a.startswith("of=")],
    "curl": lambda args: [v for f, v in split_args(args, ("-o", "--output"))[0] if f in ("-o", "--output")],
    "wget": lambda args: [v for f, v in split_args(args, ("-O",))[0] if f == "-O"],
}


def own_ports(text):
    """Whether every port in the text is one of this lane's."""
    first = int(os.environ.get("PUSHBOAT_PORT") or 0)
    found = [int(n) for n in re.findall(r"\b\d{4,5}\b", text)]
    return bool(first and found) and all(first <= n < first + 100 for n in found)


def kill_reason(name, args, through, before, after, looked):
    """before: the command whose output it gets. after: the command that comes next, which is the one in `kill $(...)`. looked: whether the line looked for programs by name."""
    if name in ("kill-port", "fkill"):
        return None if own_ports(" ".join(args)) else f"{name} stops whatever holds that port, also the owner's. {BY_NUMBER}"
    if name == "pkill" and "-P" in args:
        return None  # what one program of its own started
    if name in ("pkill", "killall"):
        return f"{name} stops every program with that name, the owner's and other agents' too. {BY_NUMBER}"
    if name != "kill" or through and before[0] == "lsof" and own_ports(" ".join(before[1])):
        return None
    whom = args[2:] if args[:1] in (["-s"], ["-n"]) else args[1:] if args[:1] and args[0].startswith("-") and args[0] != "--" else args
    whom = whom[1:] if whom[:1] == ["--"] else whom
    text = " ".join(args)
    given = args[-1:] == ["$"] and not (after[0] == "cat" or after[0] == "lsof" and own_ports(" ".join(after[1])))
    if "-1" in whom or through or "pgrep" in text or given or looked and "$" in " ".join(whom):
        return f"this kill stops programs that you did not name by number. {BY_NUMBER}"
    return None


def outward_reason(name, args, through):
    said = " ".join([name, *args])
    if not any(a.split("=")[0] in DRY for a in args) and (any(map(SHIPS.match, verbs(name, args))) or name == "vercel" and "--prod" in args
                                                          or name == "docker" and "--push" in args or name == "rsync" and any(re.match(r"[\w.@-]+:", a) for a in args)):
        return f"`{' '.join([name, *args[:2]])}` publishes, deploys or changes what is outside this project. That is the owner's to do."
    if SHARED.match(said) or name == "docker" and args[:1] and args[0] in ("rm", "kill", "stop", "rmi", "volume", "container", "image") and (through or args[-1:] == ["$"]):
        return "this empties what every lane and the owner share. Delete only what you made, by its name."
    return None


def delete_reason(name, args, through, before, lane, cwd, known, lost=False):
    """A delete whose place only the shell knows, or one that `find` makes outside the folder. before: the command whose output it gets.
    lost: whether the line went to a folder that cannot be read."""
    if through and name in DELETERS and not lost and (before[0] == "find" or before[0] == "git" and before[1][:1] == ["ls-files"]):
        return delete_reason("find", [*(before[1] if before[0] == "find" else []), "-delete"], False, before, lane, cwd, known)
    if name == "find":
        flags = [a for a in args if a in ("-delete", "-exec", "-execdir", "-ok")]
        starts = [a for a in args[:next((i for i, a in enumerate(args) if a.startswith(("-", "(", "!"))), len(args))]]
        deletes = "-delete" in flags or flags and any(os.path.basename(a) in DELETERS for a in args)
        if deletes and lost and not all(map(os.path.isabs, starts or ["."])):
            return "this line goes to a folder that cannot be read from it and then deletes. Write that folder out."
        for path in (p for word in (starts or ["."]) for p in expand(word, cwd, known)) if deletes else ():
            if why := write_reason(path, lane):
                return why
        return None
    if name not in DELETERS:
        return None
    if lost and any(not os.path.isabs(os.path.expanduser(word)) and "$" not in word for word in operands(args)):
        return "this line goes to a folder that cannot be read from it and then deletes. Write that folder out."
    if through:
        return "a delete that gets its paths from another command cannot be read here. Write the paths out, or use `find <folder> ... -delete` inside your folder."
    for word in operands(args):
        if not expand(word, cwd, known):
            return f"{word} cannot be read from this command, so nobody can tell what goes. Write the folder out."
    return None


def expand(word, cwd, known=()):
    """The paths a word names, or none when it holds something only the shell can work out. known: what the command itself set."""
    for name, value in dict(known).items():
        word = re.sub(rf"\$\{{{name}\}}|\${name}\b", lambda _: value, word)
    path = os.path.expandvars(os.path.expanduser(word))
    if "$" in path or "`" in path or path == "-" or not path:
        return []
    path = os.path.join(cwd, path)
    return glob.glob(path) or [path] if glob.has_magic(path) else [path]


def git_reason(args, lane, cwd):
    rest = list(args)
    while rest and rest[0].startswith("-"):
        flag = rest.pop(0)
        value = rest.pop(0) if flag in GIT_VALUES and rest else flag.partition("=")[2]
        if flag == "-C" or flag.startswith(("--git-dir", "--work-tree")):
            for path in expand(value, cwd):
                if why := read_reason(path, lane):
                    return why
    verb, rest = (rest[0], rest[1:]) if rest else ("", [])
    found = operands(rest)
    pushes = verb in ("push", "send-pack")
    remote = verb == "remote" and found[:1] and found[0] in ("add", "set-url", "remove", "rm", "rename", "set-head", "set-branches")
    reading = any(a.startswith(("--get", "--list", "-l")) for a in rest) or found[:1] in (["get"], ["list"])
    keys = [a for a in found if re.match(r"(remote|url)\.|core\.(hookspath|sshcommand|fsmonitor)$|credential\.", a, re.I)]
    config = verb == "config" and keys and not reading and (len(found) > 1 or "--unset" in rest or "--remove-section" in rest)
    if pushes or remote or config:
        return f"git {verb} is not yours to run here: the program pushes your commits itself. Commit and end with your report."
    return None


def only_words(name, args):
    """The arguments that are text and no paths: what a search looks for, a message, what is printed."""
    if name in ("grep", "egrep", "fgrep", "rg", "sed", "awk", "jq", "perl"):
        flags, found = split_args(args, ("-e", "-f", *GREP_VALUES))
        given = [value for flag, value in flags if flag == "-e"]
        return given or found[:1]
    if name in ("echo", "printf"):
        return list(args)
    if name == "ln" and any(a.startswith("-") and "s" in a for a in args):
        return [a for a in operands(args)[:1] if not os.path.isabs(a)]  # it is read from the folder of the link
    return [args[i + 1] for i, a in enumerate(args[:-1]) if name in ("git", "gh") and a in ("-m", "-am", "--message", "--body", "--title", "-b", "-t")]


BEFORE_IT = r"((\$\{?PUSHBOAT_TURN\}?|\"\$PUSHBOAT_TURN\"|\w+=\S+|timeout( -\S+)* \S+|nice( -n \d+)?|time|caffeinate( -\w+)*) )*"
MADE = (("pwd", "PWD"), ("git rev-parse --show-toplevel", "PUSHBOAT_TOP"), (r"mktemp(?: -d)?(?: -t \S+)?(?: \"?\$TMPDIR[^)`]*)?", "PUSHBOAT_MADE"))


def bash_reason(command, lane, cwd):
    plain = " ".join(command.split())
    if lane.whole and re.fullmatch(rf"(cd \S+ && )?{BEFORE_IT}{re.escape(' '.join(lane.whole.split()))}( [\d&]*>[>&]?\s*\S+)*( \|.*)?", plain):
        return f"the program runs `{lane.whole}` itself after you end. Run only the tests of what you changed, by name."
    for made, name in MADE:  # what these print is known here
        command = re.sub(rf"\$\({made}\)|`{made}`", f"${{{name}}}", command)
    try:
        stages = commands(command)
    except ValueError:
        return None
    lost, looked, started, last = False, False, set(), ""
    known = {"PWD": cwd, "PUSHBOAT_TOP": lane.folder, "PUSHBOAT_MADE": os.path.join(os.environ.get("TMPDIR") or "/tmp", "made")}
    for at, (words, inputs, outputs) in enumerate(stages):
        name, args = program(words)
        text = only_words(name, args)
        said = " ".join(word for word in words if word not in text)
        for one in lane.never:
            # what only reads or changes a file of that name is no use of it
            looks = name in (*READERS, *WRITERS, "ls", "git", "find", "test", "[") and one.split()[0].lower() != name
            path = r"[\w./-]*/" if "." in one or "/" in one else ""  # ./scripts/deploy.sh for deploy.sh
            if not looks and re.search(rf"(?<![\w./-])(?:{path or '(?!)'})?{re.escape(one)}(?![\w./])", said, re.I):
                return f"the project's rules do not allow `{one}` to an agent."
        for word in words:
            if not (set_ := re.fullmatch(r"(\w+)=(.*)", word, re.S)):
                break
            known.pop(set_[1], None)
            if set_[2] == "$!":  # the number of what this line started
                started.add(set_[1])
            if value := expand(set_[2], "", known):
                known[set_[1]] = value[0] if len(value) == 1 else set_[2]
        if words[:1] == ["for"] and words[2:3] == ["in"]:
            known.pop(words[1], None)
            each = [path for word in words[3:] for path in expand(word, cwd, known) or [""]]
            if each and all(path and not write_reason(path, lane) for path in each):
                known[words[1]] = each[0]
        looked = looked or name in ("pgrep", "pidof", "ps")
        before, after = (program(stages[n][0]) if 0 <= n < len(stages) else ("", []) for n in (at - 1, at + 1))
        through = any(os.path.basename(word) == "xargs" for word in words[:words.index(name) if name in words else 3])
        if why := (kill_reason(name, args, through, before, after, looked and not all(a.strip("${}") in started for a in args if "$" in a)) or outward_reason(name, args, through)
                   or delete_reason(name, args, through, before, lane, cwd, known, lost)):
            return why
        for word in (*(word for word in words if word not in text), *inputs, *outputs):
            bare = re.sub(r"^(--?[\w-]+=|\w+=|@)", "", word)
            if "/" in bare or bare.startswith("~"):
                for path in expand(bare, cwd, known):
                    if private(path, lane):
                        return f"{path} is private to this Mac or to another lane. Leave it alone."
        if name in ("cd", "pushd"):
            place = [a for a in args if a in ("-", "$") or not a.startswith("-")][:1] or ["~"]
            to = [last] if place == ["-"] and last else expand(place[0], cwd, known)
            lost, last = not to, cwd
            if to and (why := read_reason(to[0], lane)):
                return why
            cwd = cwd if lost else to[0]
            known["PWD"] = cwd
            continue
        if name == "git" and (why := git_reason(args, lane, cwd)):
            return why
        if name in SHELLS:
            inner = " ".join(args) if name == "eval" else next((args[i + 1] for i, a in enumerate(args[:-1])
                                                                if re.fullmatch(r"-\w*c", a)), "")
            if inner and (why := bash_reason(inner, lane, cwd)):
                return why
        written = [*outputs, *(WRITERS[name](args) if name in WRITERS else [])]
        for path in (p for word in written for p in expand(word, cwd, known)):
            if why := write_reason(path, lane):
                return why
        read = [*inputs, *(READERS[name](args) if name in READERS else [])]
        for path in (p for word in read for p in expand(word, cwd, known)):
            if why := read_reason(path, lane):
                return why
    return None


def refusal(tool, given, lane, cwd):
    """Why this tool call is refused, or None."""
    if tool == "Bash":
        return bash_reason(given["command"], lane, cwd)
    if tool in ("Edit", "Write"):
        return write_reason(os.path.join(cwd, given["file_path"]), lane)
    if tool == "Read":
        return read_reason(os.path.join(cwd, os.path.expanduser(given["file_path"])), lane)
    if tool in ("Grep", "Glob"):
        path = os.path.join(cwd, os.path.expanduser(given.get("path") or ""))
        if tool == "Glob":
            path = os.path.join(path, re.split(r"[*?\[{]", os.path.expanduser(given["pattern"]))[0])
        return read_reason(path, lane)
    return None


def main(argv):
    try:
        given = {"never": [], "whole": [], "": []}
        for word in argv[4:]:
            kind = next((k for k in ("never", "whole") if word.startswith(f"--{k}=")), "")
            given[kind].append(word.partition("=")[2] if kind else word)
        lane = Lane(*argv[1:4], tuple(given[""]), tuple(given["never"]), "".join(given["whole"]))
        call = json.load(sys.stdin)
        why = refusal(call["tool_name"], call["tool_input"], lane, call.get("cwd") or lane.folder)
    except Exception as e:
        why = f"this call could not be read, so it is refused ({type(e).__name__})"
    if why:
        print(f"guard: {why}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
