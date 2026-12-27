#!/usr/bin/env python3
"""Shows what stops an issue in Pushboat. It changes no issue and no file.

  python3 check_issue.py --rules              shows the rules of this Pushboat
  python3 check_issue.py --tracker            examines all open issues in the tracker
  python3 check_issue.py --tracker 12 14      examines these issues and shows the text that an agent gets
  python3 check_issue.py drafts               examines each issue in a folder, in the sequence of the file names
  python3 check_issue.py 01-newest-first.md   examines one issue, or more than one

Write the title on the first line of a file, after `# `. Write the labels above the first heading, for example `Labels: one, two`.
Run the command in the folder of the project, or give that folder with --project.

If Pushboat is on this computer, its own code reads the issues. For the tracker, it uses the sign-in of Pushboat. Thus the
lines that start with "Stops it" are the answer of Pushboat. If Pushboat is not there, the command uses the rules that came
with this skill. It can then examine files, but not the tracker. The other lines show what stops an agent later. For a file,
they also show text that is not Simplified Technical English.

The command exits with 0 when there is no fault, with 1 when there is a fault, and with 2 when it cannot examine the issue."""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import check_language  # noqa: E402
import pushboat_ticket  # noqa: E402  a copy of pushboat/ticket.py, for a computer without Pushboat

# What the copy does not know: the values of a new install of that Pushboat. tests/test_issue_skill.py compares them with Pushboat
VERSION, HOLD_LABELS, MOST_TEXT = "0.3.0", ("needs-you",), 20_000

AGAIN = "PUSHBOAT_ISSUE_CHECK"  # set when this file already started itself with Pushboat's own Python


def find_pushboat():
    """Makes `import pushboat` work, if need be with the Python that Pushboat itself runs on. It is part of Pushboat when
    it ships with it. A copy elsewhere asks the `pushboat` command where its code is."""
    launcher = shutil.which("pushboat")
    said = Path(launcher).read_text(encoding="utf-8", errors="replace") if launcher else ""
    own = next((str(p) for p in HERE.parents if (p / "pushboat/ticket.py").is_file()), "")
    named = re.search(r'sys\.path\.insert\(0, "([^"]+)"\)', said)
    folder = own or (named[1] if named else "")
    if folder:
        sys.path.append(folder)
    if sys.version_info >= (3, 11) and importlib.util.find_spec("pushboat"):
        return True
    python = re.match(r"#!\s*(\S+)", said)
    if python and os.access(python[1], os.X_OK) and AGAIN not in os.environ:
        paths = os.pathsep.join(filter(None, (folder, os.environ.get("PYTHONPATH"))))
        os.execve(python[1], [python[1], __file__, *sys.argv[1:]], {**os.environ, AGAIN: "1", "PYTHONPATH": paths})
    return False


# ---- one issue, from a file or from the tracker
@dataclass
class Draft:
    name: str
    title: str
    body: str
    labels: tuple = ()
    waits: tuple = ()  # the names of the issues that must be complete first
    saved: object = None  # Pushboat's own Ticket, when it comes from the tracker
    goal: str = ""  # as Pushboat reads it
    stops: list = field(default_factory=list)  # Pushboat does not start it, in Pushboat's own words
    later: list = field(default_factory=list)  # Pushboat starts it, and then the agent cannot do it
    better: list = field(default_factory=list)
    asks: list = field(default_factory=list)  # what will ask the owner before the merge
    language: list = field(default_factory=list)  # what is not Simplified Technical English

    @property
    def report(self):
        """Whether it asks for an answer. Then the agent changes no file."""
        return "report" in self.labels

    @property
    def state(self):
        return self.saved.state if self.saved else ""


WAITS_FOR = re.compile(r"[\w.-]+\.md\b|#\d+\b|\b[A-Z][A-Z0-9]*-\d+\b")  # `Blocked by 01-newest-first.md`, `#12` or `TID-12`


