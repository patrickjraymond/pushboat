"""The belt: one sweep over every open ticket. What state it is in, what shows that it does not stand still, and whose step comes next.

Everything it decides is in ROWS and in `Belt.proof`. It reads and moves nothing itself: that is the world's part (world.py)."""
from __future__ import annotations

import json
import re
import time
from dataclasses import replace
from datetime import datetime, timedelta
from typing import NamedTuple

from pushboat import memory, prompts, settings as places
from pushboat.shapes import ANSWERS, GAP, MARKS, SENT_BACK, TAKEN_BACK, Later, Offline, Proof, shown
from pushboat.ticket import parts

IN_LINE = 3
PLAN_AGAIN = timedelta(minutes=30)
AGAIN, AGAIN_AFTER = 1, 30
ANSWER_TRIES = 5
TAKES_BACK = 2  # times that code takes one question back to see if its cause is gone
QUIET = 180
LOOKS = 2  # in a row at which an issue shows no proof, before the belt takes its next step
SILENT = 5  # minutes without a sign of life, from which a writer's time no longer counts as writing
TELL_AFTER = timedelta(minutes=5)  # of a hold that only the owner can end
NEW_WAIT = timedelta(hours=2)  # without a wait for GitHub, and the next one is a new one
SIGN_IN_AGAIN = timedelta(minutes=10)
STARTS_WITHIN = 10  # minutes until what the belt just started has to show something
FILED = "Filed by Pushboat"
HELD_AT = {"merge": "Held by you. Continue asks about the merge again", "part": "Held by you. Continue builds the rest"}


class Row(NamedTuple):
    state: str
    step: str
    minutes: int = 0  # of rest before the step. What runs has none: it shows a proof, or the step comes
    tries: int = 1
    ask: str = ""  # the kind of question, in prompts/questions.toml


HOLDS = {"guard": ("Agents are not kept in", "A protection did not hold when it was tried, so nothing new starts. The checkup says which."),
         "disk": ("There is no room on the disk", "Nothing new starts. Make room, and work goes on by itself."),
         "lanes": ("The disk with the working copies is away", "Connect it again, and work goes on by itself."),
         "sign-in": ("Claude is signed out", "Sign in again in Terminal with `claude`, or give a new token in Settings, Agents. One issue tries again every 10 minutes.")}

OVER = Row(r"^over its time", "investigate", ask="split")
ROWS = (
    OVER,
    Row(r"^merged without the runner|^ended: merged$", "mark"),
    Row(r"^waits for the owner|^blocked by|^may not start", ""),
    Row(r"^its blocker was canceled", "ask", ask="dropped"),
    Row(r"^ready to start", "restart"),
    Row(r"^the owner approved", "restart", tries=12),
    Row(r"^the owner answered|^its fix is done", "restart", tries=4),
    Row(r"^running, writing", "restart"),
    Row(r"^running, conflicts with its base", "settle"),
    Row(r"^running", "restart"),
    Row(r"^conflicts with its base", "settle"),
    Row(r"^pull request closed", "ask", ask="closed"),
    Row(r"^refused: ", "restart", 10, 12),
    Row(r"^ended: waits for approval to merge a part", "ask", ask="part"),
    Row(r"^ended: waits for approval to merge", "ask", ask="merge"),
    Row(r"^ended: waits for approval to push", "ask", ask="push"),
    Row(r"^ended: report posted", "ask", ask="report"),
    Row(r"^ended: nothing to change", "cancel"),
    Row(r"^ended: the main branch fails", "mend"),
    Row(r"^stopped without a word|^ended: (stopped|check (not finished|could not run)|review gave no verdict|conflicts with|"
        r"base not merged in|writer stopped early|agent not signed in|GitHub lost|the project's `Before a lane`)", "restart"),
    Row(r"^ended: merge refused: .*(was modified|try (the merge )?again|out of date|not up to date)", "restart", 2, 2),
    Row(r"^ended: (fix rounds|merge refused|too many handoffs|writer could not do it)", "investigate"),
    Row(r"^no run on record", "investigate", 10),
    Row(r"", "investigate"),
)
WHO = {"mend": "code", "mark": "code", "cancel": "code", "restart": "code", "settle": "code", "again": "code",
       "investigate": "investigation", "ask": "owner"}
STARTS = ("restart", "settle", "investigate", "again")
# Stops with one cause outside the ticket. Every ticket such a cause stops shares one question.
SHARED = re.compile(r"^refused: |^ended: (check could not run|agent not signed in|GitHub lost|the project's `Before a lane`)")


def row_for(state):
    return next(r for r in ROWS if re.search(r.state, state))


def not_ready_goal(body):
    """Whether the text says itself what should be true, so that no line of ours is taken for it."""
    return bool(re.search(r"^\W*goal\b", body, re.I | re.M))


def kind_of(state):
    """The state with its numbers, keys and commits taken out, so the same stop on two tickets reads the same."""
    return re.sub(r"[A-Za-z]+-\d+|\b[0-9a-f]{7,40}\b|\d+", "N", ":".join(state.split(":")[:2]))[:120]


