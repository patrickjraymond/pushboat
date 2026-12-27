"""The real world the belt talks to: the tracker, GitHub, git, agents, this Mac and the owner's answers.

Readings of GitHub and the tracker are kept for two minutes and dropped when Pushboat writes. The runner (runner.py)
holds the tickets being worked on."""
from __future__ import annotations

import json
import re
import threading
from contextlib import contextmanager, suppress
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple

from pushboat import BRANCH, NAME, agent, brief, lanes, logs, memory, notify, planning, points, prompts, settings as places, ticket
from pushboat.github import App, Owner
from pushboat.host import Host
from pushboat.line import Line
from pushboat.mainline import LATE, Mainline
from pushboat.page import state as page
from pushboat.runner import ASKING, Record, Runner, recorded, said_of
from pushboat.shapes import GAP, TAKEN_BACK, Answer, Later, Offline, Run, SignedOut, Unit, shown
from pushboat.tracker import checked, open_tracker, same

NEEDS_YOU = "needs-you"
FRESH = timedelta(minutes=2)
RELEASES_FRESH = timedelta(minutes=10)
FILED, NEAR = 5, 10  # the most faults that one merge files as issues, and how many lines apart two faults of one file count as the same place
OLD_ANSWER = 2 * 3600  # seconds after which a model's answer is about something that is over
# What an investigation must give with each decision, beside its cause.
DECISIONS = {"restart": ("tell",), "split": (), "fix": ("title", "body"), "ask": ("question", "pick")}
BUILDS_ON = ("repo", "main", "tracker", "linear", "linear_label", "app", "token_command")


def moment(seconds):
    return datetime.fromtimestamp(seconds).astimezone() if seconds else None


def plain_mark(text):
    """A name for a comment that stays the same when the tracker rewrites its form."""
    return brief.mark(re.sub(r"\W+", "", text)[:600].lower())


class Filed(NamedTuple):
    """A fault that became an issue, as filed.json has it in one line. An older version kept only the first two."""
    name: str
    key: str
    pull: str = ""
    line: str = "0"
    file: str = ""
    severity: str = ""
    title: str = ""

    @classmethod
    def read(cls, row):
        where, *what = row.rsplit("\t", 2)
        return cls(*where.split(" ", 4), *(what if len(what) == 2 else ()))

    def __str__(self):
        return f"{' '.join(self[:5])}\t{self.severity}\t{self.title}"

    def same(self, other):
        """Whether the other one, which was filed before, is this fault: filed for this very one before a cut, or from another merge for the same place, no less severe and with at
        least half of the longer words."""
        if self.pull == other.pull or not other.pull:
            return self.name == other.name and other.line in ("0", self.line)
        mine, theirs = (set(re.findall(r"\w{4,}", one.title.lower())) for one in (self, other))
        return (self.file == other.file and abs(int(self.line) - int(other.line)) <= NEAR and self.severity >= other.severity and bool(other.severity)
                and 0 < len(mine) <= 2 * len(mine & theirs))


def said(box, name):
    value = box.get(name) if isinstance(box, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"the investigation gave no {name}")
    return value.strip()


