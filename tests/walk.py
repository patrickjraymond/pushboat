"""Random days: the real belt, runner, lanes and git under everything that goes wrong, in any order and at the same time.

A walk is one made-up day from one number. In its first part agents do well or badly, the owner presses what they like, GitHub
goes away, the program is killed and its list is damaged. In the second part nothing more goes wrong, agents settle most of
what is open, and the owner gives the first answer to each question. Then every issue must be over: merged once, or closed with
a reason. On the way, nothing may merge that a review blocked, that the owner holds or that needed a yes. Agents bring open
points of each kind, in a list, a table or prose, and answer for the listed ones as they like, and in odd forms. Each point must reach
every later agent and be settled in one of the five ways by somebody who may do that. A fault becomes an issue of its own, or finds the
one that is about the same. The owner is never asked twice for the same yes or part, never about a part while a writer can still build it,
and each question says what the last review saw. No agent finds something that nobody said, and no order that nobody carries out. After each
step every issue has a proof that it does not stand still, or had one at the look before, and what the proof says is compared with
what really happens. A finished change holds no lane and has no conflict, no change waits for a lane while one is free, and what
merges was tested as exactly the tree that main then has.

GitHub can start no test for a while, or list a status that comes long after the tests. A push or a folder can fail for a while. A person can take an
issue back, close a pull request in the moment of its merge, or work on an issue that another one waits for. None of that may cost an agent, end a
change, or start one that was taken back, and what fails is tried three times before somebody hears of it.

    python3 -m tests.walk 500          days 0 to 499, side by side
    python3 -m tests.walk 1 1234       day 1234 alone, told step by step"""
from __future__ import annotations

import copy
import json
import os
import random
import re
import sys
import tempfile
import time
import traceback
from collections import Counter, defaultdict
from contextlib import suppress
from datetime import timedelta
from pathlib import Path
from unittest import mock

from pushboat import agent, lanes, memory, runner, settings
from pushboat.belt import Belt
from pushboat.github import Refused
from pushboat.page import state as page
from pushboat.prompts import buttons
from pushboat.shapes import GAP, Answer, Proof, shown
from pushboat.tracker.linear import Linear
from tests.fake_linear import KEY, FakeLinear
from tests.test_memory import HOW
from tests.test_runner import BODY, Killed, Scene, git, pool

WILD, CALM = 22, 480  # steps in the two parts. With a status that comes long after the tests, each merge takes more than an hour
STILL = timedelta(minutes=60)  # in the calm part, before a project with open issues and nothing at all under way counts as one that stands still
MOST_RUNS = 24  # agents for one issue in the calm part, before it counts as going round and round. Four more each time that the owner sends it back
WRITES = {"commit": 15, "break": 4, "shared": 5, "die": 2, "half hang": 1, "half die": 2, "commit handoff": 2,
          "commit limit": 1, "blocked": 1, "commit silent": 2, "file=scripts/tool.sh": 2, "file=pair-a.txt": 2, "file=pair-b.txt": 2, "": 1}
REVIEWS = {"pass": 14, "pass word": 2, "block": 5, "known": 2, "unanswered": 1, "mute": 1, "die": 1, "limit": 1, "hang": 1}
LEAVES, POINTS = {"notdone": 0.2, "unseen": 0.2}, {"small": 0.25, "old": 0.15, "extra": 0.25, "dark": 0.2, "lacks": 0.08, "unproven": 0.1, "many": 0.05, "near": 0.2}  # what they bring beside that
FAULTS = ("list is empty", "the old name is shown", "Notes of a person")  # the faults that reviewers find. Two of one sort near each other are the same one
NONE = ("none", "none", "None — everything is built", "`none`", "None (all of it is there)", "nothing that no open point names")
WAYS = re.compile(r"(fixed|not so)(: .+)?|owner|told|filed: (\S+)")  # the five ways to settle a point
CUTS = ("lanes.take", "lanes.save", "lanes.reset", "lanes.give", "lanes.merge_main", "lanes.push", "lanes.forget", "settings.write_private", "settings.write_kept",
        "memory.copy", "lanes.at_commit", "lanes.join", "host.open_pull_request", "host.merge", "host.drop", "host.delete_branch")
PAIR = {"pair-a.txt", "pair-b.txt"}  # each passes alone, and both together fail
LATER = "codecov/patch"  # a status that the rules ask for beside the test
MARKED = 3  # filed faults that the owner marks ready in the calm part. Each of them can bring the next one, so the others are closed


class Wrong(AssertionError):
    pass


class Job:
    def __init__(self, key, role, words, folder, ends, given):
        self.key, self.role, self.words, self.folder, self.ends, self.given = key, role, words, Path(folder), ends, given
        # the open points in its brief as {number: its kind and the rest}, what it answers for them, the points it brings, and what tells that it was heard
        listed = given.partition("\nOpen points. All of block")[2].partition("\nEVIDENCE ")[0]
        self.listed = {int(n): about for n, about in re.findall(r"^Point (\d+) \(([^)]+)\)", listed, re.M)}
        self.said, self.brings, self.mark, self.saw = {}, [], "", {}


