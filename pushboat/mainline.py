"""The main branch has a result of its own. Its check is run when a change fails and nobody knows if main fails too, and the full
tests run on it every night. When a night's test fails that passed before, the merge that broke it is searched for by halves."""
from __future__ import annotations

import json
from datetime import datetime

from pushboat import agent, brief, lanes, memory, settings
from pushboat.shapes import Proof

KEEP = 60  # results of commits
LATE = 36 * 3600  # seconds after which a night's result is old
NIGHT = 8 * 3600  # seconds that one command of the night may take
CUTS = 2  # times that a run may be cut off before its result counts as not known


class Mainline:
    """One run at a time, in a folder of its own, so it holds no lane. What it knows is in main.json: {"results": {"<commit> <command>":
    [passed, when, what it said]}, "want": [[commit, command]], "run": the run under way, "night": the night's work}."""

    def __init__(self, world):
        self.w = world
        self.path = settings.project() / "main.json"
        self.box = {"results": {}, "want": [], "run": None, "night": None, "last_night": None, **memory.read(self.path)[0]}

    def save(self):
        self.box["results"] = dict(list(self.box["results"].items())[-KEEP:])
        settings.write_kept(self.path, json.dumps(self.box))

    # ---- one commit, one command
    def result(self, commit, command):
        """True, False or None when it is not known."""
        found = self.box["results"].get(f"{commit} {command}")
        return found and found[0] if found else None

    def said(self, commit, command):
        return (self.box["results"].get(f"{commit} {command}") or [None, 0, ""])[2]

    def unknown(self, commit, command):
        """Whether it was run and never came to an end. It then counts as passed for a change: nobody is sent to repair main for it."""
        return len(self.box["results"].get(f"{commit} {command}") or ()) > 3

    def rested(self, seconds):
        """This Mac slept that long."""
        if self.box["run"]:
            self.box["run"]["asleep"] = self.box["run"].get("asleep", 0) + seconds
            self.save()

    def stop(self):
        """Ends the run under way. It is asked for again."""
        if self.box["run"]:
            if found := agent.find(self.transcript()):
                agent.stop(found)
            self.box["run"] = None
            self.save()

    def ask(self, commit, command):
        """Has it run, when nothing waits for a check's place."""
        if [commit, command] not in self.box["want"] and self.result(commit, command) is None:
            self.box["want"].append([commit, command])
            self.save()

    def longest(self):
        """The seconds that the run under way may take."""
        return NIGHT if self.box["run"]["command"] in self.w.rules.nightly else self.w.settings.check_minutes * 60

    def before(self):
        """The issues whose changes wait for a test here. They go first."""
        line = self.w.line
        waiting = [rec.key for rec in self.w.runner.records.values() if rec.active and rec.phase == "check" and not rec.proc and not rec.local_failed and lanes.folder_of(rec.key)]
        return (*(line.group["keys"] if line.wants_place() else ()), *waiting)

    def proof(self):
        """For a change that waits for a result of main: the run under way, whatever it is for, or why none starts now."""
        run = self.box["run"]
        if run and (found := agent.find(self.transcript())) and agent.running(found):
            return Proof("test", "Waits for a test of the main branch", run["began"] + run.get("asleep", 0) + self.longest())
        if self.w.paused():
            return Proof("hold", "Waits for Resume, to test the main branch")
        if not self.w.room():
            return Proof("hold", "Waits for room on the disk")
        return Proof("other", "Waits for its turn to test the main branch", on=before) if (before := self.before()) else None

    def folder(self):
        return lanes.lanes_here() / "main"

    def transcript(self):
        return settings.home() / "runs" / f"main-{self.box['run']['began']:.0f}-0-check.jsonl"

    def step(self, now):
        """Moves the run under way, or starts the next one that somebody waits for."""
        run = self.box["run"]
        if run:
            found = agent.find(self.transcript())
            late = now.timestamp() - run["began"] - run.get("asleep", 0) >= self.longest()
            if found and agent.running(found) and not late:
                return
            cut = bool(found) and agent.running(found)  # what it ends with then is ours and not its own
            if found:
                agent.stop(found)
            code = agent.exit_code(found) if found and not cut else None
            text = brief.telling("\n".join(agent.read_lines(agent.beside(self.transcript(), "err")) + agent.read_lines(self.transcript())))
            name, cuts = f"{run['commit']} {run['command']}", self.box.setdefault("cuts", {})
            known = code is not None and code != agent.UNREADY
            cuts[name] = 0 if known else cuts.get(name, 0) + 1
            if known or cuts[name] >= CUTS:  # else it is asked for again
                self.box["results"][name] = [code == 0, now.timestamp(), text] if known else [True, now.timestamp(), text, "not known"]
                self.box["want"] = [one for one in self.box["want"] if one != [run["commit"], run["command"]]]
                cuts.pop(name)
            self.box["run"] = None
            self.save()
        if self.box["want"] and not self.w.paused() and not self.before() and self.w.room() and not self.w.lanes_away():
            commit, command = self.box["want"][0]
            lanes.at_commit(self.folder(), commit)
            self.box["run"] = {"commit": commit, "command": command, "began": now.timestamp()}
            self.save()
            agent.spawn(["/bin/sh", "-c", command], self.folder(), agent.clean_env(settings.lanes_home() / ".env/main", "main") | agent.own_things("0", self.w.settings), self.transcript(), self.w.settings,
                        before=self.w.rules.before_lane, after=self.w.rules.after_lane)

    # ---- every night
    def nightly(self, now):
        """Starts the night's tests when they are due, and goes on with them. A Mac that slept makes them up when it wakes."""
        commands, night = self.w.rules.nightly, self.box["night"]
        if not commands:
            return
        head = lanes.head(f"refs/heads/{self.w.settings.main}")
        if not night:
            here, last = now.astimezone(), self.box["last_night"]
            due = here.hour >= self.w.settings.night_hour and (not last or datetime.fromtimestamp(last["at"]).astimezone().date() < here.date())
            if due and head and not (last and last["passed"] and last["commit"] == head):
                self.box["night"] = {"commit": head, "at": now.timestamp(), "since": (last or {}).get("good", ""), "failed": "", "low": 0, "high": 0, "again": False}
                self.save()
            return
        if night["failed"]:
            return self.search(night, now)
        for command in commands:
            passed = self.result(night["commit"], command)
            if passed is None:
                return self.ask(night["commit"], command)
            if self.unknown(night["commit"], command):
                night["failed"] = command
                return self.over(night, None, now)
            if not passed:
                if not night["again"]:  # once more: a test that fails now and then says nothing of a merge
                    night["again"] = True
                    del self.box["results"][f"{night['commit']} {command}"]
                    return self.ask(night["commit"], command)
                merges = lanes.merges_between(night["since"], night["commit"]) if night["since"] else []
                night.update(failed=command, low=0, high=len(merges) - 1, merges=merges)
                return self.save()
        self.over(night, True, now)

    def search(self, night, now):
        """The first merge after which it fails, by halves. Everything before `low` passes, and it fails at `high`."""
        low, high, merges = night["low"], night["high"], night.get("merges") or []
        if low < high:
            middle = (low + high) // 2
            passed = self.result(merges[middle][0], night["failed"])
            if passed is None:
                return self.ask(merges[middle][0], night["failed"])
            if self.unknown(merges[middle][0], night["failed"]):  # then no merge is named: it could be the wrong one
                merges, low = [], high
                self.w.night_failed(night["failed"], self.said(night["commit"], night["failed"]), None)
                return self.over(night, False, now)
            night["low" if passed else "high"] = middle + 1 if passed else middle
            return self.save()
        self.w.night_failed(night["failed"], self.said(night["commit"], night["failed"]), merges[high] if merges else None)
        self.over(night, False, now)

    def over(self, night, passed, now):
        good = night["commit"] if passed else (self.box["last_night"] or {}).get("good", "")
        self.box["last_night"] = {"at": now.timestamp(), "commit": night["commit"], "passed": passed, "good": good, "failed": night["failed"]}
        self.box["night"] = None
        self.w.record("-", "the night's tests passed" if passed else f"the night's tests did not finish: {night['failed']}" if passed is None else f"the night's tests failed: {night['failed']}")
        self.save()