class RealWorld:
    def __init__(self, settings, history, *, owner=None, app=None, clock=None):
        self.history, self.clock = history, clock or (lambda: datetime.now().astimezone())
        self.owner, self.given_app = owner or Owner(), app
        self.now = None
        self.last_units, self.stuck = [], {}
        self.offline = self.offline_since = self.disk_since = self.away_since = None
        self.went_public = False  # a start found out, and the program has not acted on it yet
        self._settings = None
        self.settings = settings
        self.runner = Runner(self)
        self.compared, self.copied = False, ((), 0)  # what stood where at the last copy, and when it was made
        self.unmarked, self.called, self.login = set(), set(), ""
        self.aside, self.thinking = False, {}  # whether a model is asked beside the sweep, and what is being asked
        self.unguarded, self.guards_at, self.copy_failed = "", 0, ""
        self.odd, self.told_once = {}, {}  # readings that failed in a way that is no outage: {name: [how often, the error]}
        self.full, self.looked_at_disk = False, 0
        self.ticked, self.just_filed = None, []  # the last sweep, and issues filed here that the tracker's list may not show yet
        self.mainline, self.line = Mainline(self), Line(self)
        if history:
            history.count_from(self.current().timestamp())

    @property
    def settings(self):
        return self._settings

    @settings.setter
    def settings(self, new):
        old, self._settings = self._settings, new
        if old and all(getattr(old, name) == getattr(new, name) for name in BUILDS_ON):
            return
        self.app = self.given_app or App(new)
        self.app.settings = new
        self.host = Host(new, self.owner, self.app)
        self.tracker = open_tracker(new, self.owner)
        self.tickets, self.prs, self.releases, self.rules = None, {}, [], places.Rules()
        self.rules_at = None
        self.at, self.retry_at = {}, None  # when each reading was made, until something is written
        self.last_read = {}  # the same for the page, which wants to know even then
        self.marked = 0  # how often a ready mark was put on or taken off here

    def current(self):
        return self.now or self.clock()

    # ---- the clock and the readings
    def tick(self, now):
        """Reads what is due and moves every ticket it holds one step."""
        if self.ticked and now - self.ticked > GAP:
            slept = (now - self.ticked).total_seconds()
            self.runner.rested(slept)
            self.mainline.rested(slept)
            self.line.rested(slept)
        if not self.ticked or now - self.ticked > GAP or self.offline or self.lanes_away():
            self.runner.woke = now.timestamp()  # nobody could show a sign of life until here
        self.now = self.ticked = now
        try:
            self.read()
        except (Offline, SignedOut):
            pass  # units() says it to the belt
        if self.lanes_away():
            return lanes.note_away(now.timestamp())  # a step would find its work gone
        if self.tickets is None:
            return
        self.try_guards(now)
        if not self.compared:
            if "GitHub" not in self.last_read:
                return  # nothing moves before the list was compared
            self.compare()
        # what the owner pressed a moment ago is acted on after this, and must not come too late for a merge
        held_back = self.pressed()
        for rec in list(self.runner.records.values()):
            if rec.key in held_back and rec.phase == "merge" and rec.active:
                continue
            try:
                self.move(rec, now)
            except Offline as e:
                self.lost(e)
            except Exception as e:
                if self.stuck.get(rec.key) != str(e):  # it is tried at every sweep, and said once
                    self.record(rec.key, f"could not move it: {e}")
                self.stuck[rec.key] = str(e)
            else:
                self.stuck.pop(rec.key, None)
        try:
            self.line.step(now, held_back)
            self.stuck.pop("line", None)
        except (Offline, SignedOut) as e:
            self.lost(e)
        except Exception as e:
            if self.stuck.get("line") != str(e):
                self.record("-", f"the merge line could not go on: {e}")
            self.stuck["line"] = str(e)
        try:
            self.mainline.nightly(now)
            self.mainline.step(now)
        except (Offline, SignedOut):
            pass
        except Exception as e:
            self.said_once("main", f"the tests of the main branch could not go on: {e}")

    def compare(self):
        """Once, before anything moves. An issue that the newest copy has at work and the list does not know was lost from the
        list, when the tracker, GitHub or a branch says that it is not over. It goes on from the copy, with what the owner said."""
        known, came_from = self.runner.records, self.runner.came_from
        newest = came_from or next(iter(memory.copies(places.project())), None)
        kept = recorded(memory.read(newest / "lanes.json")[0]) if newest else {}
        mine = {key for key, rec in known.items() if rec.started and not came_from}
        lost = [rec for key, rec in kept.items() if rec.started and key not in mine and self.not_over(key)]
        if lost:
            for key in [key for key in known if key not in kept and key not in self.tickets]:
                del known[key]  # another project's, or nobody's
            for rec in lost:
                self.runner.take_back(rec)
            keys = {rec.key for rec in lost}
            lanes.hold_again({n: key for n, key in memory.read(newest / "held.json")[0].items() if isinstance(key, str) and key in keys}, mine)
            belt, was = (memory.read(folder / "belt.json")[0] for folder in (places.project(), newest))
            units = {key: one for key, one in was.get("units", {}).items() if key in keys}
            places.write_kept(places.project() / "belt.json", json.dumps({**was, **belt, "units": {**units, **belt.get("units", {})}}))
            self.runner.save()  # last: when this is cut off before, the next start finds the same ones lost
            at, many = moment(int(newest.name)), f"{len(lost)} issues go on" if len(lost) > 1 else f"{shown(lost[0].key)} goes on"
            said = f"The list of running issues was damaged. {many} from the copy of {at:%b} {at.day}, {at:%H:%M}."
            self.record("-", said)
            self.notify("The list of issues was repaired", said)
        lanes.hold_again({str(rec.lane): key for key, rec in known.items() if rec.active and rec.lane}, set(known))  # also when only that file was lost
        self.compared = True

    def not_over(self, key):
        one, pr = self.tickets.get(key), self.prs.get(key)
        return bool(one) and (one.state in ("ready", "started") or bool(pr) and pr.state == "OPEN" or bool(lanes.head(f"refs/heads/{lanes.branch(key)}")))

    def keep_copy(self, now):
        """A copy of the list at the end of a sweep that took a step or an answer, and every ten minutes. What this program
        knows is written first: when something else wrote over the list, the copy is still right."""
        self.ticked = max(self.ticked or now, self.clock())  # a sweep that took long is no sleep
        if not self.compared:
            return
        stands = tuple((key, rec.phase, rec.result, rec.lane, rec.n, rec.pr, rec.merge_ok, rec.push_ok, rec.sent_back, rec.granted, len(rec.notes))
                       for key, rec in self.runner.records.items())
        if stands != self.copied[0] or now.timestamp() - self.copied[1] >= memory.EVERY:
            self.runner.save()
            try:
                memory.copy(places.project(), now)
                self.copied, self.copy_failed = (stands, now.timestamp()), ""
            except OSError as e:
                self.copy_failed = str(e)
                self.said_once("copy", f"could not copy the list of issues: {e}")

    def move(self, rec, now):
        if rec.key in self.tickets:
            return self.runner.advance(rec, now)
        pr = self.prs.get(rec.key)
        # its tracker closed the ticket as the change merged, which can be before GitHub marks the pull request. A change with no commit yet is in main too
        if rec.active and (pr and pr.state == "MERGED" or rec.phase == "merge" and self.runner.is_in(rec)):
            return self.runner.advance(rec, now)
        if rec.active:
            self.runner.stop(rec.key, "its issue was closed", now)
        if pr and pr.state == "OPEN" and pr.number == rec.pr:
            self.host.close(pr.number)
            self.wrote()
        if rec.closed or not rec.started:
            if rec.closed and pr and pr.number == rec.pr:
                self.by_hand(rec, pr)  # GitHub closes the issue at the merge, so no later step sees it
            self.runner.drop(rec.key)
        else:
            self.runner.advance(rec, now)

    def due(self, name, every=FRESH):
        return name not in self.at or self.current() - self.at[name] >= every

    def read(self):
        now = self.current()
        if self.offline and self.retry_at and now < self.retry_at:
            raise self.offline
        try:
            self.reading("Issues", self.read_issues, FRESH)
            self.reading("Releases", self.read_releases, RELEASES_FRESH)
            self.reading("GitHub", self.read_github, FRESH)
        except Offline as e:
            self.lost(e)
            until = getattr(e, "until", None)
            self.retry_at = max(now + FRESH, moment(until)) if until else now + FRESH
            raise
        self.offline = self.offline_since = self.retry_at = None
        self.last_read.update(self.at)

    def reading(self, name, read, every):
        """One reading, when it is due. An error that is no outage stops nothing else: the last good reading stays. The owner hears
        of it when it comes a third time."""
        if not self.due(name, every):
            return
        try:
            read()
            self.odd.pop(name, None)
        except (Offline, SignedOut):
            raise
        except Exception as e:
            if name == "Issues" and self.tickets is None or name == "GitHub" and name not in self.last_read:
                raise  # there is no earlier one to go on with
            times = self.odd.get(name, [0])[0] + 1
            self.odd[name] = [times, " ".join(str(e).split())[:200]]
            if times == 3:
                self.record("-", f"could not read {name} three times: {self.odd[name][1]}")
                self.notify(f"{NAME} cannot read {'GitHub' if name == 'GitHub' else 'your ' + name.lower()} well", "Work goes on with the last good reading. The checkup says more.")
        self.at[name] = self.current()

    def read_issues(self):
        self.tickets = {t.key: t for t in self.tracker.open_tickets()}
        self.just_filed = [key for key in self.just_filed if key not in self.tickets]  # seen there once: from now on the list knows if it is open

    def read_releases(self):
        found = [(name, self.tracker.release_tickets(name)) for name in self.tracker.releases()]
        # with only some tickets seen, a release with none of them is another program's
        self.releases = [(name, its) for name, its in found if its or not self.settings.linear_label]

    def read_github(self):
        self.prs = self.host.pull_requests()
        self.runner.see_tests()
        self.copy()

    def copy(self):
        """Pushboat's own copy of the repository, and the project's rules as main has them."""
        try:
            self.runner.fetch()
        except SignedOut:
            return  # no identity for the agents yet: every start says so
        main = lanes.head(f"refs/heads/{self.settings.main}")
        if main == self.rules_at:
            return

        def read(path):
            found = lanes.in_repo("show", f"refs/heads/{self.settings.main}:{path}", ok=(0, 128))
            return found.stdout if found.returncode == 0 else None
        self.rules, self.rules_at = places.read_rules(read, lambda name: prompts.read(name, places.home())), main

    def lost(self, error):
        self.offline, self.offline_since = error, self.offline_since or self.current()
        self.retry_at, self.at = None, {}

    def wrote(self):
        self.at.pop("Issues", None)
        self.at.pop("GitHub", None)

    def look_again(self):
        """The next sweep reads everything. When GitHub said until when to wait, it still waits."""
        self.wrote()
        self.at.pop("Releases", None)
        if self.offline and not getattr(self.offline, "until", None):
            self.retry_at = None

    @contextmanager
    def reaching(self):
        """For every call that goes outside: one that gets no answer holds the belt."""
        try:
            yield
        except Offline as e:
            self.lost(e)
            raise

    # ---- what the runner asks
    def ticket(self, key):
        return self.tickets.get(key)

    def pull(self, key):
        return self.prs.get(key)

    def comments(self, one, pr=0):
        """What people wrote. Pushboat's own questions carry the owner's name, and an agent would take them for the owner's words."""
        own = set(self.remembered()["said"])
        return [c for c in [*self.tracker.comments(one), *(self.host.comments(pr) if pr else ())] if plain_mark(c[-1]) not in own]

    def comment(self, one, text):
        self.remember(said=[plain_mark(text)])
        self.tracker.comment(one, text)

    def disk_free(self):
        return 0.0 if self.lanes_away() else lanes.least_free()

    def room(self):
        """Whether there is room for work on both disks. When there is not, the lanes that nobody uses go first. Then everything
        waits: it costs no issue a try, because no issue can do anything about it."""
        floor, at = self.settings.disk_floor_gb, self.current().timestamp()
        if self.disk_free() >= floor:
            self.full = False
        elif not self.full or at - self.looked_at_disk >= 600:
            self.looked_at_disk = at
            if not self.lanes_away() and (freed := lanes.clean_up()):
                self.record("-", f"less than {floor} GB was free, so the lanes that nobody used were removed: {freed / 1e9:.1f} GB")
            self.full = self.disk_free() < floor
        return not self.full

    def said_once(self, key, what):
        """One line in the record for a trouble that can come at every sweep."""
        if self.told_once.get(key) != what:
            self.told_once[key] = what
            self.record(key, what)

    def lanes_away(self):
        return places.lanes_away()

    def record(self, key, what, now=None):
        path = places.home() / "record.tsv"
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{(now or self.current()).isoformat()}\trunner\t{key}\t{' '.join(what.split())[:600]}\n")

    # ---- reading, for the belt
    def units(self):
        with self.reaching():
            self.read()
        refs = lanes.in_repo("for-each-ref", "--format=%(refname)", f"refs/heads/{BRANCH}", ok=(0, 128)).stdout
        branches = {line.removeprefix(f"refs/heads/{BRANCH}") for line in refs.split()}
        records = self.runner.records
        # one with no record is ours while the tracker says that work on it began, as when the list was lost. One that was taken back is not, whatever is left
        # of it on GitHub. Anyone who may push can name a branch after an issue, so that alone does not make the issue ours
        left = branches | {key for key, pr in self.prs.items() if pr.state == "OPEN"}
        kept = self.remembered()
        self.unmarked = set(kept["unmarked"])
        # one that Pushboat closed itself has its work in another ticket, and the owner may have let this one start
        for row in self.history.all("SELECT DISTINCT ticket FROM asked WHERE answered = 0 AND at < ?", self.current().timestamp() - 60):
            one = self.tickets.get(row["ticket"])
            if not one or NEEDS_YOU not in one.labels and row["ticket"] not in self.unmarked:
                self.history.answered(row["ticket"], self.current().timestamp())
        self.last_units = [self.unit(replace(t, dropped=() if key in kept["anyway"] else tuple(k for k in t.dropped if k not in kept["covered"] + kept["closed"])),
                                     records.get(key)) for key, t in self.tickets.items()
                           if t.state == "ready" or key in records or t.state == "started" and t.ready_by and key in left]
        return self.last_units

    def unit(self, one, rec):
        pr = self.prs.get(one.key)
        ran = bool(rec and rec.started)
        if ran and pr and pr.state != "OPEN" and pr.number != rec.pr:
            pr = None  # an earlier run's, which must not be taken for how this one ended
        holds = {label.lower() for label in self.settings.hold_labels}
        if ran and not rec.active:
            unfit = one.distrust or ("" if self.tracker.given(one) else TAKEN_BACK)
        else:
            unfit = "" if ran else ticket.not_ready(one, self.settings)
        unit = Unit(one, ready=one.state in ("ready", "started"), pr=pr and replace(pr), unfit=unfit,
                    held=NEEDS_YOU in one.labels or one.key in self.unmarked or ran and bool(one.labels & holds))
        if not rec:
            return unit
        unit.refusal = "" if rec.active else rec.refusal
        if not ran:
            return unit
        unit.run = Run(moment(rec.started), rec.result, moment(rec.ended), rec.writer, rec.last_lane, rec.fixes)
        unit.running = rec.active
        if rec.result.startswith(ASKING[0]):
            unit.told = {"reason": rec.reason, "missing": said_of(rec, "part"), "needs": said_of(rec, "yes"), "unasked": rec.unasked, "noted": said_of(rec, "wrong"),
                         "unchecked": said_of(rec, "look")}
        ok = rec.push_ok if rec.result.startswith(ASKING[1]) else rec.merge_ok
        unit.approved = rec.result.startswith(ASKING) and ok == rec.asked
        unit.finished = not rec.active and self.runner.finished(rec)
        run = rec.active and rec.run
        if run and agent.running(run):
            unit.writing = rec.phase == "write" and not rec.hold
            unit.testing = rec.phase == "check" or agent.testing(run)
            unit.written = Path(run.transcript).stat().st_mtime
        unit.proof = self.runner.proof(rec, self.current()) if rec.active else None
        if rec.active and rec.phase == "check" and rec.proc and unit.pr:
            unit.pr.checks = "waiting"  # the check on this Mac counts as the change's check
        return unit

    def begun(self, key):
        one = (self.tickets or {}).get(key)
        return bool(one) and one.state == "started"

    def online(self):
        return not self.offline

    def held_lanes(self):
        return {key for key, rec in self.runner.records.items() if rec.active and self.runner.wants_lane(rec)}

    def allowance(self):
        """(when starts may go on, why they may not), or None: "limit" for the 5-hour limit and "weekly" for the week's, once
        Claude has refused."""
        now, found = self.current().timestamp(), []
        for kind, word in (("session", "limit"), ("weekly", "weekly")):
            row = self.history.one("SELECT used, resets FROM limits WHERE kind = ? ORDER BY at DESC LIMIT 1", kind)
            if row and (row["resets"] or 0) > now and row["used"] >= 100:
                found.append((row["resets"], word))
        for rec in self.runner.records.values():
            if rec.active and rec.hold > now:
                found.append((rec.hold, "limit" if rec.hold - now <= 5 * 3600 else "weekly"))
        return max(found, default=None)

    def allowance_until(self):
        found = self.allowance()
        return moment(found[0]) if found else None

    # ---- the owner's answers and the pause
    def answer_path(self, key):
        return places.project() / "answers" / f"{checked(key)}.json"

    def put_answer(self, answer):
        for before in self.pending():
            if before.key == answer.key and before.word != answer.word:  # by the owner on a second thought, or by someone else
                self.record(answer.key, f"the answer {answer.word} took the place of {before.word}")
        box = {"key": answer.key, "word": answer.word, "by": answer.by,
               "at": answer.at and answer.at.isoformat(), "due": answer.due and answer.due.isoformat()}
        places.write_private(self.answer_path(answer.key), json.dumps(box))

    def take_back(self, key):
        try:
            self.answer_path(key).unlink()
        except FileNotFoundError:
            return False
        return True

    def pending(self):
        found = []
        for path in (places.project() / "answers").glob("*.json"):
            try:
                box = json.loads(path.read_text())
                box["key"], box["word"], box["by"], box["at"], box["due"]
            except FileNotFoundError:
                continue  # taken back as we looked
            except (ValueError, KeyError, TypeError):
                path.unlink(missing_ok=True)  # half written, so nobody can say what it was
                continue
            times = {name: box[name] and datetime.fromisoformat(box[name]) for name in ("at", "due")}
            found.append(Answer(box["key"], box["word"], box["by"], **times))
        return sorted(found, key=lambda a: (a.at.timestamp() if a.at else 0, a.key))

    def pressed(self):
        """The issues that the owner held back, also a moment ago."""
        return {a.key for a in self.pending() if a.word in ("stop", "park", "take", "throw")}

    def answers(self):
        now = self.current()
        return [a for a in self.pending() if not a.due or a.due <= now]

    def answered(self, answer):
        if answer in self.pending():  # not one pressed since
            self.take_back(answer.key)
        self.copied = (), 0  # so this sweep keeps a copy that has it

    def set_pause(self, on):
        path = places.home() / "HOLD"
        if on:
            places.write_private(path, "")
        else:
            path.unlink(missing_ok=True)

    def paused(self):
        return (places.home() / "HOLD").exists()

    # ---- moving a ticket
    def start(self, unit, now):
        self.now = now
        with self.reaching():
            self.runner.start(self.tickets.get(unit.key, unit.ticket), now)

    def stop(self, unit, why, now):
        self.now = now
        with self.reaching():
            self.runner.stop(unit.key, why, now)

    def stop_all(self, now, why="Pushboat was stopped"):
        """Everything but the merge of what the owner approved. Returns the keys of what it stopped."""
        self.mainline.stop()
        stopped = {key for key, rec in self.runner.records.items() if rec.active and not (rec.phase == "merge" and self.runner.approved(rec))}
        for key in stopped:
            self.stop_one(key, why, now)
        if self.line.group and (broken := self.line.broken_up()):
            self.line.give_up(broken, now)  # its test ends now, and what it has on GitHub goes at the next sweep
        return stopped

    def stop_one(self, key, why, now):
        try:
            self.runner.stop(key, why, now)
        except Exception as e:
            self.record(key, f"could not stop it: {e}", now)

    def approve(self, unit):
        if rec := self.runner.records.get(unit.key):
            if rec.result.startswith(ASKING[1]):
                rec.push_ok = rec.asked
            else:
                rec.merge_ok, rec.sent_back = rec.asked, False  # they saw it once more
                points.agreed(rec.points)
            self.runner.save()

    def unheard(self, key, question):
        """Whether there is a comment on this issue that its last writer was not given. Pushboat's own question is not one."""
        rec, one = self.runner.records.get(key), (self.tickets or {}).get(key)
        if not rec or not one or rec.heard is None:
            return True
        return any(brief.mark(said) not in rec.heard and not same(said.strip().split("\n")[0], question)
                   for _, said in brief.trusted_ones(self.comments(one, rec.pr)))

    def grant_round(self, unit):
        if rec := self.runner.records.get(unit.key):
            rec.granted += 1
            self.runner.save()

    def save_left_work(self):
        keys = {key for key, rec in self.runner.records.items() if rec.started and not rec.closed}
        lanes.recover(keys, self.settings.main)

    # ---- the tracker
    def tell(self, unit, text):
        rec = self.runner.records.setdefault(unit.key, Record(unit.key, unit.ticket.title, unit.ticket.release))
        if text not in rec.notes:
            rec.notes.append(text)
        self.runner.save()

    def comment_once(self, one, text):
        if not any(same(there, text) for *_, there in self.tracker.comments(one)):
            self.comment(one, text)

    def ask(self, unit, ask):
        """The owner is told first. A tracker that refuses the comment or the label changes nothing about the question."""
        pick = f"\n\nRecommended: {ask['pick']}" if ask.get("pick") and ask["pick"] not in ask["body"] else ""
        text = f"{ask['question']}\n\n{ask['body']}{pick}".replace("@", "@\u200b")  # "@types/node" must not call a person of that name
        with self.reaching():
            if unit.key not in self.told_once or self.told_once[unit.key] != text:
                self.told_once[unit.key] = text
                self.notify(ask["question"], ask["body"])
            self.held(unit, True, lambda: self.comment_once(unit.ticket, text))
            self.history.put("asked", (unit.key, self.current().timestamp(), ask.get("kind", ""), 0))
            self.call_owner(unit, ask)
        self.wrote()

    def held(self, unit, on, first=lambda: None):
        """The needs-you label, put on or taken off. When the tracker refuses it, Pushboat remembers it by itself."""
        if not on:
            self.history.answered(unit.key, self.current().timestamp())
        for step in (first, lambda: self.tracker.label(unit.ticket, NEEDS_YOU, on)):
            try:
                step()
            except (Offline, SignedOut):
                raise
            except Exception as e:
                self.said_once(f"{unit.key} label", f"the tracker refused something about the question: {e}")
                if on:
                    self.remember(unmarked=[unit.key])
        if not on:
            self.let_go_of("unmarked", unit.key)

    def call_owner(self, unit, ask):
        """A line on the pull request from the agents' own GitHub name, which reaches the owner's phone. A tracker tells nobody of
        what is written in their own name."""
        rec = self.runner.records.get(unit.key)
        if not (self.settings.mention and rec and rec.pr):
            return
        try:
            self.login = self.login or self.owner.call("GET", "user")["login"]
            said = f"@{self.login} {ticket.calls_nobody(ask['question'])} The question is on {unit.ticket.url or shown(unit.key)} and on {NAME}'s page."
            if said not in self.called:
                self.called.add(said)
                self.remember(said=[plain_mark(said)])
                self.host.comment(rec.pr, said)
        except (Offline, SignedOut):
            raise
        except Exception as e:
            self.said_once(f"{unit.key} call", f"could not write on the pull request: {e}")

    def give(self, key):
        one = (self.tickets or {}).get(key)
        if not one:
            return
        with self.reaching():
            if NEEDS_YOU in one.labels:
                self.tracker.label(one, NEEDS_YOU, False)
            self.tracker.set_state(one, "ready")
        self.wrote()
        self.marked += 1

    def give_back(self, key, drop=False):
        one, pr = self.tickets[key], self.prs.get(key)
        with self.reaching():
            if drop and pr and pr.state == "OPEN":
                self.host.close(pr.number)
            if drop and pr:
                self.host.delete_branch(key)
            if NEEDS_YOU in one.labels:
                self.tracker.label(one, NEEDS_YOU, False)
            self.tracker.set_state(one, "backlog")
        if drop:
            self.forget(key)
        self.wrote()
        self.marked += 1

    def park(self, unit):
        with self.reaching():
            self.held(unit, True)
            self.history.put("asked", (unit.key, self.current().timestamp(), "parked", 0))
        self.wrote()

    def unpark(self, unit):
        with self.reaching():
            self.held(unit, False)
        self.wrote()

    def mark_merged(self, unit):
        with self.reaching():
            if NEEDS_YOU in unit.ticket.labels:
                self.held(unit, False)
            self.tracker.set_state(unit.ticket, "done")
            if (rec := self.runner.records.get(unit.key)) and unit.pr:
                self.by_hand(rec, unit.pr)
        self.forget(unit.key)

    def by_hand(self, rec, pr):
        """The history of a change that somebody merged on GitHub after its run had ended."""
        if pr.state == "MERGED" and not rec.result.startswith(("merged", "report")):
            rec.by_hand = True
            self.runner.settle(rec, self.ticket(rec.key))
            rec.ended = self.current().timestamp()
            self.history.put("tickets", self.runner.row(rec, "merged", "by you"))
            self.record(rec.key, "merged by you")

    def the_day(self, waiting):
        """What the last day brought, in one notice. A day with nothing in it sends none."""
        since = self.current().timestamp() - 86400
        rows = self.history.all("SELECT result, count(*) AS n FROM tickets WHERE end > ? GROUP BY result", since)
        merged, stopped = (next((row["n"] for row in rows if row["result"] == name), 0) for name in ("merged", "stopped"))
        if merged or stopped or waiting:
            parts = [f"{merged} merged", f"{stopped} stopped" if stopped else "", f"{waiting} {'waits' if waiting == 1 else 'wait'} for you" if waiting else ""]
            self.notify("The last 24 hours", ", ".join(filter(None, parts)) + ".")

    def last_merge(self):
        return self.history.one("SELECT max(end) AS at FROM tickets WHERE result = 'merged'")["at"] or 0

    def cancel(self, unit, why, done=False):
        rec = self.runner.records.get(unit.key)
        if done and rec and (reason := brief.read_report(rec.report).nothing):
            why = f"{why} It said: {reason}"
        with self.reaching():
            if NEEDS_YOU in unit.ticket.labels:
                self.held(unit, False)
            self.comment_once(unit.ticket, why)
            self.tracker.set_state(unit.ticket, "done" if done else "canceled")
        self.forget(unit.key)

    def cause_gone(self, unit, cause, since):
        """Whether what stopped several issues at once is over. What only a new run can show is tried every two hours."""
        one = (self.tickets or {}).get(unit.key)
        if not one:
            return False
        if cause.startswith("refused: "):
            return not self.runner.why_not(one)
        return since >= timedelta(hours=2)

    def try_guards(self, now):
        """Once a day: each protection is given something that it must refuse."""
        if now.timestamp() - self.guards_at < 86400 or not self.aside:
            return
        self.guards_at, why = now.timestamp(), agent.try_guards(self.settings.sandbox)
        self.unguarded = why
        if why:
            self.record("-", why)

    def troubles(self):
        """[(what is wrong, what it means)] for the checkup."""
        found = [(f"{name} could not be read {times} times", error) for name, (times, error) in self.odd.items() if times >= 3]
        found += [("A protection does not hold", self.unguarded)] if self.unguarded else []
        found += [("The list of issues has no new copy", self.copy_failed)] if self.copy_failed else []
        found += [("A rule of the project says nothing", f"The line `{name.split(': ')[1]}:` in .pushboat/{name.split(': ')[0]} has nothing that can be read behind it.") for name in self.rules.unread]
        found += [("A row for models has a mistake", why) for why in self.settings.wrong_rows()]
        found += [(f"GitHub's rules for {self.settings.main} stop every merge", why) for why in self.host.unmet_rules()] if self.last_read.get("GitHub") else []
        night = self.mainline.box["last_night"]
        if self.rules.nightly and night and night["passed"] is None:
            found.append(("The last night's tests did not finish", night["failed"]))
        elif self.rules.nightly and night and not night["passed"]:
            found.append(("The last night's tests failed", night["failed"]))
        elif self.rules.nightly and night and self.current().timestamp() - night["at"] > LATE and lanes.head(f"refs/heads/{self.settings.main}") != night["commit"]:
            found.append(("The night's tests did not run", "The last result is older than a day and a half."))
        return found

    def start_anyway(self, unit):
        self.remember(anyway=[unit.key])

    def forget(self, key):
        """For a ticket that is over: its record and its branch go."""
        self.runner.drop(key)
        if lanes.repo().exists():
            lanes.forget(key)
        self.wrote()

    def mend_main(self, unit, state):
        """The one open issue that repairs main, filed when there is none. This unit waits for it."""
        names = state.split(": ", 2)[-1]
        if there := [key for key in self.remembered()["mends"] if key in self.tickets or key in self.just_filed]:
            with self.reaching():
                self.tracker.block(unit.ticket, there[-1])
            self.wrote()
            return there[-1]
        rec, main = self.runner.records.get(unit.key), self.settings.main
        body = (f"Filed by {NAME}. The branch {main} fails its own check, so every change that takes it in fails too.\n\n### Goal\n\n{names} passes on {main} again.\n\n"
                f"### Done when\n\nThe check passes, and no test was removed or made weaker for it.\n\n### How to check\n\n{self.rules.check or names}\n\n"
                f"### What it printed\n\n```\n{brief.telling(rec.failed if rec else '', 4000).replace('```', chr(39) * 3)}\n```\n")
        key = self.file(f"Repair {main}: {names[:80]}", body, 1, blocks=unit)
        self.remember(mends=[key])
        self.just_filed.append(key)
        self.notify(f"The branch {main} is broken", f"{shown(key)} repairs it, and the other issues wait for that.")
        return key

    def night_failed(self, command, said_, merge):
        """One urgent issue for a night's test that fails, with the merge that it began at."""
        if any(key in self.tickets for key in self.remembered()["nights"]):
            return
        since = f"It passed before this merge: {merge[1]} ({merge[0][:9]})." if merge else "It is not known since when: no earlier night passed."
        body = (f"Filed by {NAME} after the night's tests.\n\n### Goal\n\n`{command}` passes on {self.settings.main} again.\n\n### Done when\n\nIt passes, and no test was removed "
                f"or made weaker for it.\n\n### Where\n\n{since}\n\n### How to check\n\n{command}\n\n### What it printed\n\n```\n{said_[-4000:].replace('```', chr(39) * 3)}\n```\n")
        with self.reaching():
            key = self.tracker.file(f"The night's tests fail: {command[:70]}", body, 1)
        self.remember(filed=[key], nights=[key])
        self.wrote()
        self.notify("The night's tests failed", f"{shown(key)} repairs it. {since}")

    def file_fault(self, rec, fault, one):
        """The key of the issue in the backlog that a proven fault becomes once its change is in. "" when there is none, as when this merge has filed
        its share. One that has an open issue from an earlier merge gets that one. It is never marked ready."""
        if not self.settings.file_faults:
            return ""
        proof, rows = fault["proof"], [Filed.read(row) for row in self.remembered()["faults"]]
        this = Filed(plain_mark(f"{proof['file']} {fault['says']}"), "", str(rec.pr), str(proof["line"]), proof["file"], proof["severity"], points.plain(fault["says"]))
        known = {*(self.tickets or ()), *self.just_filed}  # two changes of a group end in one sweep
        for row in reversed(rows):
            if row.key in known and this.same(row):
                return row.key
        if sum(row.pull == this.pull for row in rows) >= FILED:
            return ""
        before = "It was there before that change." if fault["before"] else "That change brought it."
        says = lambda most: points.plain(fault["says"], most).replace("@", "@\u200b")  # as in ask: nobody is called
        files = "".join(f"\n\nIt needs the file `{name}`:\n\n```\n{text.replace('```', chr(39) * 3)}\n```" for name, text in proof.get("files") or () if text)
        way = brief.shown_with(proof).replace("```", chr(39) * 3)
        shows, check = ("The command below no longer shows it", f"```\n{way[2:]}\n```") if way.startswith("$ ") else ("It is repaired", way)
        body = (f"Filed by {NAME}. The review of {shown(rec.key)} proved it, and that change is merged. {before}\n\n### Goal\n\nThis is gone: {says(points.MOST)}.\n\n"
                f"### Done when\n\n{shows}, and a test holds it.\n\n### Where\n\n`{proof['file']}:{proof['line']}`\n\n### How to check\n\n{check}{files}\n\n"
                f"### What it printed\n\n```\n{proof['output'][:3000].replace('```', chr(39) * 3)}\n```\n")
        try:
            key = self.tracker.file(says(120), body, {"S1": 1, "S2": 2, "S3": 3}.get(proof["severity"], 4), ready=False, like=one)
        except (Offline, SignedOut):
            raise
        except Exception as e:
            self.said_once("faults", f"could not file a fault: {e}")
            return ""
        self.remember(faults=[str(this._replace(key=key))])
        self.just_filed.append(key)
        self.record(rec.key, f"filed {shown(key)}, a fault that did not stop it")
        self.wrote()
        return key

    def file(self, title, body, priority, blocks=None):
        with self.reaching():
            key = self.tracker.file(title, body, priority, blocks=blocks and blocks.ticket, like=blocks and blocks.ticket)
        self.remember(filed=[key])
        self.wrote()
        return key

    def split(self, unit, parts):
        made = []
        with self.reaching():
            for n, part in enumerate(parts, 1):
                hidden = ("This is one part of several. People who use the project must not see it before the last one is in: keep it switched off, or out of the way."
                          if n < len(parts) else "This is the last part. Switch on what the parts before it left switched off." if len(parts) > 1 else "")
                body = ticket.written(part["goal"], part["done"], note=f"Part of {shown(unit.key)}: {unit.ticket.title}\n\n{hidden}")
                made.append(self.tracker.file(part["title"], body, unit.ticket.priority, after=made[-1:], like=unit.ticket))
            for other in list((self.tickets or {}).values()):  # what waited for this one waits for its last part
                if unit.key in other.blockers and made:
                    self.tracker.block(other, made[-1])
            into = f"split into {' and '.join(map(shown, made))}"
            self.comment_once(unit.ticket, f"Work on this issue was {into}.")
            self.tracker.set_state(unit.ticket, "canceled")
        if (rec := self.runner.records.get(unit.key)) and rec.started:
            self.history.put("tickets", self.runner.row(rec, "stopped", into))
        self.remember(filed=made, closed=[unit.key])
        self.forget(unit.key)
        return made

    def remembered(self):
        """What Pushboat filed itself, the tickets an earlier plan took, those it split, and those the owner let start though
        one in front of them was canceled."""
        return {"filed": [], "covered": [], "closed": [], "anyway": [], "mends": [], "nights": [], "faults": [], "said": [], "unmarked": [],
                **memory.read(places.project() / "filed.json")[0]}

    def remember(self, **more):
        kept = {name: [*dict.fromkeys([*keys, *more.get(name, ())])][-2000:] for name, keys in self.remembered().items()}
        places.write_kept(places.project() / "filed.json", json.dumps(kept))

    def let_go_of(self, name, key):
        kept = self.remembered()
        if key in kept[name]:
            kept[name].remove(key)
            places.write_kept(places.project() / "filed.json", json.dumps(kept))

    # ---- the calls that use a model
    def ask_model(self, role, prompt, text, key="", about=""):
        """The answer. Beside the sweep it raises Later until there is one, so that ten minutes of thought hold up no other issue.
        about: what it is asked for. An answer to an earlier question, or one from hours ago, is counted and not used."""
        if not self.aside:
            return self.ask_now(role, prompt, text, key)
        for old, (thread, box) in list(self.thinking.items()):
            if not thread.is_alive() and (old[:2] == (role, key) and old[2] != about or self.current().timestamp() - box["asked"] > OLD_ANSWER):
                del self.thinking[old]
                with suppress(Exception):
                    self.take_in(*old[:2], box)
        if (role, key, about) not in self.thinking:
            box = {"asked": self.current().timestamp()}

            def think():
                try:
                    box["answer"] = self.call_model(role, prompt, text, key)
                except BaseException as e:
                    box["error"] = e
            thread = threading.Thread(target=think, daemon=True)
            self.thinking[role, key, about] = thread, box
            thread.start()
        thread, box = self.thinking[role, key, about]
        if thread.is_alive():
            raise Later(f"{role} for {key}")
        del self.thinking[role, key, about]
        return self.take_in(role, key, box)

    def call_model(self, role, prompt, text, key):
        path = places.home() / "runs" / f"{role}-{self.current().timestamp():.0f}-{key}.jsonl"
        try:
            return path, agent.ask(self.settings.role(role), prompts.read(prompt, places.home()), text, transcript=path)
        except Exception as e:
            e.transcript = path
            raise

    def take_in(self, role, key, box):
        """An answer from beside the sweep: its tokens and limits are written down here, on the sweep's own thread."""
        error = box.get("error")
        path = error.transcript if error is not None and hasattr(error, "transcript") else box["answer"][0] if "answer" in box else None
        if path:
            self.count(path, role, self.settings.role(role)["model"], key)
        if isinstance(error, agent.LimitReached):
            self.limit_seen(error)
        if error is not None:
            raise error
        return box["answer"][1]

    def limit_seen(self, e):
        soon = e.until - self.current() <= timedelta(hours=5)  # a later reset can only be the weekly limit's
        self.history.put("limits", (self.current().timestamp(), "session" if soon else "weekly", 100, e.until.timestamp()))

    def ask_now(self, role, prompt, text, key=""):
        chosen = self.settings.role(role)
        path = places.home() / "runs" / f"{role}-{self.current().timestamp():.0f}-{key}.jsonl"
        try:
            return agent.ask(chosen, prompts.read(prompt, places.home()), text, transcript=path)
        except agent.LimitReached as e:
            self.limit_seen(e)
            raise
        finally:
            self.count(path, role, chosen["model"], key)

    def count(self, path, role, model, key):
        lines = agent.read_lines(path)
        if not lines:
            return
        tokens, at = logs.read_run(lines), self.current().timestamp()
        logs.add_run_tokens(self.history, at, "o", tokens)
        self.history.put("runs", (str(path), key, "plan" if role == "planning" else role, "claude", model, at, at,
                                  tokens.fresh, tokens.reread, tokens.written, tokens.peak, tokens.steps, "first", "ok",
                                  json.dumps(tokens.sources)))

    def investigate(self, unit, state):
        if unit.ticket.distrust:
            raise ValueError(unit.ticket.distrust)
        rec = self.runner.records.get(unit.key)
        last = self.history.one("SELECT id FROM runs WHERE ticket = ? AND role IN ('writer', 'reviewer') ORDER BY end DESC",
                                unit.key)
        report = agent.last_message_in(agent.read_lines(last["id"])) if last else ""
        with self.reaching():
            comments = self.comments(unit.ticket, rec.pr if rec else 0)
        text = brief.investigation(unit.ticket, state, comments, report, rec.failed if rec else "", rec.points if rec else ())
        answer = self.ask_model("investigation", "investigation.md", text, unit.key, f"{state} {rec.n if rec else ''}")
        decision = said(answer, "decision")
        if decision not in DECISIONS:
            raise ValueError(f"the investigation decided {decision!r}, which is no decision")
        found = {"decision": decision, **{name: said(answer, name) for name in ("cause", *DECISIONS[decision])}}
        if decision == "split":
            parts = answer.get("parts")
            if not isinstance(parts, list) or not parts:
                raise ValueError("the investigation gave no parts")
            found["parts"] = [{name: said(part, name) for name in ("title", "goal", "done")} for part in parts]
        return found

    def backlog(self, units):
        with self.reaching():
            self.read()
        return planning.offer(self.tickets.values(), units, set(self.remembered()["covered"]), self.settings.hold_labels)

    def plan(self, waiting, units):
        text = brief.planning(waiting, [u.ticket for u in units if u.ready])
        return planning.check(self.ask_model("planning", "planning.md", text), waiting)

    def file_planned(self, planned, undecided, units):
        with self.reaching():
            made = planning.file_all(planned, units, lambda title, body, priority, after:
                                     self.tracker.file(title, body, priority, after=after))
            self.remember(filed=made, covered=[t.key for one in planned for t in one["covers"]])
            for one, key in zip(planned, made):
                for covered in one["covers"]:
                    self.comment_once(covered, f"Covered by {shown(key)}.")
                    self.tracker.set_state(covered, "canceled")
        self.wrote()
        return made

    def notify(self, title, text):
        if self.settings.notify:
            notify.send(title, text)

    # ---- for the page and the program, from the last reading
    def standing(self):
        """Where each ticket stands. The program sweeps again soon while this keeps changing."""
        return {"": self.marked, "line": json.dumps(self.line.box), **{key: (rec.phase, rec.result, rec.closed, rec.stopping, rec.hold, rec.asked, rec.fixes, rec.handoffs, rec.proc and rec.proc["pid"])
                for key, rec in self.runner.records.items()}}

    def ended(self):
        """The agents and checks that left their exit code and that no sweep has taken in yet."""
        runs = [rec.run for rec in self.runner.records.values() if rec.active and rec.proc] + list(filter(None, [self.line.run()]))
        return {run.transcript for run in runs if agent.exit_code(run) is not None}

    def live(self):
        return {key: page.Live(key, rec.lane, rec.started,
                               [{"k": k, "slot": slot, "a": a, "b": b, "note": note} for k, slot, a, b, note in rec.spans],
                               rec.tokens, rec.lines, rec.fixes,
                               bool(rec.lane or rec.proc or rec.phase == "write" and not rec.spans), not rec.lane and rec.phase in ("publish", "check", "merge"))
                for key, rec in self.runner.records.items() if rec.active}

    def open_tickets(self):
        return list((self.tickets or {}).values())

    def release_lists(self):
        return self.releases

    def read_at(self):
        found = {name: self.last_read[name].timestamp() for name in ("GitHub", "Issues") if name in self.last_read}
        return {"Lanes": self.current().timestamp(), **found}

    def hold(self, now):
        if self.lanes_away():
            self.away_since = self.away_since or now.timestamp()
            return {"kind": "lanes", "since": self.away_since, "until": None}
        self.away_since = None
        if self.offline:
            return {"kind": "offline", "since": self.offline_since.timestamp(), "until": None}
        if found := self.allowance():
            row = self.history.one("SELECT at FROM limits ORDER BY at DESC LIMIT 1")
            return {"kind": found[1], "since": row["at"] if row else now.timestamp(), "until": found[0]}
        if self.disk_free() < self.settings.disk_floor_gb:
            self.disk_since = self.disk_since or now.timestamp()
            return {"kind": "disk", "since": self.disk_since, "until": None}
        self.disk_since = None
        return None

    def running(self):
        """(record, the pid of its agent or check) for each one that runs."""
        return [(rec, rec.proc["pid"]) for rec in self.runner.records.values() if rec.active and rec.proc]

    def trees(self):
        found = {f"Check {rec.slot}" if rec.phase == "check" else f"Lane {rec.lane}": pid for rec, pid in self.running() if agent.running(rec.run)}
        group, run = self.line.group, self.line.run()
        test = group and group["test"]
        if test and run and agent.running(run):
            found[f"Check {test['place']}"] = run.pid
        return found

    def is_ours(self, pid):
        table = agent.processes()
        roots = {root for _, root in self.running()} | ({run.pid} if (run := self.line.run()) else set())
        return pid in roots or pid in table and table[pid][1] in roots or any(pid in agent.under(table, r) for r in roots)