class Walk(Scene):
    def __init__(self, tmp, seed, tell=False):
        self.dice, self.seed, self.tell, self.wild = random.Random(seed), seed, tell, True
        self.linear = None
        self.jobs, self.said_by, self.counts, self.pids = {}, defaultdict(list), Counter(), 0
        self.tests_end, self.ended_at = {}, {}  # when each check on GitHub is to end, and when it did
        self.sent_back, self.troubles, self.troubled = Counter(), Counter(), set()
        self.out_at, self.began_at, self.reported_at, self.newest = {}, {}, {}, None  # by commit, and when the newest commit went out that has a test
        self.no_test_until = self.no_push_until = self.no_folder_until = None  # until when GitHub starts no test and takes no push, and the line has no folder
        self.forgets, self.forgotten, self.behind = False, set(), Counter()  # whether it then forgets what it was sent, these commits, and how many looks a change stood behind one that holds
        self.closing, self.by_person, self.taken, self.fails, self.read_to, self.silent_next, self.troubled_by = "", "", set(), Counter(), 0, 0, Counter()
        self.empty = Counter()  # by issue: how many looks in a row found nothing that shows that it moves
        self.events = []
        where = self.dice.random()
        self.on_github, self.passes_by = where < 0.55, where > 0.85  # where the tests run. passes_by: GitHub has a test and starts it for none of these changes
        self.reports_after = timedelta(minutes=self.dice.choice((0, 0, 0, 6, 20, 40)) if self.on_github else 0)  # how long after its tests that status comes
        how = {"lanes": self.dice.choice((1, 2, 3)), "merge": self.dice.choice(("auto", "protected", "protected", "ask")),
               "fix_rounds": self.dice.choice((1, 2)), "checks": self.dice.choice((1, 2))}
        self.crowded, self.jam = self.dice.random() < 0.5, False  # a project with many changes that nobody is asked about, which meet in the merge line
        if self.crowded:
            how.update(lanes=4, merge=self.dice.choice(("auto", "auto", "protected")))
        super().__init__(tmp, check="" if self.on_github else "test ! -f broken", **how)
        git(self.bare, "config", "receive.denyNonFastForwards", "true")  # nothing is ever forced
        if self.on_github:
            self.hub.data.rules = [{"type": "required_status_checks"}]
        if self.passes_by:
            self.hub.workflow("ci.yml", "ci", "on:\n  pull_request:\n    paths: ['src/**']\njobs: {}\n")
        self.hub.late = self.dice.choice((0, 0, 1, 3))
        rule = self.dice.random()
        if rule < 0.12:
            self.hub.data.refuses["pushboat-line/"] = "Changes must be made through the merge queue"
        elif rule < 0.2:
            self.hub.data.merge_methods["allow_merge_commit"] = False
        self.passed, self.conflicting, self.lane_waits, self.sizes = set(), Counter(), Counter(), Counter()  # trees that passed a test, looks in a row, changes in a group
        self.patches = [mock.patch.object(agent, name, getattr(self, name)) for name in ("start", "spawn", "running", "stop", "ask")]
        self.patches += [mock.patch.object(agent, "cannot_run", lambda chosen: ""), mock.patch.object(agent, "testing", lambda run: False),
                         mock.patch.object(agent, "lane_env", lambda chosen, lane: {})]
        self.patches += [mock.patch.object(lanes, "push", self.failing("no_push_until", lanes.push, "remote: GH013: Repository rule violations found. Push declined")),
                         mock.patch.object(lanes, "at_commit", self.failing("no_folder_until", lanes.at_commit, "error: unable to create file: File name too long"))]
        for one in self.patches:
            one.start()
        if self.dice.random() < 0.4:
            self.linear = FakeLinear()
            self.settings = self.settings.change(tracker="linear", linear={"team": "BIR"}, linear_label="pushboat")
        settings.save(self.settings)
        self.boot()
        self.say(f"{how} checks {'on GitHub' if self.on_github else 'here'}, issues in {'Linear' if self.linear else 'GitHub'}")
        self.keys, self.since = [], {}  # when the owner last held an issue
        for n in range(self.dice.choice((5, 6, 7)) if self.crowded else self.dice.choice((2, 3, 4))):
            self.keys.append(self.new_issue(f"Thing {n + 1}"))
        if len(self.keys) > 2 and self.dice.random() < 0.5:
            self.block(self.keys[-1], self.keys[0])
        if len(self.keys) > 1 and self.dice.random() < 0.3:
            self.by_person = self.linear.add_issue("A person does this", BODY, "In Progress", labels=("pushboat",)) if self.linear else \
                str(self.hub.add_issue("A person does this", BODY, labels=("in-progress",)))
            self.block(self.keys[1], self.by_person)
            self.troubled_by["a person at a linked issue"] += 1
        self.pair = dict(zip(self.keys[2:4], sorted(PAIR))) if self.crowded and self.dice.random() < 0.5 else {}  # two issues whose changes pass alone and fail together
        self.yes, self.held_at, self.by_hand, self.ended = {}, {}, set(), set()
        self.ways = Counter()  # how many points of each kind were settled in each way
        self.wrong = []  # found in the middle of a step, where the program would take it for a failure of its own
        # by issue: its points a step ago, its last reviewer, who ended and was not heard yet, the question that the owner said yes to, and what that covered
        self.lists, self.reviewer, self.unheard, self.picked, self.agreed = {}, {}, {}, {}, defaultdict(set)
        # by issue: the commit in which its writer found no fault, until a review looks again. How often the owner had said something at the last time that happened, and how often now
        self.denied, self.looked_twice, self.words_of = {}, {}, Counter()
        self.brought, self.last_writer, self.limited = defaultdict(set), {}, set()  # all that its writers named, the last one that was heard, and what the owner sent back

    def failing(self, name, real, words):
        """This call of the program, which fails until the time of that name."""
        def call(*args, **more):
            if getattr(self, name) and self.now < getattr(self, name) and (name != "no_folder_until" or args[0].name == "line"):
                raise lanes.LaneError(words)
            return real(*args, **more)
        return call

    def close(self):
        self.world.history.db.close()
        for one in self.patches:
            one.stop()
        self.patch.stop()

    def say(self, text):
        self.events.append(f"{self.now:%d %H:%M} {text}")
        if self.tell:
            print(self.events[-1])

    def boot(self):
        super().boot()
        self.at = self.now - timedelta(days=1)  # the last step. The first one of the program counts as waking up, as a sleep does
        self.awake = self.now  # since when an agent can have shown that it lives
        if self.linear:
            self.world.tracker = Linear(self.world.settings, self.linear, key=lambda: KEY)
        drop, merge = self.world.runner.drop, self.world.host.merge
        self.world.runner.drop = lambda key: (self.gone(key), drop(key))

        def merged(number, head, whole=False):
            self.may_merge(number, head)
            found = merge(number, head, whole)
            if found[0] == "merged" and self.tree("main") != self.tree(head):
                self.wrong.append(f"main is not the tree that was tested, after the merge of {self.hub.data.pulls[number]['ref']}")
            return found
        self.world.host.merge = merged
        last = self.world.line.merge
        self.world.line.merge = lambda now: (self.closes_now(), last(now))[1]
        self.fails.clear()

    def tree(self, commit):
        return git(self.bare, "rev-parse", f"{commit}^{{tree}}")

    def broken(self, where, commit):
        """Whether the test of this commit fails."""
        names = set(git(where, "ls-tree", "--name-only", commit).split("\n"))
        return "broken" in names or PAIR <= names

    # ---- the tracker, whichever it is
    def new_issue(self, title):
        if self.linear:
            return self.linear.add_issue(title, BODY, "Ready", labels=("pushboat",))
        number = self.hub.add_issue(title, BODY)
        self.hub.add_label(number, "ready", "owner")
        return str(number)

    def block(self, key, on):
        if self.linear:
            self.linear.relations.append((self.linear.find(on)["id"], self.linear.find(key)["id"]))
        else:
            self.issue(key)["body"] += f"\nBlocked by #{on}\n"

    def state(self, key):
        if self.linear:
            return self.linear.states[self.linear.find(key)["state"]]["type"]
        one = self.issue(key)
        return "started" if one["state"] == "OPEN" else "completed" if one["reason"] == "COMPLETED" else "canceled"

    def over(self, key):
        return self.state(key) in ("completed", "canceled")

    def every(self):
        """Each issue there is, those that Pushboat filed itself too."""
        return [i["identifier"] for i in self.linear.issues.values()] if self.linear else [str(n) for n in self.hub.data.issues]

    def write_comment(self, key, text):
        self.words_of[key] += 1
        self.linear.comment_as(key, self.linear.person("Owner"), text) if self.linear else self.hub.comment_as(int(key), "owner", text)

    # ---- the agents, with no process
    def words(self, key, role, given):
        chances = WRITES if role == "write" else REVIEWS
        words = self.dice.choices(list(chances), list(chances.values()))[0].split() if self.wild else ["good"]
        if self.jam:
            return ["good", *([f"file={self.pair[key]}"] if role == "write" and key in self.pair else [])]
        if role == "write" and "This is a fix round" in given and "by the check, stops the merge)" not in given and self.dice.random() < 0.35:
            words = ["deny"]  # it says that the review is wrong and changes nothing
        more = [word for word, chance in (POINTS if role == "review" else LEAVES).items() if self.dice.random() < chance]
        if not self.wild and key not in self.keys:  # an issue that became of a fault brings no new fault then, or a day would never end
            more = [word for word in more if word not in ("small", "old", "many", "near")]
        return words + more

    def start(self, folder, text, *, model, system, env, transcript, chosen, handoff_at=0, asks=None):
        agent.beside(transcript, "asks").parent.mkdir(parents=True, exist_ok=True)
        agent.beside(transcript, "asks").write_text(json.dumps(asks or {}))
        role = "review" if "You are a reviewer" in system else "cause" if "You find the cause" in system else "write"
        return self.begin(Path(transcript), role, folder, text)

    def spawn(self, line, folder, env, transcript, chosen, given=os.devnull, agent="", before="", after=""):
        return self.begin(Path(transcript), "check", folder, "")

    def begin(self, transcript, role, folder, text):
        key = transcript.stem.rsplit("-", 3)[0]
        if any(job.folder == Path(folder) for job in self.jobs.values()):
            self.wrong.append(f"two runs in {Path(folder).name}: {[j.key + ' ' + j.role for j in self.jobs.values()]} and {key} {role}")
        if len({job.folder for job in self.jobs.values()}) > self.settings.lanes:
            self.wrong.append("more agents than lanes, and one more")
        transcript.parent.mkdir(parents=True, exist_ok=True)
        for kind in ("exit", "handoff", "run"):
            agent.beside(transcript, kind).unlink(missing_ok=True)
        words = [] if role == "check" else self.dice.choice((["found"], ["found"], ["die"], ["mute"], ["limit"])) if role == "cause" and self.wild else self.words(key, role, text)
        self.counts[key, role, self.wild] += 1
        if key in self.taken:
            self.wrong.append(f"{key} was taken back, and a {role} began for it")
        minutes = 10 ** 6 if "hang" in words else self.a_test_takes(key == "line") if role == "check" else self.dice.choice((1, 4, 12, 35)) if self.wild else 60 if self.silent_next else 3
        self.jobs[str(transcript)] = job = Job(key, role, words, folder, self.now + timedelta(minutes=minutes), text)
        job.alive = self.now
        self.unheard.pop(key, None)
        if role != "check" and self.denied.pop(key, "") == self.head(folder) and role != "review":
            self.wrong.append(f"the writer of {key} said why there is no fault, and a {role} came in place of a review")
        if role == "write" and "and a reviewer looks again" in text and self.looked_twice.get(key) == self.words_of[key]:
            self.wrong.append(f"the writer of {key} is told that a reviewer looks again, and one did that already")
        if role == "write" and key in self.limited and "the small ones too" in text:
            self.wrong.append(f"the writer of {key} is sent for the small faults, and the owner asked for something else")
        for one in self.points(key) if role != "check" else ():
            if not one["closed"] and f"\nPoint {one['n']} ({one['kind']}, " not in text and (role == "review" or one["blocks"] or not one["before"]):
                self.wrong.append(f"the {role} of {key} was not told of point {one['n']}: {one['says']}")
        transcript.write_text("".join(json.dumps(one) + "\n" for one in (
            {"type": "assistant", "message": {"id": "m1", "model": "sonnet", "content": [], "usage": {"input_tokens": 10, "cache_read_input_tokens": 9, "output_tokens": 1}}},)))
        if "half" in words:
            (Path(folder) / f"half-{key}.txt").write_text("half\n")
        os.utime(transcript, (self.now.timestamp(),) * 2)
        self.pids += 1
        started = agent.Started("claude", 900_000 + self.pids, "then", str(transcript))
        agent.beside(transcript, "run").write_text(json.dumps(started.to_dict()))
        self.say(f"  {key} {role} begins: {' '.join(words)}")
        return started

    def a_test_takes(self, in_the_line):
        """Minutes. In a crowded project the test of the line takes long, and other changes come to it meanwhile."""
        return 10 ** 5 if in_the_line and self.jam else self.dice.choice((35, 60) if in_the_line and self.crowded else (1, 4, 12, 35)) if self.wild else 23 if in_the_line and self.crowded else 3

    def running(self, run):
        return str(run.transcript) in self.jobs

    def stop(self, run, grace=10):
        self.jobs.pop(str(run.transcript), None)

    def work(self):
        """The runs whose time is over do what they do, and end. The others give a sign of life, but for one that hangs."""
        for transcript, job in list(self.jobs.items()):
            if "hang" not in job.words:
                os.utime(transcript, (self.now.timestamp(),) * 2)
                job.alive = self.now
            if job.ends > self.now or not job.folder.is_dir():
                continue
            code, text = getattr(self, f"do_{job.role}")(job)
            del self.jobs[transcript]
            with open(transcript, "a") as out:
                if "limit" in job.words:
                    out.write(json.dumps({"type": "rate_limit_event", "rate_limit_info": {
                        "status": "rejected", "resetsAt": int((self.now + timedelta(minutes=40)).timestamp()), "rateLimitType": "five_hour"}}) + "\n")
                if code is not None and "die" not in job.words:
                    out.write(json.dumps({"type": "result", "result": text, "is_error": "limit" in job.words, "modelUsage": {}}) + "\n")
            if code is not None:
                agent.beside(transcript, "exit").write_text(str(code))
            if job.role in ("write", "review"):
                self.said_by[job.key].append((job.role, job.words, self.now, self.head(job.folder)))
                self.unheard[job.key] = job
                job.mark = job.mark or self.head(job.folder)
            if job.role == "review":
                self.reviewer[job.key] = job

    def head(self, folder):
        return git(folder, "rev-parse", "HEAD", check=False)

    def commit(self, job, name, text):
        path = job.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        git(job.folder, "add", "-A")
        git(job.folder, "commit", "-q", "-m", f"{name} for {job.key}", check=False)  # the same text again is no change. Two agents with one change in one second would make one commit

    def do_check(self, job):
        chance, broken = self.dice.random() if self.wild else 1, self.broken(job.folder, "HEAD")
        if not broken and chance >= 0.08:
            self.passed.add(git(job.folder, "rev-parse", "HEAD^{tree}"))
        return (127, "") if chance < 0.04 else (None, "") if chance < 0.08 else (int(broken), "ran 0 tests" if chance < 0.2 else "")

    def do_cause(self, job):
        found = {"seen": "it fails", "where": "a.txt:1", "cause": "The list is empty.", "plan": "Fill it.", "same_as": 0, "idea": ""}
        text = "no idea" if "mute" in job.words else "```json\n" + json.dumps(found) + "\n```"
        return 3 if "die" in job.words else 1 if "limit" in job.words else 0, text

    def answer_for(self, job):
        """What this agent says of each listed point. Only the owner gives a yes, and a good agent repairs what stops the merge."""
        for n, about in job.listed.items():
            states = ("fixed", "fixed", "fixed", "open", "open", "not so") if self.wild else ("open",) if about.startswith("yes") else \
                ("fixed",) if "stops the merge" in about or job.role == "write" else ("fixed", "fixed", "open")
            state = self.dice.choice(states)
            if "deny" in job.words and ("stops the merge" in about or about.startswith("part")):
                state = "not so"
            elif self.wild and self.dice.random() < 0.1 and job.role == "write":
                continue  # it forgot this one
            job.said[n] = state

    def oddly(self, job):
        """A reviewer's entries for the listed points, a few of them in a form that says too little or two things. What counts then is kept as what it said."""
        entries = []
        for n, state in list(job.said.items()):
            odd, entry = self.dice.random() * (1 if self.wild else 2), {"n": n, "state": state, "why": f"I looked, and saw it {self.counts.total()} times"}  # few reviews come in the first part of a day
            if odd < 0.05:
                job.said[n] = "open"  # it left this one out
                self.ways["odd answer", "none"] += 1
                continue
            if odd < 0.1:
                entries.append({"n": str(n), "state": "open", "why": "one line of it is there still"})
                job.said[n] = "open"
                self.ways["odd answer", "two"] += 1
            elif odd < 0.15:
                del entry["why"]
                self.ways["odd answer", "no reason"] += 1
                job.said[n] = "open" if state == "not so" or "stops the merge" in job.listed[n] or job.listed[n].startswith("yes") else state
            elif odd < 0.25 and state == "fixed":
                job.brings.append(("look", f"how point {n} looks on a phone, because none is here"))
                self.ways["odd answer", "fixed and not tried"] += 1
            entries.append(entry)
        job.saw = {int(one["n"]): one["why"] for one in reversed(entries) if one["state"] == "open" and "why" in one}  # of two reasons the first one counts
        return entries

    def bring(self, job, kind, says):
        """A new point, in words of its own or in the same words as another time."""
        says += f" {self.counts.total()}" if self.dice.random() < 0.5 else ""
        job.brings.append((kind, says))
        return says

    def in_some_form(self, job, name, says):
        """A list of a report with this one thing in it, in one of the forms that agents use. What it then says counts."""
        form = self.dice.choice(("line", "line", "below", "headed", "table", "after none"))
        self.ways["form", form] += 1
        if form in ("table", "after none"):
            says = f"{says}, no time" if form == "table" else f"{says[0].upper()}{says[1:]} is not {'built' if name == 'Not done' else 'tested'}"
            job.brings[-1] = job.brings[-1][0], says
        return {"line": f"\n{name}: {says}", "below": f"\n{name}:\n{says}.", "headed": f"\n\n### {name}\n\n{says}.\n", "after none": f"\n{name}: None. {says}.",
                "table": f"\n{name}:\n\n| What | Why |\n| --- | --- |\n| {says.removesuffix(', no time')} | no time |\n"}[form]

    def do_write(self, job):
        n = self.counts[job.key, "write", True] + self.counts[job.key, "write", False]
        self.answer_for(job)
        answers = [f"Point {number}: {state}, I ran it" for number, state in job.said.items() if "silent" not in job.words]
        inside = [answers.pop() for _ in range(self.dice.randint(0, len(answers)))] if "notdone" in job.words else []  # in the list of what is left
        report = "\n".join([f"Changed: the list shows it, run {n}", *answers])
        merge_first = "settle the conflict" in job.given
        if merge_first and ("good" in job.words or self.dice.random() < 0.7):
            git(job.folder, "merge", "-q", "origin/main", check=False)
            self.commit(job, "shared.txt", f"both {n}\n")
        if "good" in job.words:
            if (job.folder / "broken").exists():
                git(job.folder, "rm", "-q", "broken")
                git(job.folder, "commit", "-q", "-m", f"mend {job.key}")
            if PAIR <= {one.name for one in job.folder.iterdir()}:
                mine = PAIR - set(git(job.folder, "ls-tree", "--name-only", "origin/main").split("\n"))
                git(job.folder, "rm", "-q", *(mine or {"pair-b.txt"}))  # both can be on main, when the owner merged a group by hand that fails
                git(job.folder, "commit", "-q", "-m", "take out the one that does not go with main")
            self.commit(job, f"work-{job.key}-{n}.txt", "work\n")
        for word in job.words:
            if word == "commit":
                self.commit(job, f"work-{job.key}-{n}.txt", "work\n")
            elif word == "break":
                self.commit(job, "broken", "yes\n")
            elif word == "shared":
                self.commit(job, "shared.txt", f"{job.key} {n}\n")
            elif word.startswith("file="):
                self.commit(job, word[5:], f"{job.key} {n}\n")
            elif word == "handoff":
                (job.folder / "HANDOFF.md").write_text("look at line 12 next\n")
            elif word == "notdone":
                left = [*inside, self.bring(job, "part", self.dice.choice(("the second half", "the second half", "Point 77: the third half")))]
                report += "\nNot done:" + "".join(f"\n- {one}" for one in left) if inside or left[0].startswith("Point") else self.in_some_form(job, "Not done", left[0])
            elif word == "unseen":
                report += self.in_some_form(job, "Not checked", self.bring(job, "look", "the dark look"))
            elif word == "blocked":
                report += f"\nNot done: {self.bring(job, 'part', 'the whole issue')}"
        if "Not done:" not in report and "silent" not in job.words:
            report += "\nNot done: " + self.dice.choice((*NONE, *(f"none beyond point {n}" for n in list(job.listed)[:1])))
        self.brought[job.key] |= set(job.brings)
        job.mark = report.strip()
        return 3 if "die" in job.words else 1 if "limit" in job.words else 0, report

    def do_review(self, job):
        words, many = job.words, re.search(r"The issue has (\d+) headed parts", job.given)
        parts = [{"n": n, "state": "done", "where": "a.txt:1"} for n in range(1, int(many[1]) + 1)] if many else []
        self.answer_for(job)
        if "lacks" in words and len(parts) > 1:  # an issue that an investigation filed has one heading
            what = self.bring(job, "part", "The sort order is not there")
            job.brings[-1] = ("part", f"{what} (under “Done when”)")
            parts[1] = {"n": 2, "state": "missing", "what": what}
        entries = self.oddly(job)
        if "known" in words and len(parts) > 1 and any(about.startswith("part") and job.said[n] == "open" for n, about in job.listed.items()):
            parts[1] = {"n": 2, "state": "known"}
        if "unanswered" in words:
            parts.pop()
        findings = []
        for word, severity, before in (("block", "S2", False), ("small", "S3", False), ("old", "S2", True)):
            if word in words:
                findings.append({"title": self.bring(job, "wrong", f"the {word} list is empty"), "severity": severity, "file": "a.txt", "line": 1, "already_there": before,
                                 "before": {"output": "nothing"}, "proof": {"command": "cat a.txt", "output": "nothing"}})
        for place in range(7) if "many" in words else ():
            findings.append({"title": self.bring(job, "wrong", f"the old name is shown in place {place}"), "severity": self.dice.choice(("S3", "S4")), "file": "b.txt",
                             "line": 100 * place + self.dice.randint(1, 5), "proof": {"command": "cat b.txt", "output": "the old name"}})
        if "near" in words:  # a serious one that was there before, right beside those that have an issue
            findings.append({"title": self.bring(job, "wrong", "Notes of a person are deleted when two windows are open"), "severity": "S1", "file": "a.txt", "line": self.dice.randint(2, 9),
                             "already_there": True, "before": {"output": "nothing"}, "proof": {"command": "cat a.txt", "output": "nothing"}})
        if "unproven" in words:
            findings.append({"title": "the list is slow", "severity": "S3"})
            job.brings.append(("look", "the list is slow (the review named it without a proof)"))
        needs = [self.bring(job, "yes", "It adds a script, in build.sh")] if "extra" in words else []
        if (agreed := sorted(says for kind, says in self.agreed[job.key] if kind == "yes")) and self.dice.random() < 0.5:  # it names again what the owner agreed to
            needs.append(self.dice.choice(agreed))
            job.brings.append(("yes", needs[-1]))
        found = {"points": entries, "parts": parts, "findings": findings,
                 "needs_yes": needs, "not_asked": ["It changes a word."] if "word" in words else [],
                 "not_checked": [says for kind, says in job.brings if says.startswith("how point")] + ([self.bring(job, "look", "the dark look")] if "dark" in words else [])}
        if "what decides whether it passes" in job.given:
            found["check"] = {"weaker": False, "why": "it adds a run"}
        text = "none given" if "mute" in words else "```json\n" + json.dumps(found) + "\n```"
        return 3 if "die" in words else 1 if "limit" in words else 0, text

    def ask(self, role, system, text, timeout=600, transcript=None):
        if transcript:
            Path(transcript).parent.mkdir(parents=True, exist_ok=True)
            Path(transcript).write_text("")
        asked = re.match(r"investigation-\d+-(.+)", Path(transcript or "").stem)
        if lost := [one["n"] for one in self.points(asked[1]) if not one["closed"] and f"\nPoint {one['n']} (" not in text] if asked else []:
            self.wrong.append(f"the investigation of {asked[1]} was not told of points {lost}")
        if asked and asked[1] in self.taken:
            self.wrong.append(f"{asked[1]} was taken back, and an investigation began for it")
        if self.wild and self.dice.random() < 0.2:
            raise agent.AskFailed("the agent ended without an answer")
        part = {"title": "One part", "goal": "The list shows the thing.", "done": "It does."}
        answers = [{"decision": "restart", "cause": "a typo", "tell": "fix the typo"}, {"decision": "ask", "cause": "two ways", "question": "Which one?", "pick": "the first"},
                   {"decision": "fix", "cause": "main is broken", "title": f"Mend it {self.dice.random():.6f}", "body": "### Goal\nMain works.\n"},
                   {"decision": "split", "cause": "too large", "parts": [part, {**part, "title": "The other part"}]}]
        return self.dice.choices(answers, (6, 2, 1, 1))[0] if self.wild else answers[0]

    # ---- one step of the program
    def github_checks(self):
        """GitHub starts a check some time after a push, and the check takes a while. For a change with a conflict it starts none."""
        if self.passes_by:
            self.hub.follow()
            for pull in self.hub.data.pulls.values():  # another service says yes to each commit, which is no test of the project
                if pull["state"] == "open" and pull["sha"] not in self.hub.data.checks and self.seed % 2:
                    self.hub.check(pull["sha"], "Preview ready", app="vercel")
        if not self.on_github:
            return
        self.hub.follow()
        for pull in self.hub.data.pulls.values():
            sha, there = pull["sha"], self.hub.data.checks.get(pull["sha"])
            if pull["state"] != "open":
                continue
            self.out_at.setdefault(sha, self.now)
            if self.reports_after and self.reported_at.get(sha) is None:
                there_now = sha in self.ended_at and there[0]["conclusion"] == "success" and self.now - self.ended_at[sha] >= self.reports_after
                self.hub.data.statuses[sha] = [{"state": "success" if there_now else "expected", "context": LATER}]
                self.reported_at |= {sha: self.now} if there_now else {}
            if self.no_test_until and self.now < self.no_test_until and self.forgets and not there:
                self.forgotten.add(sha)
            if not there and sha not in self.forgotten and pull["mergeable"] == "MERGEABLE" and not (self.no_test_until and self.now < self.no_test_until) and (not self.wild or self.dice.random() < 0.6):
                self.hub.check(sha, "test", status=self.dice.choice(("queued", "in_progress")))
                self.began_at[sha], self.newest = self.now, max(self.newest or self.out_at[sha], self.out_at[sha])
                self.tests_end[sha] = self.now + timedelta(minutes=self.a_test_takes(bool(self.world.line.group) and sha == self.world.line.group["commit"]))
            elif there and there[0]["status"] != "completed" and self.tests_end[sha] <= self.now:
                broken = self.broken(self.bare, sha)
                self.hub.check(sha, "test", "failure" if broken else "success", log=self.dice.choice(("ran 3 tests", "ran 3 tests", "ran 0 tests")))
                self.passed |= set() if broken else {self.tree(sha)}
                self.ended_at[sha] = self.now

    def step(self, minutes=None):
        before, self.now = self.at, self.now + timedelta(minutes=self.dice.choice((1, 1, 3, 8)) if minutes is None else minutes)
        self.at = self.now
        self.awake = self.now if self.now - before > GAP or self.hub.offline or not self.world.online() else self.awake
        self.hub.time, self.hub.beat = self.now, self.hub.beat + 1
        self.silence()
        self.work()
        if not self.hub.offline:
            self.github_checks()
        merges = len(self.hub.merges)
        self.world.tick(self.now)
        Belt(settings.home(), self.world, self.now, settings.project()).sweep()
        self.world.keep_copy(self.now)
        for ref in self.hub.merges[merges:]:
            self.merged(ref.removeprefix("pushboat/"))
        self.follow_tracker()
        for key in self.world.runner.records:
            self.follow(key)
        self.prove()
        self.line_holds()
        self.for_nothing()
        self.look_at_page()
        pressed = {a.key for a in self.world.pending()}
        self.taken = {key for key in self.every() if not self.over(key) and key not in pressed and self.taken_back(key)}
        if self.wrong:
            raise Wrong(self.wrong[0])

    def look_at_page(self):
        """The page is made at each look as the program makes it: from what is known, with a belt that can ask nobody. An error in it would be a page that stands still."""
        world = self.world
        view = page.View(now=self.now.timestamp(), tz=0, settings=self.settings, belt=Belt(settings.home(), None, self.now, settings.project()), history=world.history,
                         units=copy.deepcopy(world.last_units), live=copy.deepcopy(world.live()), answers=list(world.pending()), tickets=list(world.open_tickets()),
                         releases=list(world.release_lists()), paused=world.paused(), hold=world.hold(self.now), ages=[[name, at] for name, at in world.read_at().items()])
        found = json.loads(json.dumps(page.state(view)))
        if "GitHub" not in world.last_read or "Issues" not in world.last_read:
            return  # it was started again while GitHub or the tracker is away, so it knows no issue yet
        asked = {q["key"] for q in found["questions"] if q["key"] and not q["said"]}
        if missing := {key for key in self.questions() if key not in asked and not any(a.key == key for a in world.pending())} - {key for q in found["questions"] for key in re.findall(r"[A-Z]*-?\d+", q["text"])}:
            self.wrong.append(f"the page does not show the question of {sorted(missing)}")

    # ---- nothing is done for a wait that no agent can end
    def for_nothing(self):
        """What the program wrote down in this step."""
        text = self.log()
        new, self.read_to = text[self.read_to:], len(text)
        for _, who, key, what in (line.split("\t") for line in new.splitlines()):
            waits = self.world.runner.waits.get(key)
            if who in ("code", "investigation", "owner") and what.startswith("running") and waits and waits.kind == "other":
                self.wrong.append(f"{key} only waited for {waits.on}, and the belt acted on it: {what}")
            if self.by_person and f"for {shown(self.by_person)}, and that nobody works on that one" in what:
                self.wrong.append(f"the owner hears that nobody works on {self.by_person}, and a person does")
            if "is expected" in what and "refused" in what:
                self.wrong.append(f"{key} ended for a status that was not there yet: {what}")
            sha = self.hub.ref(f"pushboat/{key}") if "started no test for it, so" in what else ""
            if sha and (not self.newest or self.newest <= self.out_at.get(sha, self.now)):
                self.wrong.append(f"{key} got a new commit, though GitHub starts a test for no change")
            if failed := re.match(r"the (\w+) step (?:of the merge line )?failed", what):
                self.fails[key, failed[1]] += 1
                if self.fails[key, failed[1]] > runner.ERRORS:
                    self.wrong.append(f"the {failed[1]} step of {key} failed {self.fails[key, failed[1]]} times in a row, and nobody hears of it")
            elif re.match(r"stopped|the test of .* in the merge line is over", what):
                self.fails = Counter({one: n for one, n in self.fails.items() if one[0] != key})

    # ---- nothing stands still
    def prove(self):
        """Each issue has a proof at this look, or had one at the last, and it is true."""
        if not self.world.online():
            return self.empty.clear()  # nobody looked
        units, kept = {u.key: u for u in self.world.last_units}, Belt(settings.home(), self.world, self.now, settings.project()).state["units"]
        for key in [key for key in self.every() if key in units and key in kept and not self.over(key)]:
            proof = kept[key]["proof"]
            rests = (self.world.paused() or self.world.allowance()) and not units[key].running  # nothing starts then, and the owner hears of it when it goes on
            self.empty[key] = 0 if proof or kept[key]["told"] or rests else self.empty[key] + 1
            if self.empty[key] > 1:
                rec = self.world.runner.records.get(key)
                self.wrong.append(f"{key} stands still, and nothing shows that it moves: {kept[key]['seen'][0]}, {rec and (rec.phase, rec.result, rec.lane)}")
            if proof and (why := self.untrue(key, Proof(*proof), units, kept)):
                self.wrong.append(f"{key} says “{proof[1]}” ({proof[0]}), and {why}")

    def untrue(self, key, proof, units, kept):
        """Why this proof is wrong, or "". Everything here comes from the stand-ins and nothing from what the program notes."""
        now, jobs = self.now, [job for job in self.jobs.values() if job.key == key]
        if proof.kind == "agent":
            return "" if any(job.role != "check" and now - max(job.alive, self.awake) < timedelta(minutes=30) for job in jobs) else "no agent of it shows a sign of life"
        if proof.kind == "test":
            here = any(job.role == "check" and job.key in (key, "main", "line") for job in self.jobs.values())
            return "" if here or any(self.tested_there(sha, key) for sha in self.hub.data.checks) else "no test of it runs"
        if proof.kind == "owner":
            return "" if units[key].held or units[key].unfit or key in self.questions() else "nobody asked the owner"
        if says := next((one for one in ("GitHub waits for", "GitHub has started no test") if one in proof.says), ""):  # and it was so when GitHub was asked last
            came, head = self.reported_at if "waits" in says else self.began_at, self.hub.ref(f"pushboat/{key}") or "main"
            return "" if any(came.get(sha, now) >= self.world.last_read["GitHub"] for sha in self.out_at if self.hub.holds(sha, head)) else "that is there"
        if proof.kind == "hold":
            return "" if self.world.paused() or self.world.allowance() else "nothing holds it"
        if proof.kind == "moment":
            return "" if now.timestamp() < proof.until <= now.timestamp() + 1800 else "that has no end"
        ahead, left = set(), list(proof.on)
        while left:
            if (one := left.pop()) not in ahead:
                ahead.add(one)
                left += kept[one]["proof"][3] if one in kept and kept[one]["proof"] else ()
        if not proof.on or key in ahead:
            return "that is a circle"
        return next((f"nobody knows {one}" for one in proof.on if one not in units and one != self.by_person), "")

    def line_holds(self):
        """What is true of the merge line and of the lanes after each step."""
        if not self.world.online():
            return
        for key, rec in self.world.runner.records.items():
            if not rec.active:
                continue
            head, main, run = self.world.runner.head(rec), lanes.head("refs/heads/main"), bool(rec.proc)
            if rec.phase == "merge" and lanes.folder_of(key):
                self.wrong.append(f"{key} is finished and holds a lane")
            never = rec.phase == "merge" or rec.phase == "check" and self.on_github and not self.hub.data.checks.get(head)
            self.conflicting[key, head] = self.conflicting[key, head] + 1 if never and not run and lanes.conflicts(head, main) else 0
            line = self.world.line
            front = line.group and line.wait and line.wait.kind == "hold" and line.wait.tell and key not in line.group["keys"] and rec.phase == "merge" and key not in line.box["aside"]
            self.behind[key] = self.behind[key] + 1 if front else 0
            if self.behind[key] > 1:
                self.wrong.append(f"{key} is finished and stands behind {list(line.group['keys'])}, which GitHub keeps waiting")
            waits = (self.world.runner.waits.get(key) or ("", ""))[1] == "Waits for a lane" and len(lanes.holders()) < self.settings.lanes
            self.lane_waits[key] = self.lane_waits[key] + 1 if waits else 0
            if self.conflicting[key, head] > 1:
                self.wrong.append(f"{key} has a conflict with main in the phase {rec.phase}, and no writer gets it")
            if self.lane_waits[key] > 1:
                self.wrong.append(f"{key} waits for a lane while one is free")

    def tested_there(self, sha, key):
        """Whether GitHub shows a test that runs for this commit with the change in it, or did when it was asked last."""
        runs, read = self.hub.data.checks[sha], self.world.last_read.get("GitHub")
        mine = lanes.head(f"refs/remotes/origin/pushboat/{key}")  # as GitHub had it then: a commit that came since is seen at the next reading
        return bool(mine and self.hub.holds(sha, mine)) and (runs[0]["status"] != "completed" or self.ended_at.get(sha, self.now) >= read)


    # ---- the open points, which are followed from outside
    def points(self, key):
        rec = self.world.runner.records.get(key)
        return rec.points if rec else []

    def gone(self, key):
        """The record of an issue that is over is let go. That is the last look at its points."""
        if key in self.world.runner.records:
            try:
                self.follow(key)
            except Exception as e:  # this look is inside a step of the program, which would take an error for its own
                self.wrong.append(f"the last look at {key} failed: {type(e).__name__}: {e}")
            self.lists.pop(key, None)

    def may_merge(self, number, head):
        if self.tree(head) not in self.passed:
            self.wrong.append(f"{self.hub.data.pulls[number]['ref']} merges and no test passed on its tree")
        for pull in self.hub.data.pulls.values():  # GitHub itself refuses to merge this one when it is closed or blocked. It does not look at those that it carries
            if pull["state"] == "open" and pull.get("blocked") and pull["number"] != number and self.hub.holds(head, pull["sha"]):
                self.wrong.append(f"a group carries {pull['ref']} into main, and a person asked for a change in it")
            again = any(p["ref"] == pull["ref"] and p["state"] == "open" for p in self.hub.data.pulls.values())
            if pull["number"] != number and pull["state"] == "closed" and not pull["merged"] and not again and self.hub.holds(head, pull["sha"]) and not self.hub.holds("main", pull["sha"]):
                self.wrong.append(f"a group carries {pull['ref']} into main, and a person closed it")
        for key, rec in self.world.runner.records.items():
            mine = rec.pr == number or rec.active and rec.phase == "merge" and self.hub.holds(head, self.hub.ref(f"pushboat/{key}") or head)
            if mine and (left := [one["says"] for one in rec.points if not one["closed"] and (one["blocks"] or one["kind"] in ("part", "yes"))]):
                self.wrong.append(f"{key} merges with this open: {left}")

    def follow(self, key):
        """Nothing leaves the list of an issue but in the five ways, and what an agent said is on it."""
        rec, wrong = self.world.runner.records[key], lambda what: self.wrong.append(f"{key}: {what}")
        now = json.loads(json.dumps(rec.points))
        first, was = self.lists.get(key, (rec.first, []))
        if first != rec.first:
            was = []
        self.lists[key] = rec.first, now
        for old, one in zip(was, now + [None] * len(was)):
            if not one or (old["n"], old["kind"], old["by"]) != (one["n"], one["kind"], one["by"]):
                return wrong(f"point {old['n']} is not on the list any more: {old['says']}")
            if old["closed"] and old["closed"] != one["closed"]:
                wrong(f"point {old['n']} was {old['closed']} and is {one['closed'] or 'open'} now")
            if one["closed"] and not old["closed"]:
                self.why_closed(key, rec, one, wrong)
        for one in now[len(was):]:
            if one["closed"]:
                self.why_closed(key, rec, one, wrong)
        self.heard(key, rec, now, wrong)
        if key in self.picked and rec.merge_ok and rec.merge_ok == self.picked[key][0]:
            self.agreed[key] |= self.picked.pop(key)[1]
        if rec.result.startswith("waits for approval to merge"):
            if twice := {(one["kind"], one["says"]) for one in now if not one["closed"]} & self.agreed[key]:
                wrong(f"the owner is asked a second time about {twice}")
            self.right_question(key, rec, now, wrong)
        if rec.closed and rec.result.startswith("merged"):
            if left := [one["says"] for one in now if not one["closed"]]:
                wrong(f"it is merged and this is open: {left}")
            if len(filed := self.filed_by(key)) > 5:
                wrong(f"it filed {len(filed)} issues: {filed}")

    def text(self, key):
        return (self.linear.find(key)["description"] if self.linear else self.issue(key)["body"]) or ""

    def is_filed(self, key):
        """Whether it is a fault that a merge left."""
        return bool(re.search(r"The review of \S+ proved it", self.text(key)))

    def right_question(self, key, rec, now, wrong):
        """The owner decides about a part when its last writer left it, or when no repair is left. And the question says what the last review saw."""
        writer, review = self.last_writer.get(key), self.reviewer.get(key)
        for one in [one for one in now if not one["closed"] and one["kind"] in ("part", "yes")]:
            left = writer and (writer.said.get(one["n"]) == "open" or ("part", one["says"]) in writer.brings)
            if one["kind"] == "part" and writer and not left and rec.fixes < self.settings.fix_rounds + rec.granted:
                wrong(f"the owner is asked about “{one['says']}”, and its last writer said {writer.said.get(one['n'])}")
            if one["kind"] == "part" and left and (why := one["word"].partition(", ")[2]) and why not in rec.result and len(rec.result) < 2300 and rec.result.count(";") < 4:
                wrong(f"the question does not say why the last writer left “{one['says']}”: {rec.result}")
            if review and (saw := review.saw.get(one["n"])) and saw not in rec.result and len(rec.result) < 2300 and rec.result.count(";") < 4:
                wrong(f"the question does not say what the last review saw of “{one['says']}”: {rec.result}")

    def filed_by(self, key):
        """The issues that became of the faults of this one."""
        return [one for one in self.every() if f"The review of {shown(key)} proved it" in self.text(one)]

    def title(self, key):
        return self.linear.find(key)["title"] if self.linear else self.issue(key)["title"]

    def why_closed(self, key, rec, one, wrong):
        way, says = WAYS.fullmatch(one["closed"]), f"point {one['n']} is closed as {one['closed']}"
        merged, state = rec.result.startswith("merged") or rec.phase == "merge" or key in self.by_hand, (way or [""])[0].split(":")[0]
        self.ways[one["kind"], state] += 1
        if not way:
            wrong(says)
        elif state in ("fixed", "not so") and one["by"] != "check" and (key not in self.reviewer or self.reviewer[key].said.get(one["n"]) != state) and \
                (key not in self.by_hand or one["kind"] == "yes" or one["kind"] == "wrong" and (one["blocks"] or state == "not so")):
            wrong(f"{says}, and no review said so")
        elif state == "owner" and key not in self.by_hand and not (one["kind"] in ("part", "yes") and key in self.picked):
            wrong(f"{says}, and the owner did not say so")
        elif state == "filed" and not (merged and one["kind"] == "wrong" and way[3] in self.every()):
            wrong(f"{says}, and there is no such issue")
        elif state == "filed" and not any(fault in one["says"] and fault in self.title(way[3]) for fault in FAULTS):
            wrong(f"{says}, and that one is about something else: {self.title(way[3])}. This is: {one['says']}")
        elif state == "told" and not (merged and (one["kind"] == "look" or one["kind"] == "wrong" and (len(self.filed_by(key)) == 5 or not one["proof"].get("file"))) and
                                      any(one["says"] in (pull["body"] or "") for pull in self.hub.data.pulls.values())):
            wrong(f"{says}, and the pull request does not say it")

    def heard(self, key, rec, now, wrong):
        """What an agent that was heard brought and answered. The runner says that it heard one by the commit it looked at, or by its report."""
        job = self.unheard.get(key)
        if not job or job.mark not in ((rec.reviewed, rec.blocked) if job.role == "review" else (rec.report,)):
            return
        del self.unheard[key]
        for kind, says in job.brings:
            if not any((one["kind"], one["says"]) == (kind, says) and not one["closed"].startswith(("fixed", "not so")) for one in now):
                wrong(f"the {job.role} said “{says}” ({kind}), and it is not on the list")
        if job.role == "write":
            self.last_writer[key] = job
            if found := [one["says"] for one in now if one["by"] == "writer" and (one["kind"], one["says"]) not in self.brought[key]]:
                wrong(f"nobody said this, and it is on the list: {found}")
        if "deny" in job.words and "and a reviewer looks again" in job.given and (head := self.head(job.folder)):  # its brief promised that
            self.denied[key], self.looked_twice[key] = head, self.words_of[key]
            self.ways["denied fault", "looked at again"] += 1
        for n, state in job.said.items():
            one = next(one for one in now if one["n"] == n)
            state = "open" if job.role == "write" and (one["kind"], one["says"]) in job.brings else state  # it named it as left too, in the same words
            if job.role == "review" and one["closed"].split(":")[0] not in (("", "owner", "filed", "told") if state == "open" else (state,)):
                wrong(f"the review said that point {n} is {state}, and it is {one['closed'] or 'open'}")
            if job.role == "write" and "silent" not in job.words and one["by"] != "check" and not one["closed"] and not one["word"].startswith(state):
                wrong(f"the writer said that point {n} is {state}, and the list says “{one['word']}”")

    def follow_tracker(self):
        """Linear's own link with GitHub closes an issue when its pull request merges."""
        if self.linear and self.dice.random() < 0.5:
            for ref in self.hub.merges:
                key = ref.removeprefix("pushboat/")
                if key in self.every() and not self.over(key) and key not in self.ended:
                    self.ended.add(key)
                    self.linear.move(key, "Done", by="GitHub")

    def merged(self, key):
        self.say(f"  {key} MERGED")
        if key in self.by_hand:
            return
        runs = self.said_by[key]
        review = next((one for one in reversed(runs) if one[0] == "review"), None)
        if self.settings.merge == "ask" and key not in self.yes:
            raise Wrong(f"{key} merged and the owner approves every merge")
        if key in self.held_at:
            raise Wrong(f"{key} merged while the owner holds it")
        if not review:
            raise Wrong(f"{key} merged with no review")
        words, at = set(review[1]), review[2]
        if words & {"block", "unanswered", "mute", "die", "limit"}:
            raise Wrong(f"{key} merged after a review that said {words}")
        if any(role == "write" and when > at for role, _, when, _ in runs):
            raise Wrong(f"{key} merged with work that came after its review")

    # ---- what goes wrong
    def restart(self):
        self.say("restart")
        self.world.history.db.close()
        self.boot()

    def damage(self):
        name, how = self.dice.choice((*memory.FILES[:3], "line.json")), self.dice.choice(list(HOW))
        path = settings.project() / name
        if path.exists() and memory.copies(settings.project()):
            self.say(f"{name} is {how}")
            HOW[how](path)
            self.restart()
            # the list is as the newest copy has it, and so is what the owner said
            records = self.world.runner.records
            self.lists = {key: (rec.first, json.loads(json.dumps(rec.points))) for key, rec in records.items()}
            self.agreed = defaultdict(set, {key: {(one["kind"], one["says"]) for one in rec.points if one["closed"] == "owner"} for key, rec in records.items()})
            self.unheard, self.picked, self.denied, self.looked_twice, self.last_writer = {}, {}, {}, {}, {}
            self.limited.clear()
            for job in self.reviewer.values():
                job.saw = {}
            self.half_heard(self.jobs.values())

    def hurt(self):
        """One entry in the list of open points of one issue is broken. The others go on, and so does this one, with a new review when a point is lost."""
        path = settings.project() / "lanes.json"
        box = json.loads(path.read_text()) if path.exists() else {}
        if not (found := [one for one in box.values() if one.get("points")]):
            return
        one = self.dice.choice(found)
        point = self.dice.choice(one["points"])
        how = self.dice.choice(("a word", "no proof", "no number", "no list", "the same number"))
        self.say(f"the list of {one['key']} is hurt: {how}")
        if how == "a word":
            one["points"].insert(0, "x")
        elif how == "no list":
            one["points"] = None
        else:
            point.update({"no proof": {"proof": None}, "no number": {"n": None}, "the same number": {"n": one["points"][0]["n"]}}[how])
        path.write_text(json.dumps(box))
        self.restart()
        rec = self.world.runner.records[one["key"]]
        self.lists[rec.key] = rec.first, json.loads(json.dumps(rec.points))
        self.agreed[rec.key] = {(one["kind"], one["says"]) for one in rec.points if one["closed"] == "owner"}
        for gone in (self.unheard, self.picked, self.denied, self.looked_twice, self.last_writer):
            gone.pop(rec.key, None)
        if rec.key in self.reviewer:
            self.reviewer[rec.key].saw = {}
        self.half_heard([job for job in self.jobs.values() if job.key == rec.key])

    def half_heard(self, jobs):
        """The list changed while these were at work, so an answer of theirs for a number that is gone settles nothing."""
        for job in jobs:
            there = [one["n"] for one in self.points(job.key)]
            job.listed, job.words = {n: about for n, about in job.listed.items() if n in there}, [word for word in job.words if word != "deny"]

    def killed(self, cuts=CUTS):
        """The program is gone in the middle of a step, just before or after something it writes."""
        cut, when, nth = self.dice.choice(cuts), self.dice.choice(("before", "after")), self.dice.randint(1, 4)
        owner, name = {"lanes": lanes, "settings": settings, "memory": memory, "host": self.world.host}[cut.split(".")[0]], cut.split(".")[1]
        real, left = getattr(owner, name), [nth]

        def call(*args, **more):
            left[0] -= 1
            if not left[0] and when == "before":
                raise Killed
            found = real(*args, **more)
            if not left[0]:
                raise Killed
            return found
        self.say(f"killed {when} {cut} number {nth}")
        before = len(self.hub.merges)
        with mock.patch.object(owner, name, call):
            try:
                self.step()
                return
            except Killed:
                for ref in self.hub.merges[before:]:
                    self.merged(ref.removeprefix("pushboat/"))
        self.restart()

    def main_moves(self, name=""):
        name = name or self.dice.choice(("news.txt", "shared.txt"))
        self.say(f"main changes {name}")
        self.commit_main(name, f"{self.now} {self.dice.random()}\n")

    def github_goes(self):
        self.hub.offline = not self.hub.offline
        self.say("GitHub is " + ("away" if self.hub.offline else "back"))

    def pause(self):
        on = not self.world.paused()
        self.world.set_pause(on)
        self.say("paused" if on else "goes on")

    def sleep(self):
        self.say("the Mac sleeps")
        self.now += timedelta(hours=self.dice.choice((1, 9)))

    def pull_ends(self):
        self.hub.follow()
        pulls = [p for p in self.hub.data.pulls.values() if p["state"] == "open"]
        if not pulls or self.hub.offline:
            return
        pull = self.dice.choice(pulls)
        self.end_pull(pull, pull["mergeable"] == "MERGEABLE" and self.dice.random() < 0.5)

    def end_pull(self, pull, merge):
        """The owner ends a pull request on GitHub, of one change or of a group."""
        key, group = pull["ref"].removeprefix("pushboat/"), pull["ref"].startswith("pushboat-line/")
        self.say(f"the owner {'merges' if merge else 'closes'} the pull request of {key} on GitHub")
        path = f"repos/larkspur/birdlist/pulls/{pull['number']}"
        if not merge:
            return self.world.owner.call("PATCH", path, {"state": "closed"})
        inside = [p["ref"].removeprefix("pushboat/") for p in self.hub.data.pulls.values() if p is pull or group and p["state"] == "open" and self.hub.holds(pull["sha"], p["sha"])]
        with suppress(Refused):
            self.world.owner.call("PUT", f"{path}/merge", {"sha": pull["sha"], "merge_method": "merge" if self.hub.data.merge_methods["allow_merge_commit"] else "squash"})
            self.by_hand |= set(inside)
            self.hub.groups = self.hub.groups[:-1] if group else self.hub.groups  # only the groups of the program are counted

    def closes_now(self):
        """A person closes the pull request of one change of a group in the moment before the merge, after GitHub was read the last time."""
        group = self.world.line.group
        if group and self.closing in group["keys"] and len(group["keys"]) > 1 and group["passed"]:
            pull = next((p for p in self.hub.data.pulls.values() if p["ref"] == f"pushboat/{self.closing}" and p["state"] == "open"), None)
            self.closing = ""
            if pull:
                self.troubled_by["a pull request closed at the merge"] += 1
                self.end_pull(pull, merge=False)

    def falls_silent(self):
        """Two agents, one after the other, write nothing any more and do not end."""
        self.silent_next = 2

    def silence(self):
        if self.silent_next and (jobs := [job for job in self.jobs.values() if job.role != "check" and "hang" not in job.words]):
            job, self.silent_next = self.dice.choice(jobs), self.silent_next - 1
            job.words, job.ends = [*job.words, "hang"], self.now + timedelta(days=99)
            self.troubled_by["an agent that falls silent"] += 1
            self.say(f"the {job.role} of {job.key} falls silent")

    def nothing_works(self):
        """For a while GitHub starts no test or takes no push, or this Mac cannot make the folder of the line. Main moves, so finished changes meet that."""
        what = self.dice.choice(("no_test_until", "no_test_until", "no_push_until") if self.on_github else ("no_folder_until", "no_folder_until", "no_push_until"))
        setattr(self, what, self.now + timedelta(minutes=45))
        self.forgets = what == "no_test_until" and self.dice.random() < 0.5
        self.troubled_by["GitHub that forgets what it was sent" if self.forgets else what.removesuffix("_until").replace("_", " ")] += 1
        self.say(f"{what} {getattr(self, what):%H:%M}")
        self.main_moves("news.txt")

    def issue_closed(self):
        open_ = [k for k in self.keys if not self.over(k)]
        if len(open_) > 1:
            key = self.dice.choice(open_)
            self.end_issue(key, "Canceled")

    def end_issue(self, key, state):
        self.say(f"a person closes issue {key}: {state}")
        self.linear.move(key, state) if self.linear else self.issue(key).update(state="CLOSED", reason="COMPLETED" if state == "Done" else "NOT_PLANNED")

    def a_person_objects(self):
        """Somebody asks for a change in a pull request, or takes that back. GitHub then does not merge it."""
        pulls = [p for p in self.hub.data.pulls.values() if p["state"] == "open" and not p["ref"].startswith("pushboat-line/")]
        if pulls:
            pull = self.dice.choice(pulls)
            pull["blocked"] = "" if pull.get("blocked") else "Changes were requested by a person with write access"
            self.say(f"a person {'objects to' if pull['blocked'] else 'accepts'} {pull['ref']}")

    def somebody_pushes(self, ref=""):
        """The owner adds a commit to the branch on GitHub, also while an agent works on it."""
        self.hub.follow()
        refs = [p["ref"] for p in self.hub.data.pulls.values() if p["state"] == "open" and ref in ("", p["ref"])]
        if refs and not self.hub.offline:
            ref = self.dice.choice(refs)
            self.say(f"somebody pushes to {ref}")
            self.commit_main("by-hand.txt", f"{self.now} {self.dice.random()}\n", branch=ref)

    # ---- the owner
    def questions(self):
        belt = Belt(settings.home(), self.world, self.now, settings.project()).state["units"]
        return {key: one["ask"] for key, one in belt.items() if one.get("ask") and one["waiting_on"] == "owner" and key in self.every() and not self.over(key)}

    def answer(self, key, word, kind=""):
        self.say(f"the owner says {word} to {kind or 'the issue'} {key}")
        self.sent_back[key] += word == "start" and not self.wild
        self.limited.discard(key)
        if word == "start" and kind == "merge":
            self.write_comment(key, f"Please change it. {self.now}")
            self.limited.add(key)
        elif word == "pick" and kind not in ("merge", "part", "push"):
            self.words_of[key] += 1  # their choice goes to the next writer
        if word in ("park", "stop"):
            self.held_at[key] = self.now
        else:
            self.held_at.pop(key, None)
        if word == "pick":  # also while the damaged list waits for GitHub to be compared, and has no record of it
            rec = self.world.runner.records.get(key)
            self.picked[key] = (rec.asked, {(one["kind"], one["says"]) for one in rec.points if not one["closed"] and one["kind"] in ("part", "yes")}) if rec else ("", set())
        if word == "pick":
            self.yes[key] = self.now
            if self.picked.get(key, ("", ()))[1] and self.dice.random() < 0.6 and not self.hub.offline:  # so that a review comes after the answer
                self.main_moves("shared.txt") if self.dice.random() < 0.3 else self.somebody_pushes(f"pushboat/{key}")
        elif word != "park":
            self.yes.pop(key, None)
        self.taken.discard(key)
        self.world.put_answer(Answer(key, word, at=self.now, due=self.now))

    def owner_acts(self):
        asked = self.questions()
        if asked and self.dice.random() < 0.75:
            key = self.dice.choice(sorted(asked))
            kind = asked[key]["kind"]
            words = [word for _, word in buttons(kind)]
            if key not in self.held_at:
                return self.answer(key, self.dice.choice(words), kind)
            return self.answer(key, "back")
        mine = [k for k in self.keys if not self.over(k)]
        if not mine:
            return
        key, rec = self.dice.choice(mine), None
        rec = self.world.runner.records.get(key)
        if key in self.held_at:
            self.answer(key, "back")
        elif rec and rec.active:
            word = self.dice.choice(("take", "throw")) if rec.pr and self.dice.random() < 0.5 else "stop"
            self.troubled_by["taken back with a pull request"] += word != "stop"
            self.answer(key, word)
        elif rec and rec.started and self.dice.random() < 0.3:
            self.answer(key, "throw")
            self.answer_later = key
        else:
            self.write_comment(key, "By the way, thank you.")

    def group_trouble(self, group):
        """Something happens to a group while it is tested."""
        key, name = self.dice.choice(sorted(group["keys"])), group["name"]
        pulls = {p["ref"]: p for p in self.hub.data.pulls.values() if p["state"] == "open"}
        what = self.dice.choice(("stop", "push", "push to the group", "main", "close", "merge", "object", "kill", "damage", "close a change", "close a change", *["nothing works"] * 4))
        self.say(f"trouble with {name}, which has {sorted(group['keys'])}: {what}")
        self.troubles[what] += 1
        if what == "stop" and key in self.keys and key not in self.held_at:
            self.answer(key, "stop")
        elif what in ("push", "push to the group"):
            self.somebody_pushes(name if what == "push to the group" else f"pushboat/{key}")
        elif what == "main":
            self.main_moves()
        elif what in ("close", "merge") and name in pulls:
            self.end_pull(pulls[name], merge=what == "merge")
        elif what == "object" and f"pushboat/{key}" in pulls:
            pulls[f"pushboat/{key}"]["blocked"] = "Changes were requested by a person with write access"
        elif what == "close a change":
            self.closing = key
        elif what == "nothing works":
            self.nothing_works()
        elif what == "kill":
            self.killed(("lanes.push", "lanes.at_commit", "host.open_pull_request", "host.merge", "host.drop", "settings.write_kept", "lanes.join"))
        elif what == "damage":
            (settings.project() / "line.json").write_text(self.dice.choice(("", "{", "{}", '{"group": 5}')))
            self.restart()

    def anything(self):
        what = {self.owner_acts: 10, self.restart: 3, self.damage: 2, self.hurt: 1, self.killed: 5, self.main_moves: 4, self.github_goes: 3, self.pause: 1, self.sleep: 1,
                self.pull_ends: 2, self.issue_closed: 1, self.somebody_pushes: 2, self.a_person_objects: 1, self.nothing_works: 5, self.falls_silent: 3}
        self.dice.choices(list(what), list(what.values()))[0]()

    def something_happens(self):
        """Seen from outside, with nothing that the program says of itself: an agent or a test is at work, or a commit, a merge or an answer came."""
        tests = [sha for sha, runs in self.hub.data.checks.items() if runs[0]["status"] != "completed"]
        seen = [git(self.bare, "for-each-ref", "--format=%(objectname)"), len(self.hub.merges), self.counts.total(), len(self.world.pending())]
        if any("hang" not in job.words for job in self.jobs.values()) or tests or seen != self.last_seen or self.world.allowance():
            self.last_seen, self.moved_at = seen, self.now
        left = [key for key in self.every() if not self.over(key)]
        still = 3 * STILL if any(self.hub.ref(f"pushboat/{key}") in self.forgotten for key in left) else STILL  # GitHub is asked again after an hour, and then after two
        if self.now - self.moved_at > still and left:
            records = self.world.runner.records
            raise Wrong(f"nothing at all happened for {still}: {[(key, records[key].phase, records[key].result) for key in left if key in records]}")

    # ---- the day
    def come_together(self):
        """A quiet beginning, in which some changes are finished while the merge line is at a test that takes long."""
        self.wild, self.jam, records = False, True, self.world.runner.records
        for _ in range(25):
            if sum(rec.active and rec.phase == "merge" for rec in records.values()) > 3 and self.pair.keys() <= {key for key, rec in records.items() if rec.phase == "merge"}:
                break
            self.step(4)
        self.wild, self.jam = True, False
        for job in self.jobs.values():
            job.ends = self.now if job.key == "line" else job.ends
        if group := self.world.line.group:
            self.tests_end[group["commit"]] = self.now
        if self.dice.random() < 0.3:
            self.a_person_objects()

    def lanes_stand_still(self):
        """A quiet beginning, in which the agents of all lanes fall silent one after the other, and other issues wait for these lanes."""
        self.wild, self.silent_next = False, self.settings.lanes
        for _ in range(13):
            self.step(4)
        self.wild, self.silent_next = True, 0

    def day(self):
        if self.crowded:
            self.come_together()
        elif self.dice.random() < 0.4:
            self.lanes_stand_still()
        for _ in range(WILD):
            group = self.world.line.group
            if group and len(group["keys"]) > 1 and not self.hub.offline:  # one trouble for most groups, so that some get to their merge
                if group["name"] not in self.troubled and self.dice.random() < 0.3:
                    self.troubled.add(group["name"])
                    self.group_trouble(group)
            elif self.dice.random() < 0.45:
                self.anything()
            self.step()
        self.wild, self.hub.offline = False, False
        for pull in self.hub.data.pulls.values():
            pull["blocked"] = ""
        self.world.set_pause(False)
        self.say("---- from here nothing goes wrong")
        self.moved_at, self.last_seen, rest, faults = self.now, None, Counter(), 0
        self.no_push_until, self.no_folder_until, self.closing, self.silent_next = None, None, "", 0  # GitHub that starts no test comes back by itself
        for number in range(CALM):
            if all(self.over(k) for k in self.every()):
                break
            asked, units = self.questions(), {u.key: u for u in self.world.last_units}
            if number == 6 and self.by_person:
                self.end_issue(self.by_person, "Done")
            for key in self.every():
                if self.over(key) or any(a.key == key for a in self.world.pending()):
                    continue
                parked = key in self.held_at or key in units and units[key].held and key not in asked
                if parked:
                    self.answer(key, "back")
                elif key in asked:
                    kind = asked[key]["kind"]
                    self.answer(key, "pick" if kind == "dropped" or kind == "part" and (self.dice.random() < 0.5 or rest[key] > 1) else buttons(kind)[0][1], kind)
                    rest[key] += kind == "part"  # nobody has the rest built again and again while each reviewer finds a new part
                elif self.taken_back(key):
                    faults += (filed := self.is_filed(key))
                    self.answer(key, "ready") if not filed or faults <= MARKED else self.end_issue(key, "Canceled")
            self.step(4)
            self.something_happens()
            for key in self.every():
                runs = sum(self.counts[key, role, False] for role in ("write", "review", "cause"))
                if runs > MOST_RUNS + 4 * self.sent_back[key]:
                    raise Wrong(f"{key} had {runs} agents and goes round and round")
        else:
            left = {k: (self.state(k), self.world.runner.records.get(k) and (self.world.runner.records[k].phase, self.world.runner.records[k].result))
                    for k in self.every() if not self.over(k)}
            raise Wrong(f"not over after {CALM} quiet steps: {left}, asked {[(k, a['kind']) for k, a in self.questions().items()]}")
        self.step(4)
        self.step(4)
        merges = Counter(self.hub.merges)
        if twice := [ref for ref, n in merges.items() if n > 1]:
            raise Wrong(f"merged more than once: {twice}")
        if held := lanes.holders():
            raise Wrong(f"lanes still held: {held}")
        if left := git(self.bare, "for-each-ref", "--format=%(refname)", "refs/heads/pushboat-line"):
            raise Wrong(f"branches of the merge line are left: {left}")
        if unmarked := [ref for ref in merges if not any(p["merged"] for p in self.hub.data.pulls.values() if p["ref"] == ref)]:
            raise Wrong(f"GitHub does not show these as merged: {unmarked}")
        for group in self.hub.groups:
            self.ways["groups", len(group)] += 1
        for what, n in self.troubles.items():
            self.ways["trouble", what] += n
        self.troubled_by["a status that comes late"] += bool(self.reports_after)
        for what, n in self.troubled_by.items():
            self.ways["met", what] += n
        for what in ("its test failed", "GitHub refused it"):  # with more than one change in it
            self.ways["trouble", what] += len(re.findall(rf"the test of [^:]* and [^:]* in the merge line is over: {what}", self.log()))
        if self.jobs:
            raise Wrong(f"agents still at work: {[j.key for j in self.jobs.values()]}")
        return self.log()

    def taken_back(self, key):
        """Out of ready by `throw`, so the owner puts it back."""
        if self.linear:
            return self.state(key) in ("backlog", "triage")
        return not {"ready", "in-progress", "needs-you"} & set(self.issue(key)["labels"])


