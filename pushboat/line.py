"""The merge line. A finished change is no work in a lane: it leaves its lane and stands here, and everything about its merge is decided here.

The line is no list of its own. It is the records in the phase `merge`: what the owner approved first, then in the order in which they came.
When it is free, it takes the first one, and then each next one that goes together with those before it. They are a group. It is tested one
time, as exactly the tree that the main branch then gets, and merged with one pull request. One change alone is a group of one, on the
branch that it has. Nothing is ever forced, and no branch of a change is rewritten.

`line.json` holds the group under way. It can be lost: then a group is formed anew, and what the old one left on GitHub is taken away."""
from __future__ import annotations

import json
import re

from pushboat import LINE, agent, lanes, settings
from pushboat.github import Refused
from pushboat.page import state as page
from pushboat.runner import CRASHES, ERRORS, MOMENT, NO_NEED, again, tried
from pushboat.shapes import Proof, shown

MOST = 5  # changes in one group
KEPT = {"name", "keys", "main", "commit", "pr", "sent", "here", "test", "cuts", "again", "passed", "errors"}
# What GitHub says when something moved in that second. Any other no to a group comes from a rule of the project.
MOVED = re.compile(r"was modified|try (the merge )?again|out of date|not up to date|not mergeable|is closed", re.I)
# And when one of the statuses that it asks for is not there yet. One that failed is something else
NOT_YET = re.compile(r"\A(?=.*status check)(?!.*\bfail).*\b(expected|pending|queued|in progress)\b", re.I | re.S)
# Every call of its step that writes. The tests kill the program just before and after each.
CUTS = ("lanes.update", "lanes.merge_main", "lanes.push", "host.open_pull_request", "lanes.at_commit", "agent.spawn", "host.merge", "host.drop")
MERGED = "it is merged"
ITS_TURN = "it had its turn"  # one that GitHub still keeps waiting, which is written down one time
TWICE = 2  # groups in a row that failed for nothing, before there are no more
OFTEN = 5  # tests in a row that are worth nothing because the main branch moved, before the owner hears of it