def state_of(u, waiting_on=""):
    """What a ticket is doing or how it ended, in words the table knows. waiting_on is "owner" or "fix" once the belt
    asked or filed."""
    pr = u.pr
    is_open = bool(pr) and pr.state == "OPEN"
    conflicts = is_open and pr.mergeable == "CONFLICTING"
    if u.writing:
        return "running, writing"
    if u.running:
        if conflicts:
            return "running, conflicts with its base"
        if is_open and pr.mergeable == "MERGEABLE" and not pr.checks:
            return "running, no check started"
        return "running, its change is open" if is_open else "running, waiting"
    if u.pr_ended == "MERGED":
        return "ended: merged" if u.result == "merged" else "merged without the runner"
    if u.approved:
        return "the owner approved"
    if u.held:
        return "waits for the owner"
    if waiting_on == "owner" and not u.unfit:  # its mark can also be gone because the owner took the ticket back
        return "the owner answered"
    if u.ticket.blockers:
        return "blocked by " + ", ".join(u.ticket.blockers)
    if u.unfit and not (u.unfit == TAKEN_BACK and u.result.startswith("waits for approval")):  # that one starts nothing
        return "may not start: " + u.unfit
    if u.ticket.dropped and u.new:
        return "its blocker was canceled: " + " and ".join(map(shown, u.ticket.dropped))
    if waiting_on == "fix":
        return "its fix is done"
    if u.pr_ended == "CLOSED":
        return "pull request closed"
    if conflicts:
        return "conflicts with its base"
    if u.refusal:
        return "refused: " + u.refusal
    if u.result:
        return "ended: " + u.result
    return "ready to start" if u.new else "stopped without a word" if u.run else "no run on record"


def next_step(row, kept):
    """Each step once, then the next one up: code, one investigation, the owner. A try lost to an outage or to sleep is
    not one. A stop with no question of its own asks the owner nothing they can answer, so code goes round once more
    before they hear of it."""
    if row.step in ("", "ask"):
        return row.step
    if kept.get("tried_again") and kept["seen"] and kept["tried_again"] == kind_of(kept["seen"][0]):  # code took this question back once to see if its cause was gone, and it is not
        return "ask"
    if WHO[row.step] == "code" and (kept["free"] or kept["tries"].get(row.state, 0) < row.tries):
        return row.step
    if not kept["investigated"] and row.step != "mark":
        return "investigate"
    return "ask" if row.ask or row.step == "mark" or kept["again"] >= AGAIN else "again"


def new_unit():
    return {"seen": None, "waited": 0, "total": 0, "tries": {}, "investigated": False, "free": False, "waiting_on": "",
            "again": 0, "ask": None, "parked": "", "first": "", "proof": None, "bare": 0, "told": ""}


SHARED_FILES = re.compile(r"(^|/)(package(-lock)?\.json|yarn\.lock|pnpm-lock\.yaml|project\.(yml|pbxproj)|Package\.swift|Cargo\.(toml|lock)|go\.(mod|sum)|pyproject\.toml"
                          r"|requirements\S*\.txt|Gemfile\S*|README\.md|CHANGELOG\.md)$", re.I)


CODE = re.compile(r"\.(jsx?|tsx?|mjs|cjs|vue|svelte|astro|py|rb|php|go|rs|java|kts?|swift|mm?|c|h|cc|cpp|hpp|cs|fs|scala|clj|exs?|dart|lua|r|jl|pl|sh|zsh|bash|sql|html?|css|scss|sass|less"
                  r"|json|ya?ml|toml|xml|plist|strings|md|mdx|txt|csv|graphql|proto|tf|gradle)$", re.I)
PRODUCTS = re.compile(r"^(Node|Next|Vue|Nuxt|React|Three|Express|D3|Ember|Backbone|Chart|Alpine)\.js$", re.I)


def files_named(body):
    """The files that an issue names under Where, but for those that nearly every change touches."""
    text = re.sub(r"\w+://\S+", "", parts(body)["where"])
    return {path.removeprefix("./") for path in re.findall(r"[\w./-]*[\w-]\.[A-Za-z]\w{0,7}\b", text)
            if CODE.search(path) and not SHARED_FILES.search(path) and not PRODUCTS.match(path)}


def beyond(links, keys):
    """These keys and everything that they lead to. links: {key: the keys that it waits for}."""
    found, left = set(), list(keys)
    while left:
        if (key := left.pop()) not in found:
            found.add(key)
            left += links.get(key, ())
    return found


def words(state, u):
    """Why a ticket waits, as the page says it."""
    if state.startswith("may not start: "):
        return u.unfit
    if state.startswith("blocked by "):
        keys = [shown(k) for k in u.ticket.blockers]
        return f"Waits for {' and '.join(keys) if len(keys) < 3 else ', '.join(keys)} to merge"
    if state == "waits for the owner":
        return "Carries the needs-you label"
    if state.startswith("refused: "):
        return "Could not start: " + u.refusal
    if state.startswith("ended: "):
        return "Stopped: " + u.result
    return {"pull request closed": "Its pull request was closed", "conflicts with its base": "Its change conflicts with the main branch",
            "stopped without a word": "Its last run was cut off"}.get(state, state.capitalize())