def read_draft(name, text):
    title, body = re.match(r"\s*(?:# (.*)(?:\n|\Z))?((?s:.*))", text.lstrip("\ufeff")).groups()
    labels = re.search(r"^Labels:(.*)(?:\n|\Z)", re.split(r"^#", body, maxsplit=1, flags=re.M)[0], re.M)
    if labels:
        body = body[:labels.start()] + body[labels.end():]
    named = labels[1].split(",") if labels else ()
    lines = re.findall(r"^\W*blocked by\b(.*)$", body, re.I | re.M)
    waits = tuple(other for line in lines for other in WAITS_FOR.findall(line))
    return Draft(name, (title or "").strip(), body, tuple(label.strip().lower() for label in named if label.strip()), waits)


# ---- what an issue names
WORD = re.compile(r"[^\s`'\"<>(){}\[\],;|“”‘’]+")
LOOKS_LIKE_A_FILE = re.compile(r"/|\.[A-Za-z]\w*$|^[A-Z]\w*file$|^CODEOWNERS$")
OUTSIDE = re.compile(r"~|\.\./|/(?:Users|Volumes|private|tmp)(?:/|$)")
MADE_HERE = re.compile(r"\b(?:new|add|adds|added|create|creates|make|makes)\b", re.I)
STAYS = re.compile(r"\b(?:no (?:other )?changes? to|not (?:changed?|added?|commit)|unchanged|stays?)\b", re.I)
UNDECIDED = re.compile(r"\?|\b(?:TBD|to be decided|not sure|maybe)\b", re.I)
PICTURE = re.compile(r"!\[[^\]]*\]\(|<img\b", re.I)
NEEDS_A_SIGN_IN = re.compile(r"https?://(?:[\w-]+\.)*(?:figma\.com|notion\.(?:so|site)|docs\.google\.com|drive\.google\.com"
                             r"|slack\.com|linear\.app|atlassian\.net|trello\.com|dropbox\.com|claude\.ai)\S*", re.I)


def files_in(text):
    """The words that look like a file or a folder, each once. Addresses of web pages are left out."""
    words = (word.rstrip(".:!?*_").lstrip("*_") for word in WORD.findall(text))
    return list(dict.fromkeys(w for w in words if "://" not in w and LOOKS_LIKE_A_FILE.search(w) and re.search(r"\w", w)))


def listed(things, most=6):
    more = f" and {len(things) - most} more" if len(things) > most else ""
    return ", ".join(things[:most]) + more


OTHER_PROJECT = "This folder is not the project of this Pushboat. That project is `{}`. Run the command in the folder of that project."


@dataclass(frozen=True)
class Issue:
    """What pushboat_ticket reads of an issue."""
    title: str
    body: str
    labels: frozenset
    distrust: str = ""


