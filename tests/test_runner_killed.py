"""The program killed at every cut the runner's table of phases names, and around every save of its record, then started
again: one writer, one reviewer, one merge. The same for the merge line, with one change in it and with three."""
import tempfile
import unittest
from unittest import mock

from pushboat import agent, lanes, line, logs, runner, settings
from tests.test_runner import Killed, Scene, git, pool


# Which ticket reaches a call, when a ticket that merges does not.
SPECIAL = {("write", "tracker.comment"): {"write": ["nothing"], "labels": ["report"]}, ("end", "lanes.save"): {"write": ["nothing"]},
           ("end", "lanes.reset"): {"write": ["nothing"], "labels": ["report"]}, ("end", "lanes.give"): {"write": ["nothing"]},  # a change that merges holds no lane
           ("merge", "tracker.file"): {"review": ["small"]}, ("merge", "host.update"): {"review": ["small word"]},
           **{("cause", cut): {"write": ["commit break", "mend"]} for cut in runner.PHASES["cause"].cuts}}


def killed_once(case):
    """One ticket, the program killed at one cut and started again. case: (phase, cut, "before" or "after", which time).
    Returns "" when it then ends as it should, else what went wrong."""
    phase, cut, when, nth = case
    with tempfile.TemporaryDirectory() as tmp:
        s = Scene(tmp)
        try:
            return run_killed(s, phase, cut, when, nth)
        except Exception as e:
            return f"{type(e).__name__}: {e}"
        finally:
            s.close()


def run_killed(s, phase, cut, when, nth):
    how = SPECIAL.get((phase, cut), {})
    key = s.ticket(write=how.get("write", ()), review=how.get("review", ()), labels=how.get("labels", ()))
    seen, moving = [0], [False]

    def reached():
        rec = s.world.runner.records.get(key)
        if not moving[0] or not rec:
            return False
        if cut != "save" and (bool(rec.result) != (phase == "end") or phase != "end" and rec.phase != phase):
            return False
        seen[0] += 1
        return seen[0] == nth

    def kill_at(real, only=lambda *args: True):
        def call(*args, **more):
            hit = only(*args) and reached()
            if hit and when == "before":
                raise Killed
            found = real(*args, **more)
            if hit:
                raise Killed
            return found
        return call

    def moved(real):
        def call(*args):
            before, moving[0] = moving[0], True
            try:
                return real(*args)
            finally:
                moving[0] = before
        return call

    def patches():
        if cut == "save":
            return [mock.patch.object(settings, "write_private",
                                      kill_at(settings.write_private, lambda path, text: path.name == "lanes.json"))]
        owner, name = cut.split(".")
        target = {"lanes": lanes, "agent": agent, "logs": logs, "history": s.world.history, "host": s.world.host,
                  "tracker": s.world.tracker}[owner]
        return [mock.patch.object(target, name, kill_at(getattr(target, name)))]

    done = lambda: s.done(key)
    killed = False
    with mock.patch.object(runner.Runner, "advance", moved(runner.Runner.advance)), mock.patch.object(line.Line, "step", moved(line.Line.step)):
        active = patches()
        for one in active:
            one.start()
        try:
            s.until(done, steps=30)
        except Killed:
            killed = True
        finally:
            for one in active:
                one.stop()
        if not killed:
            return "never reached"
        s.boot()
        if "report" in how.get("labels", ()):
            done = lambda: s.asked(key)
        s.until(done, steps=30)
    merges, writers = 0 if "nothing" in how.get("write", ()) else 1, 2 if phase == "cause" else 1
    found = (len(s.hub.merges), s.runs(key), s.runs(key, "review"), lanes.holders())
    if found != (merges, writers, merges, {}):
        return f"merges, writers, reviewers, lanes: {found}\n{s.log()}"
    if how.get("review") and (filed := [one["title"] for one in s.hub.data.issues.values()].count("the list is empty")) != 1:
        return f"its small fault was filed {filed} times"
    rows = [r["result"] for r in s.world.history.all("SELECT * FROM tickets")]
    if len(rows) != 1 or how.get("labels") and sum(c.startswith("Report from") for c in s.said(key)) != 1:
        return f"history {rows}, comments {s.said(key)}"
    return ""


def killed_in_the_line(case):
    """Finished changes that main moved past, the program killed at one cut of the line's step and started again. case: (how many, whether GitHub
    tests them, cut, "before" or "after", which time)."""
    many, there, cut, when, nth = case
    with tempfile.TemporaryDirectory() as tmp:
        s = Scene(tmp, check="" if there else "test ! -f broken", lanes=many)
        try:
            return run_line(s, many, there, cut, when, nth)
        except Exception as e:
            return f"{type(e).__name__}: {e}"
        finally:
            s.close()