class Line:
    def __init__(self, world):
        self.w, self.path = world, settings.project() / "line.json"
        # alone: the changes of a group that failed, which are tested one at a time. rules: what the project says about a merge. against: how many groups in a
        # row failed under these rules though nothing was wrong with any change in them. moved: how many tests in a row the main branch made worthless
        # aside: {key: {"at", "tell"}} of the changes that GitHub keeps waiting. All others go before them. at: when it was put there, or had its last turn
        self.box = {"group": None, "number": 0, "alone": [], "rules": "", "against": 0, "moved": 0, "aside": {}}
        try:
            kept = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            kept = None
        if isinstance(kept, dict) and isinstance(group := kept.get("group") or dict.fromkeys(KEPT), dict) and KEPT <= set(group):
            self.box.update({name: kept[name] for name in self.box if name in kept})
        self.wait = None  # the Proof of what the group waits for, made new at each step
        self.not_yet, self.order = (), []  # and the keys of the line, as they stand after it

    @property
    def group(self):
        """{"name": the issue of a group of one, or the branch of a larger one, "keys": {key: its commit}, "main": the commit that is in it, "commit": what
        is tested and merged, "pr", "sent": when GitHub got it, "here": whether this Mac tests it, "test": {"began", "place", "asleep"} of the run here,
        "cuts": runs that were cut off, "again": whether it runs once more, "passed": when it passed, "errors": {step: how often it failed in a row}}"""
        return self.box["group"]

    @property
    def many(self):
        return len(self.group["keys"]) > 1

    def save(self):
        settings.write_kept(self.path, json.dumps(self.box))

    def members(self):
        records = self.w.runner.records
        return [records[key] for key in self.group["keys"] if key in records]

    def waiting(self):
        """The finished changes in their order, those of the group too. One whose commit is in the main branch is merged already."""
        runner, aside = self.w.runner, self.box["aside"]
        found = [rec for rec in runner.records.values() if rec.active and rec.phase == "merge" and runner.head(rec) and not runner.is_in(rec)]
        return sorted(found, key=lambda rec: (aside[rec.key]["at"] if rec.key in aside else 0, not runner.approved(rec), rec.since, rec.key))

    # ---- one step
    def step(self, now, not_yet=()):
        """not_yet: the issues for which the owner pressed something that is not carried out yet. Nothing with one of them merges."""
        self.wait, self.not_yet = None, not_yet
        self.order = [rec.key for rec in self.waiting()]
        self.box["aside"] = {key: kept for key, kept in self.box["aside"].items() if key in self.order}
        self.tidy()
        if self.group and (why := self.broken_up()):
            self.give_up(why, now)
        if not self.group:
            self.form(now)
        if self.group:
            self.go_on(now)
        if not self.group:  # it merged or went apart, so the next one begins
            self.form(now)
        self.order = [rec.key for rec in self.waiting()]

    def tidy(self):
        """Takes away what a group that is over left on GitHub, also one that nobody here remembers."""
        for name in lanes.line_branches():
            if not self.group or name != self.group["name"]:
                try:
                    self.w.host.drop(name)
                except Refused as e:
                    self.w.said_once("line", f"could not remove the branch {name}: {e}")
                lanes.forget(name)

    def broken_up(self):
        """Why the group is no group any more, or ""."""
        group, runner = self.group, self.w.runner
        if lanes.head(group["commit"]) and lanes.is_ancestor(group["commit"], f"refs/heads/{runner.main}"):
            return MERGED
        for key, commit in group["keys"].items():
            rec = runner.records.get(key)
            if not rec or not rec.active or rec.phase != "merge":
                return f"{shown(key)} left it"
            if runner.head(rec) != commit:
                return f"{shown(key)} has another commit"
        return "" if lanes.head(f"refs/heads/{runner.main}") == group["main"] else "the main branch moved"

    def give_up(self, why, now, alone=False):
        """The group is over. alone: its changes are tested one at a time from now on."""
        group = self.group
        if run := self.run():
            agent.stop(run)
        for rec in self.members():
            if rec.active and rec.phase == "merge":
                self.w.runner.span(rec, "", now)
        if why not in (MERGED, ITS_TURN):
            self.w.record("-", f"the test of {page.and_list([shown(key) for key in group['keys']])} in the merge line is over: {why}")
        self.box["alone"] = [*self.box["alone"], *group["keys"]] if alone else self.box["alone"]
        self.box["moved"] = self.box["moved"] + 1 if why == "the main branch moved" and group["sent"] else 0
        if self.box["moved"] == OFTEN:
            self.w.notify("Your main branch moves faster than your tests", "Pushboat merges only what was tested with the newest main branch. It goes on when no commit comes in for as long as one test takes.")
        self.box["group"] = None
        self.save()

    # ---- the group is formed
    def form(self, now):
        """Looks at each change that waits, with the main branch as it is now, and begins with the first ones. A conflict, a new commit or a question takes one out
        of the line."""
        runner = self.w.runner
        if not self.waiting():
            return
        runner.fetch()
        for rec in self.waiting():
            runner.advance(rec, now)
        waiting = self.waiting()
        self.count_alone([rec.key for rec in waiting])
        waiting = [rec for rec in waiting if rec.key not in self.not_yet and "merge" not in rec.errors]  # one that could not be looked at is looked at again first
        if waiting:
            runner.attempt(waiting[0], now, lambda: self.begin(waiting, now), "update")

    def count_alone(self, waiting):
        """A change of a group that failed is tested alone. When it leaves the line and is not merged, that group did not fail for nothing."""
        gone = [self.w.runner.records.get(key) for key in self.box["alone"] if key not in waiting]
        if any(rec and rec.result != "merged" and not (rec.active and rec.phase == "merge") for rec in gone):
            self.box["against"] = max(0, self.box["against"] - 1)
        self.box["alone"] = [key for key in self.box["alone"] if key in waiting]

    def begin(self, waiting, now):
        """Takes the first change that waits, and each next one that goes together with those before it."""
        runner, main = self.w.runner, lanes.head(f"refs/heads/{self.w.runner.main}")
        keys, commit = self.together(waiting, main)
        group = {**dict.fromkeys(KEPT), "main": main, "sent": 0, "passed": 0, "cuts": 0, "again": False, "here": not self.w.host.has_checks(), "errors": {}}
        if len(keys) > 1:
            self.box["number"] = 1 + max([self.box["number"], *(int(name.removeprefix(LINE)) for name in self.w.prs if name.startswith(LINE))])
            group.update(name=f"{LINE}{self.box['number']}", keys=keys, commit=commit, pr=0)
        else:
            rec = waiting[0]
            if runner.bring_main(rec):
                return
            commit = runner.head(rec)
            group.update(name=rec.key, keys={rec.key: commit}, commit=commit, pr=rec.pr)
            if rec.key in self.box["aside"]:
                self.box["aside"][rec.key]["at"] = now.timestamp()
            if rec.checked == commit == lanes.head(f"refs/remotes/origin/{lanes.branch(rec.key)}"):
                group["sent"] = group["passed"] = now.timestamp()  # the main branch did not move since its test
        self.box["group"], self.wait = group, Proof("moment", "", now.timestamp() + MOMENT)
        self.save()

    def together(self, waiting, main):
        """({key: commit}, the commit that holds them all and the main branch). With one or none of them, the first goes alone."""
        keys, commit = {}, main
        if len(waiting) < 2 or not self.may_group() or self.apart(waiting[0]):
            return keys, commit
        for n, rec in enumerate(waiting):
            head = self.w.runner.head(rec)
            if len(keys) < MOST and not (n and self.apart(rec)) and (joined := lanes.join(commit, head, f"Merge {lanes.branch(rec.key)} into the merge line")):
                keys[rec.key], commit = head, joined
        return keys, commit

    def apart(self, rec):
        """Whether this change is in no group of two or more: one that failed did not say whose fault it was, or GitHub has something against this one or keeps it waiting."""
        return rec.key in self.box["alone"] or rec.key in self.box["aside"] or self.w.runner.for_github(rec) or self.w.host.blocked(rec.pr)

    def may_group(self):
        """Not in a project that allows no merge commits. And not after GitHub refused a group, or two in a row failed for nothing, until the rules change."""
        ways, rules = self.w.host.merge_rules()
        if rules != self.box["rules"]:
            self.box.update(rules=rules, against=0)
        return "merge" in ways and self.box["against"] < TWICE

    # ---- its test and its merge
    def go_on(self, now):
        """Its next steps, each as soon as the one before it is over. One that fails three times in a row ends a larger group, and for one change alone its run."""
        for step, do in (("push", self.send), ("test", self.test), ("merging", self.merge)):
            if (found := self.attempt(step, now, do)) is not True:
                self.wait = found
                return self.held(found, now) if found and found.kind == "hold" and found.tell else None

    def held(self, found, now):
        """GitHub keeps this change waiting, and nobody can say for how long. So it keeps its place only while no other change can use it: one that GitHub does
        not keep waiting goes at once, and those that it does have their turns. A larger group never comes here: it goes apart first."""
        rec, runner, aside = self.members()[0], self.w.runner, self.box["aside"]
        if runner.overdue(rec, now):
            runner.attempt(rec, now, lambda: runner.ask_again(rec, now), "check")
            return self.give_up("GitHub is asked again", now)
        others, mine = [one.key for one in self.waiting() if one is not rec], aside.get(rec.key)
        if set(others) - set(aside) or others and (not mine or now.timestamp() >= mine["at"] + MOMENT):
            aside[rec.key] = {"at": now.timestamp(), "tell": found.tell}
            self.give_up("GitHub keeps it waiting, so the others go first" if not mine else ITS_TURN, now)

    def attempt(self, step, now, do):
        """True when this step is over. Else what the group waits for, or None."""
        if not self.many:
            return self.w.runner.attempt(self.members()[0], now, lambda: do(now), step)
        errors, before = self.group["errors"], dict(self.group["errors"])
        found, error = tried(errors, step, lambda: do(now))
        if error:
            self.w.record("-", f"the {step} step of the merge line failed: {error}")
            found = self.failed("error", "", now) if errors[step] >= ERRORS else again(now)
        if errors != before:
            self.save()
        return found

    def send(self, now):
        """GitHub gets the commit that is tested, when it does not have it."""
        group, runner = self.group, self.w.runner
        if group["sent"]:
            return True
        if self.many:
            try:
                runner.push_commit(group["name"], group["commit"])
                group["pr"] = self.w.host.open_pull_request(group["name"], *self.words())
            except (lanes.LaneError, Refused) as e:
                return self.refused(str(e), now)
            group["sent"] = now.timestamp()
        else:
            rec = self.members()[0]
            if lanes.head(f"refs/remotes/origin/{lanes.branch(rec.key)}") != group["commit"]:
                runner.push(rec, group["commit"])
            runner.went_out(rec, group["commit"], now)
            group["sent"] = rec.sent
        self.save()
        self.w.wrote()
        return True

    def test(self, now):
        group = self.group
        if group["passed"]:
            return True
        word, said, untested = self.test_here(now) if group["here"] else self.test_there(now)
        if word == "here":
            group["here"] = True
            self.save()
            word, said, untested = self.test_here(now)
        if isinstance(word, Proof):
            return word
        if word != "pass":
            return self.failed(word, said, now)
        if not self.many:
            self.w.runner.tested(self.members()[0], group["commit"], said, untested)
        group.update(passed=now.timestamp(), test=None)
        self.save()
        return True

    def words(self):
        """The title and the text of a group's pull request. It names the pull requests, which GitHub links. A title of an issue is only quoted: words
        like "Fix #12" in it would close that issue, and a name would call a person."""
        pulls = [f"#{rec.pr}" for rec in self.members()]
        rows = "\n".join(f"- #{rec.pr} `{rec.title.replace('`', chr(39))}`" for rec in self.members())
        return f"Merge {page.and_list(pulls)}", (f"These changes passed their own tests and reviews. Pushboat tests them together here, one time, and then merges this pull request. "
                                                 f"GitHub marks each of them as merged.\n\n{rows}\n")

    def paths(self):
        """The files that the group changes."""
        return {path for key in self.group["keys"] for path in lanes.changes(key, self.w.runner.main)}

    def test_there(self, now):
        """The test on GitHub, as Runner.github_says tells it, with a Proof in place of the word while it is not over."""
        group, runner = self.group, self.w.runner
        pull, paths = self.w.pull(group["name"]), self.paths()
        if self.many and pull and pull.number == group["pr"] and pull.state == "CLOSED":
            return "closed", "", ""
        word, said, untested = runner.github_says(pull, paths, group["sent"], now) if pull and pull.head == group["commit"] else ("none", "", "")
        if word in ("waiting", "expected", "none"):
            waits = runner.waits_there(word, pull, group["commit"], paths, group["sent"], now, group["name"] in self.box["aside"])
            if waits and not (self.many and waits.kind == "hold"):  # a group goes apart then. Its changes show if it is GitHub, or only the group
                self.box["against"] = 0 if waits.kind == "hold" else self.box["against"]
                self.show(now, 0)
                return waits if word == "expected" or waits.kind == "hold" else waits._replace(says=""), "", ""
        return word, said, untested

    def show(self, now, place):
        """Its test, as a step of each change in it."""
        others = {key: [shown(one) for one in self.group["keys"] if one != key] for key in self.group["keys"]}
        for rec in self.members():
            if self.w.runner.span(rec, "c", now, slot=place, note="In the merge line" + (f", with {page.and_list(others[rec.key])}" if self.many else "")):
                self.w.runner.save()

    # ---- the test on this Mac, in a folder that is kept for the line
    def folder(self):
        return lanes.lanes_here() / "line"

    @staticmethod
    def transcript(test):
        return settings.home() / "runs" / f"line-{test['began']:.0f}-0-check.jsonl"

    def run(self):
        """The test under way on this Mac, or None. The page and the reader of this Mac ask it too, on threads of their own."""
        group = self.group
        test = group and group["test"]
        return agent.find(self.transcript(test)) if test else None

    def stop(self):
        """Ends the test under way on this Mac. It is made again when Pushboat runs again."""
        if run := self.run():
            agent.stop(run)
            self.group["test"] = None
            self.save()

    def wants_place(self):
        """Whether its test waits for a place on this Mac. It goes before the tests of the lanes, because finished changes wait for it."""
        return bool(self.group and self.group["here"] and not self.group["test"] and not self.group["passed"])

    def rested(self, seconds):
        """This Mac slept that long."""
        if self.group and self.group["test"]:
            self.group["test"]["asleep"] += seconds
            self.save()

    def test_here(self, now):
        group, runner = self.group, self.w.runner
        if run := self.run():
            test = group["test"]
        else:  # also when the program was stopped just before it began
            group["test"] = None
            if runner.fit(self.paths(), self.w.rules.no_check):
                return "pass", NO_NEED, ""
            if not self.w.rules.check:
                return "broken", "the project has no check command any more", ""
            free, at_work = runner.places()
            if not free:
                return Proof("other", "Waits for a place to test", on=at_work), "", ""
            if not self.w.room():
                return Proof("hold", "Waits for room on the disk"), "", ""
            for old in (settings.home() / "runs").glob("line-*-0-check.jsonl"):  # one that nobody remembers, since line.json was lost, is in the same folder
                if (left := agent.find(old)) and agent.running(left):
                    agent.stop(left)
            lanes.at_commit(self.folder(), group["commit"])
            group["test"] = test = {"began": now.timestamp(), "place": free[0], "asleep": 0}
            self.save()
            agent.spawn(["/bin/sh", "-c", self.w.rules.check], self.folder(), agent.clean_env(settings.lanes_home() / ".env/line", "line") | agent.own_things("99", self.w.settings),
                        self.transcript(test), self.w.settings, **runner.around())
        ends = test["began"] + test["asleep"] + self.w.settings.check_minutes * 60
        if not run or agent.running(run):
            if now.timestamp() < ends:
                self.show(now, test["place"])
                return Proof("test", "", ends), "", ""
            agent.stop(run)
            return "late", "", ""
        word, said = ("away", "") if lanes.was_away(test["began"]) else runner.check_said(run)
        group["cuts"] += word == "cut"
        if word == "cut" and group["cuts"] > CRASHES:
            return "broken", "it was cut off three times", ""
        if word == "fail" and not group["again"] and (runner.of_this_mac(said) or lanes.built_before(self.folder(), test["began"])):
            word, group["again"] = "again", True  # with nothing in the folder that an earlier test built
            lanes.clean_build(self.folder())
        if word not in ("away", "cut", "again"):
            return word, said, ""
        group["test"] = None
        self.save()
        return Proof("moment", "", now.timestamp() + MOMENT), "", ""

    # ---- how it ends
    def failed(self, word, said, now):
        """Nobody knows whose fault it is, so the changes of a larger group are tested one at a time. One that fails alone leaves the line."""
        why = {"fail": "its test failed", "late": "its test did not end", "closed": "somebody closed its pull request", "none": "GitHub started no test",
               "expected": "GitHub waits for a status that nobody reported", "error": "a step of it failed three times"}.get(word, "its test could not run")
        if self.many:
            self.box["against"] += word not in ("closed", "expected")  # what a person did, or a status that comes late, says nothing about groups
            return self.give_up(why, now, alone=True)
        rec, commit = self.members()[0], self.group["commit"]
        self.w.runner.back_from_line(rec, commit, word, said, self.group["here"], now)  # first: a group whose change left is given up at the next step
        self.give_up(why, now)

    def merge(self, now):
        """The tree that was tested goes in. What came meanwhile is looked at once more, right before."""
        group, runner, soon = self.group, self.w.runner, Proof("moment", "", now.timestamp() + MOMENT)
        if set(group["keys"]) & set(self.not_yet):
            return soon
        runner.fetch()
        for rec in self.members():
            runner.advance(rec, now)
        if why := self.broken_up():
            return self.give_up(why, now)
        if any("merge" in rec.errors for rec in self.members()):
            return soon  # the look failed, and the question of the owner can hang on it. The next step makes it again, and a third failure ends that issue
        if self.many and (blocked := [rec.key for rec in self.members() if self.w.host.blocked(rec.pr)]):  # the pull request of the group would go past that
            self.box["alone"] += blocked
            self.w.wrote()  # so the next look at them is at what GitHub says now
            return self.give_up(f"GitHub has something against {page.and_list(list(map(shown, blocked)))}", now)
        if set(group["keys"]) & self.w.pressed():  # since this sweep began, which can be a while ago
            return soon
        word, why = self.w.host.merge(group["pr"], group["commit"], whole=self.many)
        if word == "refused" and NOT_YET.search(why):
            waits = runner.awaits(re.findall(r'"([^"]+)"', why), group["passed"], now, group["name"] in self.box["aside"])
            return self.failed("expected", "", now) if self.many and waits.kind == "hold" else waits
        self.w.wrote()
        if word == "refused" and self.many:
            return self.refused(why, now)
        if word == "refused" and self.w.host.own(group["pr"])["head"]["sha"] != group["commit"]:
            return self.give_up("a new commit came", now)
        self.box["moved"] = 0
        self.box["against"] = 0 if self.many else self.box["against"]
        for rec in self.members():
            if self.many:
                rec.acted = now.timestamp()  # GitHub marks its pull request in a moment, and then it ends
                self.w.record(rec.key, f"went in with {page.and_list([shown(key) for key in group['keys'] if key != rec.key])}")
                runner.save()
            else:
                runner.attempt(rec, now, lambda rec=rec: runner.merge_ended(rec, self.w.ticket(rec.key), (word, why), now))
        self.give_up(MERGED, now)

    def refused(self, why, now):
        """GitHub does not take a group. When a rule of the project says so, there is none until the rules change."""
        if not MOVED.search(why):
            self.box.update(rules=self.w.host.merge_rules()[1], against=TWICE)
        self.give_up(f"GitHub refused it: {why}", now, alone=True)

    # ---- for the belt and the page
    def proof(self, rec, now):
        """What shows that this change moves, and the sentence for it. When nothing does, only the first one in the line has no proof: the belt acts on that one."""
        group, its = self.group, list(self.group["keys"]) if self.group else []
        if rec.key in self.not_yet:
            return Proof("moment", "Your answer is carried out in a moment", now.timestamp() + 60)
        if rec.key in its and self.wait:
            others = page.and_list([shown(key) for key in its if key != rec.key]) or "the newest main branch"
            says = "Being merged" if group["passed"] else f"Being tested with {others}, then merged" if self.wait.kind == "test" else f"Its test with {others} starts in a moment"
            return self.wait._replace(says=self.wait.says or says)
        line = [*its, *(key for key in self.order if key not in its)]
        ahead = line[:line.index(rec.key)] if rec.key in line else line
        if ahead and (aside := self.box["aside"].get(rec.key)):
            return Proof("other", "GitHub keeps it waiting, so the others go first", on=tuple(ahead), tell=tuple(aside["tell"]))
        return Proof("other", f"In the merge line, {len(ahead)} {'is' if len(ahead) == 1 else 'are'} before it", on=tuple(ahead)) if ahead else None