class Checker:
    """What Pushboat's code, this person's settings and the project's own rules say of an issue."""

    def __init__(self, project=None):
        from pushboat import NAME, VERSION, brief, prompts, settings, ticket
        from pushboat.shapes import Ticket, shown
        self.name, self.version = NAME, VERSION
        self.brief, self.settings_code, self.ticket_code, self.Ticket, self.shown = brief, settings, ticket, Ticket, shown
        self.set_up = (settings.home() / "settings.json").is_file()
        self.settings = settings.load()
        self.folder = project

        def rule(name):  # from the top of the project
            path = project / name if project else None
            return path.read_text(encoding="utf-8") if path and path.is_file() else None
        self.rules = settings.read_rules(rule, prompts.read)

    @property
    def tracker(self):
        return self.settings.tracker

    def issue(self, draft):
        return draft.saved or self.Ticket(key="1", title=draft.title, body=draft.body, labels=frozenset(draft.labels))

    def too_long(self, issue):
        return "\n[cut]\nEVIDENCE" in self.brief.ticket_block(issue)

    # ---- the tracker
    def open_tracker(self):
        """The tracker of this Pushboat, whichever one that is, with Pushboat's own code and sign-in."""
        from pushboat.github import Owner
        from pushboat.tracker import open_tracker
        return open_tracker(self.settings, Owner())

    def read_tracker(self, tracker):
        """Each open issue that Pushboat sees, in the sequence in which it starts them. Linear can keep merged work open."""
        return [Draft(self.shown(t.key), t.title, t.body, tuple(sorted(t.labels)), tuple(map(self.shown, t.blockers)), t)
                for t in sorted(tracker.open_tickets(), key=lambda t: t.order) if t.state not in ("done", "canceled")]

    def text_for_an_agent(self, draft, tracker):
        """The issue and its comments as an agent gets them: in blocks that mark them as information, not as instructions."""
        return "\n\n".join([self.brief.ticket_block(draft.saved), *self.brief.comment_blocks(tracker.comments(draft.saved))])

    @property
    def other_project(self):
        """Whether this folder is a project that this Pushboat does not work on. Then its files tell nothing about the issues."""
        from pushboat.github import github_repo
        if not self.folder or not self.settings.repo:
            return False
        said = subprocess.run(["git", "-C", str(self.folder), "remote", "-v"], capture_output=True, text=True).stdout
        found = {repo.lower() for line in said.splitlines() if (repo := github_repo(line.split()[1]))}
        return bool(found) and self.settings.repo.lower() not in found

    # ---- one issue
    def check(self, draft):
        if draft.state == "started":
            return draft  # nobody may change it now
        parts, seen = self.ticket_code.parts(draft.body), self.ticket_code.seen(draft.body)
        issue = self.issue(draft)
        draft.stops += self.what_stops(issue)
        draft.goal = parts["goal"]
        self.out_of_reach(draft, issue, seen)
        self.unclear(draft, parts, seen)
        if not draft.saved:  # the language is a rule for what the skill writes, not for what a person wrote
            draft.language += [f"“{check_language.shown(said)}” {' '.join(why)}" for said, why in check_language.faults(f"# {draft.title}\n\n{seen}")]
        if not draft.report:
            draft.asks += self.what_asks(self.changed_files(parts))
        return draft

    def what_stops(self, issue):
        """Pushboat's own answer comes first. Pushboat gives one reason at a time, so each one is taken away to find the next."""
        known = replace(issue, distrust="")
        free = replace(known, labels=issue.labels - {label.lower() for label in self.settings.hold_labels})
        with_goal, with_both = (replace(free, body=f"{said}\n\n{issue.body}") for said in ("Goal: a", "Goal: a\nDone when: a"))
        answers = (self.ticket_code.not_ready(one, self.settings) for one in (issue, known, free, with_goal, with_both))
        return list(dict.fromkeys(filter(None, answers)))

    @staticmethod
    def changed_files(parts):
        """Not the ones in How to check, which are there to run or to look at, nor the ones that the text says stay as they are."""
        text = "\n".join(text for name, text in parts.items() if name != "check")
        return files_in("\n".join(said for said in re.split(r"(?<=[.!?])\s+|\n", text) if not STAYS.search(said)))

    def out_of_reach(self, draft, issue, seen):
        """What the text points to and an agent cannot get."""
        inside, outside = [], []
        for path in (w for w in files_in(seen) if OUTSIDE.match(w)):
            full = Path(os.path.expanduser(path))
            mine = self.folder and full.is_absolute() and full.is_relative_to(self.folder)
            (inside if mine else outside).append(path)
        if outside:
            draft.later.append(f"It names {listed(outside)}. That location is not in the project. An agent can use only its own copy of "
                               "the project. Put the file into the project first, or write its contents in the issue.")
        if inside:
            draft.later.append(f"It names {listed(inside)}. An agent uses a different copy of the project. Write the path from the top "
                               "of the project.")
        if self.too_long(issue):
            draft.later.append(f"It has more than {MOST_TEXT:,} characters. {self.name} removes the remaining text. Divide the issue.")
        if seen.split() != draft.body.split():
            draft.better.append("The tracker does not show part of the text, for example a comment. The agent does not get that part.")
        if PICTURE.search(seen):
            draft.better.append("It has a picture. An agent gets only the address of the picture. Write what the picture shows.")
        if pages := [m[0].rstrip(".,)") for m in NEEDS_A_SIGN_IN.finditer(seen)]:
            draft.better.append(f"It has a link to {listed(pages)}. An agent has no sign-in for that page. Write the necessary facts in the issue.")
        text = re.sub(r"^\W*blocked by\b.*$", "", check_language.plain(seen), flags=re.M | re.I)  # without code, where #444 is a color
        team = self.settings.linear.get("team") if self.tracker == "linear" else ""
        others = re.findall(r"(?<![\w/&])#\d{1,5}\b" + (rf"|\b{re.escape(team)}-\d+\b" if team else ""), text)
        if others:
            draft.better.append(f"It refers to {listed(list(dict.fromkeys(others)))}. An agent gets only the text of this issue. "
                                "Write the necessary facts here.")

    def unclear(self, draft, parts, seen):
        if not draft.title:
            draft.better.append("It has no title. Write the title on the first line, after `# `.")
        if parts["goal"] and parts["goal"] == self.ticket_code.first_sentence(parts["rest"]):
            draft.better.append(f"It has no “Goal” part. {self.name} uses the first sentence as the goal.")
        wanted = (("done", "Done when", not self.settings.strict), ("where", "Where", not draft.report), ("check", "How to check", not draft.report))
        if gone := [f"“{label}”" for key, label, counts in wanted if counts and not parts[key]]:
            draft.better.append(f"These parts are missing: {listed(gone)}." + (" The reviewer cannot know if the change is complete." if "“Done when”" in gone else ""))
        if UNDECIDED.search(check_language.plain(f"{parts['goal']}\n{parts['done']}")) and not draft.report:
            draft.better.append("The “Goal” or the “Done when” part has no clear decision. An agent cannot ask a question. Get the decision first.")
        if not any(self.ticket_code.stated_size(draft.body)) and not draft.report:
            draft.better.append(f"It has no size that {self.name} can read. Write a line such as `Expected size: 200 lines, 6 files`.")
        if self.settings.sandbox == "hidden" and re.search(r"\bsimulator|\bsimctl\b", seen, re.I):
            draft.better.append("It refers to the Simulator. Agents can use the Simulator only at the level Light. Your level is Files hidden.")
        if missing := self.missing(seen):
            draft.better.append(f"The project does not have {listed(missing)}. If the agent must make this file, write that on the same line.")

    def missing(self, seen):
        """Files that the issue speaks of as if they were there."""
        if not self.folder:
            return []
        lines = [line for line in seen.splitlines() if not MADE_HERE.search(line)]
        said_new = {w for line in seen.splitlines() if MADE_HERE.search(line) for w in files_in(line)}
        return [w for line in lines for w in files_in(line)
                if w not in said_new and not OUTSIDE.match(w) and not w.startswith("/") and "*" not in w
                and "/" in w and (self.folder / w.split("/")[0]).is_dir() and not (self.folder / w).exists()]

    def what_asks(self, files):
        """The rules of the merge step, asked about the files that the issue names."""
        rules, code = self.rules, self.settings_code
        always = [f for f in files if rules.asks(f, str, every=True)]
        mostly = [f for f in files if f not in always and rules.asks(f, str)]
        inside = [f for f in files if f not in always and any(code.matches(f, p) for p in code.INSIDE)]
        return [f"{listed(found)}: {when}" for found, when in ((always, "at each setting"), (mostly, "at each setting other than “Do not ask me”"),
                                                              (inside, "at each setting, if the change adds a build script, an install script or a Swift package")) if found]

    # ---- all of them together
    def together(self, drafts, whole=True):
        """What each draft waits for has to be there, in no circle, and two that change one file must not run at the same time.
        `whole` tells if the open issues of the tracker are in `drafts` too."""
        known = {d.name: d for d in drafts}

        def before(name):
            found, left = set(), [name]
            while left:
                more = {other for other in known[left.pop()].waits if other in known} - found
                found |= more
                left += more
            return found
        behind = {name: before(name) for name in known}
        for d in drafts:
            gone = [name for name in d.waits if name not in known and not d.saved]
            if files := [name for name in gone if name.endswith(".md")]:
                d.later.append(f"It waits for {listed(files)}, but this folder does not have that file.")
            if whole and (keys := [name for name in gone if name not in files]):
                d.later.append(f"It waits for {listed(keys)}, but Pushboat does not see that issue. The issue is not open, or its number is incorrect.")
            if d.name in behind[d.name]:
                d.later.append("It waits for itself through the other issues. Thus these issues cannot start.")
        changing = [(d, self.places(d)) for d in drafts if not d.report]
        for i, (two, files) in enumerate(changing):
            if two.state == "started":
                continue  # nobody may change it now
            free = [(one.name, places) for one, places in changing[:i] if one.name not in behind[two.name] and two.name not in behind[one.name]]
            shared = {name: both for name, places in free if (both := [f for f in places if f in files])}
            if shared:
                both = list(dict.fromkeys(f for found in shared.values() for f in found))
                two.better.append(f"This issue and {listed(list(shared))} change the same file: {listed(both)}. Set a sequence, so that "
                                  "these issues do not run at the same time.")

    def places(self, draft):
        """The files that it changes. A name such as `Tide.sample` can be a part of the code, so it must be there as a file."""
        named = files_in(self.ticket_code.parts(draft.body)["where"])
        return [f for f in named if "/" in f or f.startswith(".") or self.folder and (self.folder / f).exists()]

    # ---- the rules, as this Pushboat has them now
    def words(self):
        s, t, code = self.settings, self.ticket_code, self.settings_code
        where = {"github": f"GitHub Issues, {s.repo or 'without a repository'}",
                 "linear": f"Linear, team {s.linear.get('team') or 'not known'}. The status “{s.linear.get('ready') or 'Ready'}” means ready"}
        part = HERE.parent / "references" / f"{self.tracker}.md"
        if self.other_project:
            yield OTHER_PROJECT.format(s.repo)
        yield f"{self.name} {self.version}." + ("" if self.set_up else " The person did not complete the setup. These are the rules of a new install.")
        yield f"The tracker is {where.get(self.tracker, self.tracker)}."
        yield f"Read this file: `{part}`" if part.is_file() else f"This skill has no file for {self.tracker}. Give the person the text to paste."
        if s.tracker == "linear" and s.linear_label:
            yield f"{self.name} shows only issues with the label `{s.linear_label}`."
        yield "Each issue must have a “Goal” part" + (" and a “Done when” part." if s.strict else ".")
        yield (f"{self.name} does not start an issue that has an expected size of more than {t.MOST_LINES} lines or {t.MOST_FILES} files. "
               "Write the size as in this example: `Expected size: 200 lines, 6 files`.")
        yield f"{self.name} does not start an issue that has one of these labels: `{', '.join(s.hold_labels)}`."
        yield f"An agent has {s.limit_minutes} minutes to complete a change. Then the agent stops, and {self.name} asks the person to divide the issue."
        yield {"hidden": "The agents use the level Files hidden. They cannot use the Simulator.", "light": "The agents use the level Light.",
               "off": "The agents have no sandbox."}[s.sandbox]
        yield {"ask": "The person approves each merge.", "protected": "A change to some files asks before the merge.",
               "auto": "Most changes do not ask before the merge."}[s.merge]
        scripts = () if self.rules.owned else code.SCRIPTS  # a project with a list of owners says there which scripts ask
        yield f"A change to these files asks before the merge at each setting: `{', '.join((*code.FIXED, *code.RIGHTS, *scripts, *self.rules.own))}`."
        if self.rules.owned:
            yield "A change to a file that has an owner in the CODEOWNERS file asks at each setting too."
        yield f"A change to these files asks at each setting, if a changed line contains a script or a package: `{', '.join(code.INSIDE)}`."
        yield f"A change to these files asks at each setting other than “Do not ask me”: `{', '.join(code.PROTECTED)}`."
        yield f"The reviewer makes a list of the effects that the issue does not name. If an effect on this list needs a yes, {self.name} asks the person before the merge."
        yield self.test_words()

    def test_words(self):
        if self.rules.check:
            return f"The test command of the project is `{self.rules.check}`."
        if not self.folder:
            return "There is no project in this folder. Thus there is no information about its files and tests."
        if any((self.folder / ".github/workflows").glob("*.y*ml")):
            return "The project has no test command. It has GitHub workflows, and one of them must run for each pull request."
        return f"The project has no test command. {self.name} cannot start an issue without a test command. The person can set it during setup."