def run_line(s, many, there, cut, when, nth):
    if there:
        s.hub.data.rules, s.hub.starts, s.hub.green = [{"type": "required_status_checks"}], True, True
    keys = [s.ticket(review=["pass hang"]) for _ in range(many)]
    s.until(lambda: all(s.runs(key, "review") for key in keys))
    s.commit_main("moved.txt", "on\n")
    for key in keys:
        (s.tmp / f"go-{key}").write_text("")
    seen, moving, killed = [0], [False], False

    def kill_at(real, only=lambda *args: True):
        def call(*args, **more):
            seen[0] += moving[0] and only(*args)
            hit = moving[0] and only(*args) and seen[0] == nth
            if hit and when == "before":
                raise Killed
            found = real(*args, **more)
            if hit:
                raise Killed
            return found
        return call
    real_step = line.Line.step

    def step(self, *args):
        moving[0] = True
        try:
            return real_step(self, *args)
        finally:
            moving[0] = False
    owner, name = (settings, "write_private") if cut == "save" else ({"lanes": lanes, "agent": agent, "host": s.world.host}[cut.split(".")[0]], cut.split(".")[1])
    only = (lambda path, text: path.name == "line.json") if cut == "save" else (lambda *args: True)
    done = lambda: all(map(s.done, keys))
    with mock.patch.object(line.Line, "step", step), mock.patch.object(owner, name, kill_at(getattr(owner, name), only)):
        try:
            s.until(done, steps=40)
        except Killed:
            killed = True
    if not killed:
        return "never reached"
    s.boot()
    s.until(done, steps=40)
    s.step()
    left = git(s.bare, "for-each-ref", "--format=%(refname)", "refs/heads/pushboat", "refs/heads/pushboat-line")
    found = (sorted(s.hub.merges), [s.runs(key) for key in keys], [s.runs(key, "review") for key in keys], lanes.holders(), left, s.on_main("moved.txt"))
    if found != (sorted(f"pushboat/{key}" for key in keys), [1] * many, [1] * many, {}, "", True):
        return f"merges, writers, reviewers, lanes, branches that are left, main: {found}\n{s.log()}"
    rows = sorted(r["ticket"] for r in s.world.history.all("SELECT ticket FROM tickets WHERE result = 'merged'"))
    return "" if rows == sorted(keys) else f"history {rows}"


def saves_on_the_way():
    """How often the record is saved while one ticket is moved from start to merge."""
    with tempfile.TemporaryDirectory() as tmp:
        s = Scene(tmp)
        seen = []
        try:
            key, real = s.ticket(), settings.write_private

            def write(path, text):
                seen.extend([path.name] if path.name == "lanes.json" else [])
                real(path, text)

            def counted(move):
                def call(*args):
                    with mock.patch.object(settings, "write_private", write):
                        return move(*args)
                return call
            with mock.patch.object(runner.Runner, "advance", counted(runner.Runner.advance)), mock.patch.object(line.Line, "step", counted(line.Line.step)):
                s.until(lambda: s.done(key))
        finally:
            s.close()
    return len(seen)


class KilledAnywhere(unittest.TestCase):
    def test_killed_at_every_cut_in_the_table_it_still_merges_once(self):
        cuts = [(phase, cut) for phase, one in runner.PHASES.items() for cut in one.cuts]
        cuts += [("end", cut) for cut in runner.END_CUTS]
        cases = [(phase, cut, when, 1) for phase, cut in cuts for when in ("before", "after")]
        # and around every time the record is saved on the way
        saves = saves_on_the_way()
        self.assertGreater(saves, 8)
        cases += [("", "save", when, nth) for nth in range(1, saves + 1) for when in ("before", "after")]
        with pool() as workers:
            wrong = {case: said for case, said in zip(cases, workers.map(killed_once, cases)) if said}
        self.assertEqual(wrong, {})

    def test_killed_at_every_cut_of_the_merge_line_each_change_still_merges_once(self):
        cases = []
        for many in (1, 3):
            for there in (True, False):
                cuts = [cut for cut in line.CUTS if not (cut in ("lanes.at_commit", "agent.spawn") and there or cut in ("host.open_pull_request", "host.drop") and many == 1
                                                         or cut == "lanes.merge_main" and many > 1)]
                cases += [(many, there, cut, when, 1) for cut in cuts for when in ("before", "after")]
                cases += [(many, there, "save", when, nth) for nth in range(1, 5) for when in ("before", "after")]
        with pool() as workers:
            wrong = {case: said for case, said in zip(cases, workers.map(killed_in_the_line, cases)) if said}
        self.assertEqual(wrong, {})


if __name__ == "__main__":
    unittest.main()