class Belt:
    def __init__(self, home, world, now, project=None):
        """project: the folder of the repository's own files, when that is not `home`. world: None for the page, which only reads the state. So what the page
        calls (`queue` and `goes_on`) asks the world nothing."""
        self.home, self.w, self.now = home, world, now
        self.file = path = (project or home) / "belt.json"
        self.state = {"units": {}, "counted_at": None, "offline": None, "kinds": [], "lined_up": None, "idle": None, "quiet": 0,
                      "merged": 0}
        self.state.update(memory.read(path)[0])
        self.holding, self.lanes, self.units, self.circle = "", set(), {}, set()  # what a look finds before its first step

    # ---- one sweep
    def sweep(self):
        began = time.monotonic()
        before, self.state["counted_at"] = self.state["counted_at"], None
        try:
            units = self.w.units()
        except Offline as e:
            units = None
            self.go_offline(e)
        (self.home / "beat").write_text(self.now.isoformat())
        if units is not None:
            back = self.come_back()
            self.do("saving left work", self.w.save_left_work)
            if self.do("answers", self.take_answers, units):  # what is ready changed, and what was just marked can start now
                units = self.w.units()
            units = [u for u in units if u.ticket.state not in ("done", "canceled")]
            gap = self.now - datetime.fromisoformat(before) if before else timedelta()
            if gap > GAP:
                self.record("slept", "-", f"{gap.total_seconds() / 60:.0f} minutes")
            self.do("open questions", self.answered_by_itself, units)
            self.do("stops of one kind", self.many_alike, units)
            self.sign_in_seen(units)
            self.holding = self.why_held()
            self.tell_of_hold()
            if not self.holding:
                self.state["counted_at"] = self.now.isoformat()
            minutes = gap.total_seconds() / 60 if gap <= GAP else 0
            started = self.look(units, minutes, cut_off=back or gap > GAP)
            self.do("waits for GitHub", self.tell_of_github, units)
            if not self.holding:
                self.do("nothing shipping", self.ship_something, units, started, minutes)
                self.do("nobody works on it", self.tell_of_nobody, units)
                self.do("nothing may start", self.ask_if_nothing_may_start, units, started)
                self.do("lining up work", self.line_up, units)
            self.do("notice of the day", self.the_day, units)
        if self.state["counted_at"] and (took := time.monotonic() - began) > 60:  # a sweep that took long is no sleep of this Mac
            self.state["counted_at"] = (self.now + timedelta(seconds=took)).isoformat()
        self.save()

    def do(self, name, run, *args):
        """One step that fails is one line in the record. The rest of the sweep goes on."""
        try:
            return run(*args)
        except Exception as e:
            self.record("code", "-", f"the {name} step failed: {e}")

    def save(self):
        places.write_kept(self.file, json.dumps(self.state, indent=1))

    def record(self, who, key, what):
        with open(self.home / "record.tsv", "a") as f:
            f.write(f"{self.now.isoformat()}\t{who}\t{key}\t{' '.join(what.split())[:600]}\n")

    def stop_all(self):
        """Every agent and check at once, also while GitHub is silent. Their work is saved. Starting one again is not a
        try of its issue: the owner stopped it, nothing went wrong."""
        for key in self.w.stop_all(self.now, "stopped by you"):
            if key in self.state["units"]:
                self.state["units"][key]["free"] = True
            self.record("owner", key, "stopped with everything else")
        self.save()

    # ---- holds
    def why_held(self):
        if self.w.lanes_away():
            return "lanes"  # nothing at all starts, also not what the owner approved
        if self.w.paused():
            return "paused"
        if not getattr(self.w, "room", lambda: True)():
            return "disk"
        if getattr(self.w, "unguarded", ""):
            return "guard"
        lost = self.state.get("signed_out")
        if lost and self.now - datetime.fromisoformat(lost) < SIGN_IN_AGAIN:
            return "sign-in"
        until = self.w.allowance_until()
        return "allowance" if until and until > self.now else ""

    def tell_of_hold(self):
        """One notice of a hold that only the owner can end, once it lasted a few minutes."""
        what = self.holding if self.holding in HOLDS else "sign-in" if self.state.get("signed_out") else ""
        kept = self.state.get("hold") or {}
        if kept.get("kind") != what:
            kept = {"kind": what, "since": self.now.isoformat(), "told": False}
        if what and not kept["told"] and self.now - datetime.fromisoformat(kept["since"]) >= TELL_AFTER:
            kept["told"] = True
            self.w.notify(*HOLDS[what])
            self.record("owner", "-", f"told of a hold: {HOLDS[what][0]}")
        self.state["hold"] = kept

    def tell_of_github(self, units):
        """One notice for the whole project when changes wait for something that only GitHub or the owner can end. When that was over for a while and comes
        again, it is a new wait with a new notice."""
        told = {title: at for title, at in self.state.get("github_told", {}).items() if self.now - datetime.fromisoformat(at) < NEW_WAIT}
        self.state["github_told"] = told
        for title, text in sorted({tuple(u.proof.tell) for u in units if u.running and u.proof and u.proof.tell}):
            if title not in told:
                self.w.notify(title, text)
                self.record("owner", "-", f"told of a hold: {title}")
            told[title] = self.now.isoformat()

    def answered_by_itself(self, units):
        """Takes a question back when its cause is gone, or when the owner put the issue back in ready without pressing anything."""
        for u in units:
            kept = self.kept(u)
            ask = kept["ask"]
            if not (ask and u.held and kept["waiting_on"] == "owner") or u.running:
                continue
            asked_at = datetime.fromisoformat(ask["at"])
            if u.ticket.ready_since > ask.get("ready", "~"):
                self.go_on(u, kept, "start", ask)
                self.record("owner", u.key, "put it back in ready, which answers the question")
            elif ask.get("group") and kept.get("taken_back", 0) < TAKES_BACK and getattr(self.w, "cause_gone", lambda *_: False)(
                    u, ask["cause"], (self.now - asked_at) / (1 + 5 * kept.get("taken_back", 0))):
                self.w.unpark(u)
                u.held = False
                kept.update(new_unit(), waiting_on="owner", taken_back=kept.get("taken_back", 0) + 1, tried_again=kind_of(ask["cause"]))
                self.record("code", u.key, f"{ask['cause']} -> its cause is gone, so the question is taken back")

    def the_day(self, units):
        """One notice a day, at the hour that the owner chose."""
        here, hour = self.now.astimezone(), getattr(self.w.settings, "day_hour", -1)
        if hour < 0 or here.hour < hour or self.state.get("told_day") == str(here.date()) or not hasattr(self.w, "the_day"):
            return
        first, self.state["told_day"] = "told_day" not in self.state, str(here.date())
        if not first or here.hour == hour:  # not at once when it is installed in the evening
            self.w.the_day(sum(u.held and self.kept(u)["waiting_on"] == "owner" for u in units))

    def many_alike(self, units):
        """One notice when three issues stop in the same way within two hours: it is not about any one of them."""
        seen = [one for one in self.state.get("alike", []) if self.now - datetime.fromisoformat(one[2]) < timedelta(hours=2)]
        known = {(key, kind) for key, kind, _ in seen}
        for u in units:
            state = state_of(u)
            if state.startswith("ended: ") and not re.search(r"approval|merged|report|nothing to change|stopped by you|main branch|not signed in", state) and (u.key, kind_of(state)) not in known:
                seen.append([u.key, kind_of(state), self.now.isoformat()])
        told = {kind: at for kind, at in (self.state.get("alike_told") or {}).items() if self.now - datetime.fromisoformat(at) < timedelta(hours=12)}
        for kind in {kind for _, kind, _ in seen} - set(told):
            keys = [key for key, one, _ in seen if one == kind]
            if len(keys) >= 3:
                self.w.notify(f"{len(keys)} issues stopped in the same way", f"{kind.removeprefix('ended: ').strip().capitalize()}. The cause may be outside of them.")
                self.record("owner", "-", f"told that {len(keys)} issues stopped alike: {kind}: {', '.join(map(shown, keys))}")
                told[kind] = self.now.isoformat()
        self.state["alike"], self.state["alike_told"] = seen, told

    def sign_in_seen(self, units):
        """A run that ended because Claude was signed out holds every start: each one would end the same way. One issue tries again
        every ten minutes, and what then works for a while ends the hold."""
        for u in units:
            if not u.run:
                continue
            lost = self.state.get("signed_out")
            if u.result.startswith("agent not signed in") and u.run.ended and (not lost or u.run.ended > datetime.fromisoformat(lost)):
                self.state["signed_out"] = u.run.ended.isoformat()
            elif lost and u.run.started and u.run.started >= datetime.fromisoformat(lost) and (
                    u.result and not u.result.startswith("agent not signed in") or u.writing and self.now - u.run.started > timedelta(minutes=2)):
                self.state["signed_out"] = None

    def go_offline(self, why):
        if not self.state["offline"]:
            self.record("offline", "-", str(why))
            self.state["offline"] = self.now.isoformat()

    def come_back(self):
        if not self.state["offline"]:
            return False
        self.state["offline"] = None
        self.record("online", "-", "work carries on")
        return True

    # ---- the owner's answers
    def take_answers(self, units):
        """Acts on what is due. Whether a ready mark was put on or taken off."""
        by_key, marked = {u.key: u for u in units}, False
        for answer in self.w.answers():
            u, name = by_key.get(answer.key), f"{answer.key} {answer.word}"
            try:
                if answer.word in MARKS:
                    marked = True
                    self.mark_or_take(answer, u)
                elif u and answer.word in ANSWERS:
                    ask = self.kept(u).get("ask") or {}
                    for one in [u, *self.same_cause(units, u, ask)]:
                        self.answer(one, answer, ask)
                        self.record("owner", one.key, f"answered {answer.word}")
                    self.save()
            except Later:
                continue  # the answer stays until the model has said how
            except Offline:
                raise
            except Exception as e:  # one that cannot be carried out holds up no other
                if not self.w.online():
                    raise
                failed = self.state.setdefault("failed_answers", {})
                failed[name] = failed.get(name, 0) + 1
                self.record("code", answer.key, f"the answer {answer.word} could not be carried out: {e}")
                if failed[name] < ANSWER_TRIES:
                    continue
                self.w.notify(f"{shown(answer.key)}: your answer could not be carried out", str(e)[:200])
            self.state.get("failed_answers", {}).pop(name, None)
            self.w.answered(answer)
        return marked

    def mark_or_take(self, answer, u):
        """The ready mark, put on or taken off from the page. What was known about the ticket until now is over."""
        if answer.word == "ready":
            self.w.give(answer.key)
        elif u:
            if u.running:
                self.stop(u, "taken back by you")
            self.w.give_back(answer.key, drop=answer.word == "throw" or bool(u.run))  # an undone start leaves nothing
        self.state["units"].pop(answer.key, None)
        self.record("owner", answer.key, {"ready": "marked it ready", "take": "took it back", "throw": "took it back and threw its work away"}[answer.word])
        self.save()

    def same_cause(self, units, u, ask):
        if not ask.get("group"):
            return []
        return [x for x in units if x is not u and (self.kept(x).get("ask") or {}).get("group") == ask["group"]]

    def answer(self, u, answer, ask):
        kept, word = self.kept(u), answer.word
        if word == "first":
            kept["first"] = self.now.isoformat()
        elif word in ("park", "stop"):
            if u.running:  # it can have begun since the page showed Park
                word = "stop"
            if word == "stop":
                self.stop(u, "stopped by you")
            self.w.park(u)
            u.held = True
            why = ("Stopped by you, work saved" if word == "stop" else HELD_AT[ask["kind"]] if ask.get("kind") in HELD_AT else f"Parked by you on {self.now:%b} {self.now.day}")
            kept.update(new_unit(), waiting_on="owner", parked=why)
        else:
            self.go_on(u, kept, word, ask)

    def go_on(self, u, kept, word, ask):
        kind = ask.get("kind")
        kept.update(taken_back=0, tried_again="")
        if u.running:
            self.stop(u, "you answered")
        if word == "pick" and kind == "split":
            if not (parts := ask.get("parts") or self.parts_for(u)):
                self.record("code", u.key, "could not split it: no parts came back")
                return
            made = self.w.split(u, parts)
            u.ticket = replace(u.ticket, state="done")
            self.record("code", u.key, f"split into {' and '.join(map(shown, made))}")
            return
        if word == "pick" and kind in ("closed", "report"):
            self.w.mark_merged(u) if kind == "report" else self.w.cancel(u, "Its pull request was closed.")
            u.ticket = replace(u.ticket, state="done")
            return
        if word == "pick" and kind == "dropped":
            self.w.start_anyway(u)
        elif word == "pick" and kind in ("merge", "part", "push"):
            self.w.approve(u)
            u.approved = True
        elif word == "start" and kind == "merge":
            self.w.tell(u, SENT_BACK)
            u.finished = False
        elif word == "pick" and ask.get("pick"):
            self.w.tell(u, f"The owner answered. Asked: {ask['question']} Their choice: {ask['pick']}")
        self.w.unpark(u)
        u.held = False
        if word in ("pick", "round") and not u.approved and u.pr:  # last, so an answer retried after an outage grants one round
            self.w.grant_round(u)
        kept.update(new_unit(), waiting_on="owner")

    def parts_for(self, u):
        """For a question asked without them. A model that cannot say leaves the ticket as it is."""
        try:
            return self.w.investigate(u, "the owner wants it split").get("parts")
        except Later:
            raise
        except Exception:
            if not self.w.online():
                raise
            return None

    # ---- every ticket's next step
    def kept(self, u):
        return self.state["units"].setdefault(u.key, new_unit())

    def in_order(self, units):
        """Work already begun goes before new work, so a finished change is never left waiting for a lane."""
        def first(u):
            return self.kept(u)["first"]
        units = sorted(units, key=lambda u: u.ticket.order)
        units.sort(key=first, reverse=True)
        return sorted(units, key=lambda u: u.new)

    def no_lane(self, u=None, step="restart"):
        """Why no lane is free, for this ticket when one is given, or "". What the owner approved and a finished change need none: they go to the
        merge line. A conflict to settle needs a writer, so it waits."""
        held, limit = self.lanes, self.w.settings.lanes
        if u and (u.key in held or self.needs_none(u, step)) or len(held) < limit:
            return ""
        return f"all {limit} lanes are taken" if limit > 1 else "the lane is taken"

    @staticmethod
    def needs_none(u, step):
        return step == "restart" and (u.approved or u.finished)

    def look(self, units, minutes, cut_off):
        """Takes each due step, starting a ticket in each free lane. Returns the key of the first one it started."""
        known, started = self.state["units"], ""
        self.lanes, self.units = set(self.w.held_lanes()), {u.key: u for u in units}
        self.state["units"] = {u.key: {**new_unit(), **known.get(u.key, {})} for u in units}
        self.state["begun"] = sorted({key for u in units for key in u.ticket.blockers if key not in self.units and self.w.begun(key)})  # a person works on these
        self.circle = self.find_circle()
        for u in self.in_order(units):
            kept = self.kept(u)
            kept["free"] = kept["free"] or cut_off or u.result.startswith("agent not signed in")
            if kept["parked"] and not u.held:
                kept["parked"] = ""
            if kept.get("behind") not in self.units:
                kept["behind"] = ""
            if kept["waiting_on"] == "owner" and u.running and not u.held:
                kept.update(new_unit())
            state = state_of(u, kept["waiting_on"])
            row = row_for(state)
            if u.pr_ended == "MERGED":
                kept["total"] = 0
            elif u.run and row.step in STARTS and kept["waiting_on"] != "owner":
                kept["total"] += minutes if u.writing and not self.holding and (u.testing or kept["waited"] < SILENT) else 0
                state = self.over_its_time(u, kept["total"]) or state
                row = row_for(state)
            seen = [state, u.signs]
            quiet = kept["seen"] == seen and not u.testing
            kept["waited"], kept["seen"] = kept["waited"] + (0 if self.holding else minutes) if quiet else 0, seen
            kept["bare"] = 0 if self.proof(u) else kept["bare"] + 1
            step = next_step(row, kept)
            if not step or (kept["bare"] < LOOKS if u.running and row is not OVER else kept["waited"] < self.rest(row, step)):
                continue
            held = self.holding and (self.holding == "lanes" or not u.approved)
            if step in STARTS and (held or self.no_lane(u, step)):
                continue
            if step in STARTS and u.new and (other := self.same_files(u, units)):
                kept["behind"] = other
                continue
            kept["behind"] = ""
            self.take(u, kept, row, step, state)
            if kept.get("thinking"):
                continue
            started = started or (u.key if step in STARTS else "")
            if step in STARTS and kept["waiting_on"] == "":
                u.running, u.proof = True, Proof("moment", "Getting its lane ready", self.now.timestamp() + 60 * STARTS_WITHIN)
                self.lanes |= set() if self.needs_none(u, step) else {u.key}
                if self.state.get("signed_out"):  # this one shows if the sign-in works again, and the others wait for it
                    self.state["signed_out"], self.holding = self.now.isoformat(), "sign-in"
        self.circle = self.find_circle()
        for u in units:  # as it stands after the steps: the page says these sentences
            self.kept(u)["proof"] = self.proof(u)
        return started

    @staticmethod
    def rest(row, step):
        return AGAIN_AFTER if step == "again" else row.minutes

    def proof(self, u):
        """What shows that this issue does not stand still, or None. The one place that answers this, for the belt, the page and the random days.
        One that waits for another needs no proof of that other: the belt acts on that one itself, and only there. So nothing behind it is touched."""
        found = self.shows(u)
        if found and found.until and found.until <= self.now.timestamp():
            return None
        return None if found and any(key in self.circle or not self.known(key) for key in found.on) else found

    def known(self, key):
        """Whether the belt looks at this issue, or a person works on it."""
        return key in self.units or self.w.begun(key)

    def find_circle(self):
        """The issues that wait for each other, so that none of them can go on."""
        on = {key: found.on for key, u in self.units.items() if (found := self.shows(u))}
        return {key for key in on if key in beyond(on, on[key])}

    def shows(self, u):
        """What this issue itself has to show, whatever is true of the ones that it waits for."""
        kept, now = self.kept(u), self.now.timestamp()
        state = state_of(u, kept["waiting_on"])
        row = row_for(state)
        step = next_step(row, {**kept, "seen": kept["seen"] or [state]})
        if self.holding == "lanes":
            return Proof("hold", HOLDS["lanes"][0])
        if u.running and u.proof:
            return u.proof
        if u.held or state.startswith("may not start"):
            return Proof("owner", kept["parked"] or (kept["ask"] or {}).get("question") or words(state, u))
        if kept.get("thinking"):
            return Proof("agent", "An agent looks into why it stopped")
        if state.startswith("blocked by") or kept.get("behind"):
            return Proof("other", self.why_waits(u), on=tuple(u.ticket.blockers) or (kept["behind"],))
        if step in STARTS and self.holding and not u.approved:
            return Proof("hold", "Paused" if self.holding == "paused" else HOLDS.get(self.holding, ("Waits until Claude’s limit is over",))[0])
        if step in STARTS and self.no_lane(u, step):
            return Proof("other", "Waits for a lane", on=tuple(self.lanes))
        rest = (self.rest(row, step) - kept["waited"]) * 60 if step and not u.running else 0
        return Proof("moment", words(state, u), now + rest) if rest > 0 else None

    def links(self):
        return {key: u.ticket.blockers for key, u in self.units.items()}

    def nobody_works_on(self, u):
        """An issue that this one waits for and that nobody works on: one that is not ready, or one that waits for this one. "" when there is none."""
        return "" if u.running or u.held or u.unfit else next((key for key in u.ticket.blockers if not self.known(key) or u.key in beyond(self.links(), [key])), "")

    def tell_of_nobody(self, units):
        """One notice for all that wait for the same issue, when nobody works on that one."""
        found = {}
        for u in units:
            if not (other := self.nobody_works_on(u)):
                self.kept(u)["told"] = ""
            elif self.kept(u)["bare"] >= LOOKS:
                found.setdefault(other, []).append(u)
        for other, its in found.items():
            name, circle = shown(other), other in self.units
            said = f"Waits for {name}, which {'waits for this one' if circle else 'nobody marked ready'}"
            if any(self.kept(u)["told"] != said for u in its):
                who = f"{(' and ' if len(its) < 3 else ', ').join(shown(u.key) for u in its)} {'waits' if len(its) == 1 else 'wait'}"
                self.w.notify(f"{who} for {name}, and nobody works on {name}.", "Take one of the links between them off." if circle else f"Mark {name} ready, or take the link between them off.")
                self.record("owner", its[0].key, f"told that {who} for {name}, and that nobody works on that one")
            for u in its:
                self.kept(u)["told"] = said

    def same_files(self, u, units):
        """An issue at work that says it changes a file which this one names too. One after the other costs less than a conflict."""
        mine = files_named(u.ticket.body)
        return next((other.key for other in units if mine and other is not u and (other.running or other.pr and other.pr.state == "OPEN" and not other.held)
                     and mine & files_named(other.ticket.body) and u.key not in beyond(self.links(), other.ticket.blockers)), "")

    def over_its_time(self, u, total):
        settings = self.w.settings
        limit, lacks = ((settings.merge_minutes, "merge") if u.pr and u.pr.state == "OPEN"
                        else (settings.limit_minutes, "pull request"))
        return f"over its time: {total:.0f} minutes without a {lacks}" if total >= limit else ""

    def take(self, u, kept, row, step, state):
        before, did = json.loads(json.dumps(kept)), ""
        kept["thinking"] = False
        if step == "investigate":
            kept["investigated"] = True
        elif step != "ask" and not kept["free"]:
            kept["tries"][row.state] = kept["tries"].get(row.state, 0) + 1
        kept["free"], kept["waited"], kept["bare"] = False, 0, 0
        self.save()
        try:
            if row is OVER or u.running and step in ("ask", *STARTS):
                self.stop(u, state)
            did = self.join(u, kept, state) if step in ("investigate", "ask") else ""
            did = did or getattr(self, step)(u, kept, row, state)
            if step == "investigate" and row is OVER:
                kept["total"] = 0
            if row is ROWS[-1] and (kind := kind_of(state)) not in self.state["kinds"]:
                self.state["kinds"].append(kind)
                self.record("kind", u.key, kind)
        except Later:
            kept.update(before)
            kept["thinking"] = True
            return
        except Exception as e:
            if not self.w.online():
                kept.update(before)
                return
            did += f" {step} failed: {e}"
        self.record(WHO[step], u.key, f"{state} -> {did}")

    def stop(self, u, why):
        self.w.stop(u, why, self.now)
        u.running = u.writing = False
        self.lanes = self.lanes - {u.key}

    # ---- the steps, one for each word in ROWS
    def mark(self, u, kept, row, state):
        self.w.mark_merged(u)
        u.ticket = replace(u.ticket, state="done")
        return "told the tracker it merged"

    def cancel(self, u, kept, row, state):
        self.w.cancel(u, "The writer found nothing to change.", done=True)
        u.ticket = replace(u.ticket, state="done")
        return "closed it: the writer found nothing to change"

    def mend(self, u, kept, row, state):
        """Main itself is broken: one issue repairs it, and every other one that met it waits for that."""
        key = self.w.mend_main(u, state)
        kept["waiting_on"] = "fix"
        return f"waits for {shown(key)}, which repairs the main branch"

    def settle(self, u, kept, row, state):
        self.w.tell(u, f"Merge {u.pr.base} into the branch first and settle the conflict, keeping what both sides were for.")
        return f"told its writer to settle the conflict; {self.restart(u, kept, row, state)}"

    def restart(self, u, kept, row, state):
        self.w.start(u, self.now)
        if kept["waiting_on"] == "owner":
            kept.update(new_unit())
        kept.update(waiting_on="", ask=None)
        return "started it" if u.new else "started it again"

    def again(self, u, kept, row, state):
        kept.update(again=kept["again"] + 1, tries={}, investigated=False)
        return f"the owner cannot answer this one, so code goes round once more; {self.restart(u, kept, row, state)}"

    def ask(self, u, kept, row, state):
        detail = "" if row is OVER else state.split(": ", 2)[-1]  # the split question already says the state
        return self.ask_owner(u, kept, row.ask or "stuck", state, why=detail)

    def ask_owner(self, u, kept, kind, state, **more):
        unread = getattr(getattr(self.w, "rules", None), "reviews", "") == "none"  # the project turned the review off
        fields = {"title": u.ticket.title, "ticket": shown(u.key), "why": "", "pick": "", "state": state,
                  "passed": "its check" if unread else "its check and review", **more}
        question, body = prompts.question(kind, self.home, **fields)
        ask = {"kind": kind, "question": question, "body": body, "pick": fields["pick"], "cause": state,
               "parts": more.get("parts") or [], "group": kind_of(state) if SHARED.search(state) else "", "at": self.now.isoformat(), "ready": u.ticket.ready_since}
        was = json.loads(json.dumps(kept))
        kept.update(waiting_on="owner", ask=ask)
        self.save()  # first: a label with no question behind it looks as if the owner had put it there
        try:
            self.w.ask(u, ask)
        except Exception:
            kept.update(was)
            raise
        u.held = True
        return f"asked: {question}"

    def join(self, u, kept, state):
        """Another ticket already waits for an answer to this same cause: this one waits for that answer too."""
        group = kind_of(state) if SHARED.search(state) else ""
        for key, other in self.state["units"].items() if group else ():
            if key != u.key and other["waiting_on"] == "owner" and (other["ask"] or {}).get("group") == group:
                self.w.park(u)
                u.held = True
                kept.update(waiting_on="owner", ask={**other["ask"], "ready": u.ticket.ready_since})  # its own mark: a newer one answers the question
                return f"waits for the same answer as {shown(key)}"
        return ""

    def investigate(self, u, kept, row, state):
        answer = self.w.investigate(u, state)
        cause, decision = answer["cause"], answer["decision"]
        if decision == "ask":
            return self.ask_owner(u, kept, "choice", state, why=cause, asked=answer["question"], pick=answer["pick"])
        if decision == "split":
            return self.ask_owner(u, kept, "split", state, why=cause, parts=answer["parts"])
        if decision == "fix" and u.ticket.body.startswith(FILED):
            raise ValueError("the investigation wanted a fix for an issue that is itself a filed fix")
        if decision == "fix":
            goal = "" if not_ready_goal(answer["body"]) else f"### Goal\n\n{answer['title']}.\n\n"
            body = f"{FILED}. {shown(u.key)} waits for it.\n\n{goal}{answer['body']}"
            key = self.w.file(answer["title"], body, 2, blocks=u)
            kept["waiting_on"] = "fix"
            return f"{cause}; filed {shown(key)}, which blocks it"
        self.w.tell(u, answer["tell"])
        return f"{cause}; {self.restart(u, kept, row, state)}"

    # ---- the whole line
    def may_start(self, u):
        kept = self.state["units"].get(u.key)
        return bool(kept and kept["seen"]) and not (u.running or kept.get("behind")) and row_for(kept["seen"][0]).step in STARTS

    def why_waits(self, u):
        kept = self.state["units"].get(u.key)
        if kept and kept.get("told"):
            return kept["told"]
        state = kept["seen"][0] if kept and kept["seen"] else state_of(u)
        return f"Waits for {shown(kept['behind'])}, which changes the same files" if kept and kept.get("behind") else words(state, u)

    def ship_something(self, units, started, minutes):
        """Tickets wait and nothing has merged for three working hours: run a stopped one again, or say why none can."""
        waiting = [u for u in units if not u.running]
        last = self.w.last_merge()  # from the history: often the tracker closes the issue itself, and no step here sees it
        if not waiting or last > self.state["merged"]:
            self.state["quiet"], self.state["merged"] = 0, last
            return
        self.state["quiet"] += minutes
        if self.state["quiet"] < QUIET:
            return
        self.state["quiet"] = 0
        for u in waiting:
            kept = self.kept(u)
            if not u.new and self.may_start(u) and row_for(kept["seen"][0]).step in ("restart", "settle") and not self.no_lane(u):
                self.restart(u, kept, None, "")
                u.running = True
                self.record("code", u.key, "nothing merged in 3 working hours -> started it again")
                return
        if not started:
            why = "; ".join(f"{shown(u.key)}: {self.why_waits(u)}" for u in waiting[:20])
            self.record("code", "-", f"nothing merged in 3 working hours -> nothing to start again: {why}")

    def goes_on(self, units):
        """The keys of what goes on with nothing more from the owner: what runs or has merged, what they were already asked
        about, and each ticket that waits only for these."""
        known, keys = self.state["units"], {u.key for u in units}
        def asked(u):
            kept = known.get(u.key) or new_unit()
            return u.held and kept["ask"] and kept["waiting_on"] == "owner"
        found = {u.key for u in units if u.running or u.pr_ended == "MERGED" or asked(u) or (known.get(u.key) or {}).get("waiting_on") == "fix"}
        found |= set(self.state.get("begun", ())) - keys
        first = {u.key: {*u.ticket.blockers, *filter(None, [(known.get(u.key) or {}).get("behind")])} for u in units}  # by a link, or by a file that both change
        behind = {u.key: first[u.key] for u in units if u.ready and first[u.key] and not u.held and not (known.get(u.key) or new_unit())["parked"]}
        while more := {key for key, blockers in behind.items() if key not in found and blockers <= found}:
            found |= more
        return found

    def ask_if_nothing_may_start(self, units, started):
        """A lane is free, nothing may start and ready tickets need something. Said again only when something new waits, or
        waits for a new reason. A ticket that goes on by itself, or is parked, is not news."""
        waiting = [u for u in units if u.ready and not (u.running or u.held) and u.ticket.state not in ("done", "canceled")]
        if not waiting:
            self.state["idle"] = None
        if started or not waiting or self.no_lane() or any(map(self.may_start, units)):
            return
        on = self.goes_on(units)
        whys = sorted([self.why_waits(u), u.key] for u in waiting if u.key not in on and not self.nobody_works_on(u))
        before, self.state["idle"] = self.state["idle"] or [], whys
        if all(why in before for why in whys):
            return
        self.w.notify(*prompts.question("idle", self.home, count=len(whys)))
        self.record("owner", "-", f"a lane is free and nothing may start -> said so; ready issues waiting: {len(whys)}: "
                    + "; ".join(f"{shown(key)} {why}" for why, key in whys[:10]))

    def line_up(self, units):
        """Keeps tickets ready to start. Off until the owner switches it on. Asks again only when the backlog changed."""
        if not self.w.settings.line_up:
            return
        if sum(u.new and not (u.running or u.unfit or u.held or u.ticket.blockers) for u in units) >= IN_LINE:
            return
        last = self.state["lined_up"]
        if last and self.now - datetime.fromisoformat(last["at"]) < PLAN_AGAIN:
            return
        try:
            waiting, left_out = self.w.backlog(units)
            keys = sorted(t.key for t in waiting)
            if not waiting or last and last["nothing_in"] == keys:
                return
            self.state["lined_up"] = {"at": self.now.isoformat(), "nothing_in": None, "left": ""}
            try:
                planned, undecided, why = self.w.plan(waiting, units)
            except Later:
                self.state["lined_up"] = last
                return
            made = self.w.file_planned(planned, undecided, units)
            self.state["lined_up"].update(nothing_in=None if made else keys, left=why)
            did = f"lined up {', '.join(map(shown, made)) or 'nothing'}; left: {why}"
            if undecided:
                did += "; need a decision first: " + ", ".join(shown(t.key) for t in undecided)
            if not made:
                did += " (left out: " + ", ".join(f"{n} {reason}" for reason, n in left_out.items()) + ")"
        except Exception as e:
            self.state["lined_up"] = {"at": self.now.isoformat(), "nothing_in": None, "left": ""}
            did = f"lining up work failed: {e}"
        self.record("plan", "-", did)

    def queue(self, units):
        """For the page: what starts next in order, what waits with its one reason, and what is parked. Changes nothing."""
        ready, waiting, parked = [], [], []
        known = self.state["units"]
        first = {key: kept["first"] for key, kept in known.items()}
        ranked = sorted(units, key=lambda u: u.ticket.order)
        ranked.sort(key=lambda u: first.get(u.key, ""), reverse=True)
        for u in sorted(ranked, key=lambda u: u.new):
            kept = known.get(u.key) or new_unit()
            if u.running or u.ticket.state in ("done", "canceled") or kept["ask"] and kept["waiting_on"] == "owner" and u.held:
                continue
            state = state_of(u, kept["waiting_on"])
            if (kept.get("told") or kept.get("behind") and u.new) and not u.held:
                waiting.append((u, self.why_waits(u)))
            elif kept["parked"] or u.held:
                parked.append((u, kept["parked"] or words(state, u)))
            elif re.match(r"ready to start|the owner (answered|approved)|its fix is done", state):
                ready.append((u, ""))
            else:
                waiting.append((u, words(state, u)))
        return ready, waiting, parked