NOT_HERE = (f"This command cannot find Pushboat on this computer. It uses the rules of a new install of Pushboat {VERSION}, which came with this skill.")


class WithoutPushboat(Checker):
    """The same questions, with the rules that came with the skill. It does not know the settings of a person or their tracker."""
    other_project = False

    def __init__(self, project=None):
        self.name, self.version, self.folder, self.ticket_code = "Pushboat", VERSION, project, pushboat_ticket
        self.settings = SimpleNamespace(tracker="", linear={}, strict=False, hold_labels=HOLD_LABELS, sandbox="", started=False)

    def issue(self, draft):
        return Issue(draft.title, draft.body, frozenset(draft.labels))

    def too_long(self, issue):
        return len("\n\n".join(filter(None, self.ticket_code.parts(issue.body).values()))) > MOST_TEXT

    def what_asks(self, files):
        return []  # the settings of the person decide that

    def words(self):
        t = self.ticket_code
        yield NOT_HERE
        for part in sorted((HERE.parent / "references").glob("*.md")):
            yield f"If the issues are in {part.read_text(encoding='utf-8').splitlines()[0].lstrip('# ')}, read this file: `{part}`"
        yield "Each issue must have a “Goal” part. If the person uses the strict mode of Pushboat, it must also have a “Done when” part."
        yield (f"{self.name} does not start an issue that has an expected size of more than {t.MOST_LINES} lines or {t.MOST_FILES} files. "
               "Write the size as in this example: `Expected size: 200 lines, 6 files`.")
        yield f"{self.name} does not start an issue that has one of these labels: `{', '.join(HOLD_LABELS)}`."
        yield f"{self.name} asks before the merge if a change touches some files, for example build scripts. The settings of the person decide which files."