def walk(seed, tell=False):
    """"" when that day ends well, else what went wrong."""
    with tempfile.TemporaryDirectory() as tmp:
        s = None
        try:
            s = Walk(tmp, seed, tell)
            log = s.day()
            bad = [line.split("\t", 1)[-1] for line in log.splitlines() if re.search(r"the \w+ step failed|could not move it|could not stop it", line)
                   and "is not answering" not in line]
            return seed, "", bad[:3], s.ways
        except Exception as e:
            told = f"{type(e).__name__}: {e}\n{''.join(traceback.format_exception(e)[-3:])}" if not isinstance(e, Wrong) else str(e)
            return seed, f"{told}\n" + "\n".join((s.events if s else [])[-45:]) + "\n" + (s.log()[-3500:] if s else ""), [], Counter()
        finally:
            if s:
                s.close()


def main(many=100, first=0):
    if many == 1:
        _, wrong, bad, _ = walk(first, tell=True)
        print(wrong or f"day {first} ends well", bad or "")
        return bool(wrong)
    began, wrong, odd, ways = time.time(), {}, Counter(), Counter()
    with pool(int(os.environ.get("WIDE", 0)) or 8) as workers:
        for seed, said, bad, settled in workers.map(walk, range(first, first + many), chunksize=2):
            ways += settled
            if said:
                wrong[seed] = said
            for line in bad:
                odd[re.sub(r"[0-9a-f]{7,40}|\d+", "N", line)[:170]] += 1
    kinds = defaultdict(list)
    for seed, said in wrong.items():
        if where := os.environ.get("WALK_OUT"):
            Path(where, f"day-{seed}.txt").write_text(said)
        kinds[re.sub(r"[A-Z]*-?\d+", "N", said.split("\n")[0])[:150]].append(seed)
    for kind, seeds in sorted(kinds.items(), key=lambda one: -len(one[1])):
        print(f"{len(seeds):4} {kind}   days {seeds[:8]}")
    for line, n in odd.most_common(12):
        print(f"  odd {n:4} {line}")
    print("points settled: " + ", ".join(f"{kind} {way} {n}" for (kind, way), n in sorted(ways.items()) if kind not in ("groups", "trouble", "met")))
    print("the days met: " + ", ".join(f"{what} {n}" for (kind, what), n in sorted(ways.items()) if kind == "met" and n))
    print("groups merged: " + (", ".join(f"{n} of {size}" for (kind, size), n in sorted(ways.items()) if kind == "groups") or "none")
          + "; while a group was tested: " + ", ".join(f"{what} {n}" for (kind, what), n in sorted(ways.items()) if kind == "trouble"))
    print(f"{many - len(wrong)} of {many} days end well, {time.time() - began:.0f} s")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main(*map(int, sys.argv[1:3])))