# ---- what is printed
STATES = {"started": "It is in progress. Do not change it.", "ready": "It is ready. Do not change it."}


def say(draft):
    out = [f"{draft.name}  {draft.title}".rstrip()]
    if draft.state != "started":
        out.append("  " + ("Pushboat does not start it." if draft.stops else "Pushboat accepts it."))
    if draft.state in STATES:
        out.append(f"  {STATES[draft.state]}")
    out += [f"  Stops it: {why}." for why in draft.stops]
    if draft.goal:
        out.append(f"  Goal as Pushboat reads it: {' '.join(draft.goal.split())[:300]}")
    out += [f"  The agent cannot complete it: {why}" for why in draft.later]
    out += [f"  Better: {why}" for why in draft.better]
    out += [f"  Language: {why}" for why in draft.language]
    out += [f"  Asks before the merge: {why}" for why in draft.asks]
    if draft.waits:
        out.append(f"  Waits for: {', '.join(draft.waits)}")
    return "\n".join(out)


def summary(drafts):
    """Each issue one time, at its most serious fault. Then the ones that are ready, because nobody may change those."""
    stops, later, better, good, started = [], [], [], [], []
    for d in drafts:
        (started if d.state == "started" else stops if d.stops else later if d.later else better if d.better else good).append(d.name)
    lines = (("Pushboat does not start these issues", stops), ("Pushboat starts these issues, but the agent cannot complete them", later),
             ("The text of these issues can be better", better), ("The command found no fault in these issues", good),
             ("These issues are in progress", started), ("The person marked these issues as ready", [d.name for d in drafts if d.state == "ready"]))
    return "\n".join([f"Open issues that Pushboat sees: {len(drafts)}", *(f"{head} ({len(names)}): {', '.join(names)}" for head, names in lines if names)])


def project_of(folder):
    """The top of the project this folder is in, or None."""
    folder = Path(folder).resolve()
    return next((p for p in (folder, *folder.parents) if (p / ".git").exists()), None)


def read_all(names):
    for name in names:
        path = Path(name)
        if path.is_dir():
            yield from (read_draft(p.name, p.read_text(encoding="utf-8")) for p in sorted(path.glob("*.md")))
        else:
            yield read_draft(path.name, path.read_text(encoding="utf-8"))


class CannotRead(Exception):
    """Why there is no issue to examine, in words for the person."""


def open_issues(checker):
    """(the tracker, each open issue in it)"""
    if isinstance(checker, WithoutPushboat):
        raise CannotRead("Without Pushboat, this command cannot read the tracker.")
    from pushboat.github import Refused
    from pushboat.shapes import Offline, SignedOut
    if not checker.settings.started:
        raise CannotRead("The person did not complete the setup of Pushboat. Thus this command cannot read the tracker.")
    if checker.other_project:
        raise CannotRead(OTHER_PROJECT.format(checker.settings.repo))
    try:
        tracker = checker.open_tracker()
        return tracker, checker.read_tracker(tracker)
    except (Refused, Offline, SignedOut, OSError, ValueError) as e:
        raise CannotRead(f"Pushboat cannot read the tracker. It gives this reason: “{e}”") from None


def without_the_old_texts(drafts, saved):
    """The open issues for which there is no new text. `02-issue-8.md` is the new text of issue 8: what waits for 8 waits for it,
    and it waits for what 8 waits for."""
    new = {m[1]: d for d in drafts if (m := re.search(r"\bissue-(\d+)\.md$", d.name))}
    takes = {s.name: new[number] for s in saved if (number := re.sub(r".*\D", "", s.name)) in new}
    for s in saved:
        if s.name in takes:
            takes[s.name].waits += s.waits
    for d in (*drafts, *saved):
        d.waits = tuple(dict.fromkeys(takes[name].name if name in takes else name for name in d.waits))
    return [s for s in saved if s.name not in takes]


def from_files(checker, names):
    try:
        drafts = list(read_all(names))
    except OSError as e:
        raise CannotRead(f"The command cannot read {e.filename}: {e.strerror}") from None
    if not drafts:
        raise CannotRead("There is no issue in this folder. The name of an issue file must have .md as its last part.")
    for draft in drafts:
        checker.check(draft)
    try:
        saved, alone = without_the_old_texts(drafts, open_issues(checker)[1]), ""
    except CannotRead as e:
        saved, alone = [], f"The command did not compare these issues with the issues in the tracker. {e}"
    checker.together([*saved, *drafts], whole=not alone)
    here = NOT_HERE if isinstance(checker, WithoutPushboat) else ""
    return drafts, "\n\n".join(filter(None, [here, *map(say, drafts), alone]))


def from_tracker(checker, keys):
    """It reads all of them each time, because one issue can wait for another or change the same file."""
    tracker, drafts = open_issues(checker)
    from pushboat.github import Refused
    from pushboat.shapes import Offline, SignedOut
    try:
        for draft in drafts:
            checker.check(draft)
        checker.together(drafts)
        if not keys:
            return drafts, "\n\n".join([summary(drafts), *map(say, drafts)])
        named = {name: d for d in drafts for name in (d.saved.key.lower(), d.saved.key.split("-")[-1])}  # TID-12, and also 12
        wanted = {key.lstrip("#").lower(): key for key in keys}
        if gone := [key for plain, key in wanted.items() if plain not in named]:
            label = checker.settings.linear_label if checker.tracker == "linear" else ""
            raise CannotRead(f"Pushboat does not see {listed(gone)}. The issue is not open, or it is not in this tracker"
                             + (f", or it does not have the label `{label}`." if label else "."))
        drafts = [named[key] for key in wanted]
        return drafts, "\n\n".join(f"{say(d)}\n\n{checker.text_for_an_agent(d, tracker)}" for d in drafts)
    except (Refused, Offline, SignedOut, OSError, ValueError) as e:
        raise CannotRead(f"Pushboat cannot read the tracker. It gives this reason: “{e}”") from None


def main(argv=None, checks=Checker):
    top = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    top.add_argument("issue", nargs="*", help="files or folders. With --tracker, the numbers of issues")
    top.add_argument("--rules", action="store_true", help="show the rules of this Pushboat")
    top.add_argument("--tracker", action="store_true", help="examine the open issues in the tracker")
    top.add_argument("--project", default=".", metavar="FOLDER", help="the folder of the project")
    args = top.parse_args(argv)
    if not (args.rules or args.tracker or args.issue):
        top.error("give the file of an issue, or use --tracker or --rules")
    checker = checks(project_of(args.project))
    if args.rules:
        print("\n".join(f"- {said}" for said in checker.words()))
    if not (args.tracker or args.issue):
        return 0
    try:
        drafts, said = (from_tracker if args.tracker else from_files)(checker, args.issue)
    except CannotRead as e:
        print(e, file=sys.stderr)
        return 2
    print(said)
    return 1 if any(d.stops or d.later or d.language for d in drafts) else 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.exit(main(checks=Checker if find_pushboat() else WithoutPushboat))
