"""Tickets in Linear. The key stays in the Keychain, and only the changes listed here can be sent."""
from __future__ import annotations

import json
import re
import time
from datetime import datetime

from pushboat import NAME, keychain, memory
from pushboat import settings as places
from pushboat.github import Refused, offline, urllib_transport
from pushboat.shapes import KEY, SignedOut, Ticket
from pushboat.tracker import checked, same

URL = "https://api.linear.app/graphql"
KEY_NAME = "linear-key"
MAY_CHANGE = frozenset({"issueUpdate", "commentCreate", "issueCreate", "issueRelationCreate", "issueLabelCreate", "workflowStateCreate"})
HELD = "needs-you"
NOT_BY_MEMBER = "Not moved to ready by a member of the Linear workspace"
NOT_WRITTEN = "Not written by a member of the Linear workspace"
CHANGED = "Changed after it was marked ready, and not by a member of the Linear workspace"
UNSEEN = "So much happened since it was marked ready that nobody can tell who changed its text"
STATE_NAMES = {"ready": "Ready", "started": "In Progress", "done": "Done"}
LAGS_AT_MOST = 3600

WHO = "{ name active guest app isMe }"
FIELDS = """id identifier title description priority estimate createdAt updatedAt url project { id name } creator WHO
  state { id name type } labels(first: 20) { nodes { name } }
  inverseRelations(first: 20) { nodes { type issue { identifier state { name type } } } }
  history(first: 20) { pageInfo { hasNextPage } nodes { createdAt updatedAt actor WHO fromStateId toStateId fromTitle
    updatedDescription descriptionUpdatedBy WHO } }""".replace("WHO", WHO)
RELEASE_FIELD = " releases(first: 5) { nodes { name } }"
# 40 at a time: Linear refuses a query of more than 10,000 points, and by its own rule this one is near 8,000
OPEN = """query OpenIssues($team: String!, $after: String) {
  issues(first: 40, after: $after, filter: {team: {key: {eq: $team}}, state: {type: {nin: ["completed", "canceled"]}}}) {
    pageInfo { hasNextPage endCursor } nodes { FIELDS } } }"""
IN_RELEASE = """query ReleaseIssues($team: String!, $after: String, $release: String!) {
  issues(first: 40, after: $after, filter: {team: {key: {eq: $team}}, releases: {some: {name: {eq: $release}}}}) {
    pageInfo { hasNextPage endCursor } nodes { FIELDS } } }"""
IN_STATE = """query InState($team: String!, $state: String!) {
  issues(first: 250, filter: {team: {key: {eq: $team}}, state: {name: {eq: $state}}}) {
    nodes { id labels(first: 20) { nodes { name } } } } }"""
TEAM = """query Team($team: String!) {
  teams(filter: {key: {eq: $team}}) { nodes { id } }
  workflowStates(filter: {team: {key: {eq: $team}}}) { nodes { id name type position } }
  issueLabels(first: 250) { nodes { id name team { key } } } }"""
RELEASES = """query Releases { releases(first: 100, filter: {stage: {type: {nin: [completed, canceled]}}}) {
  nodes { id name } } }"""
USERS = "query Users { users(first: 250) { nodes { name active guest } } }"
ISSUE_ID = "query IssueId($key: String!) { issue(id: $key) { id } }"
COMMENTS = """query Comments($id: String!) { issue(id: $id) {
  comments(first: 100) { nodes { createdAt body user WHO } } } }""".replace("WHO", WHO)
UPDATE = """mutation Update($id: String!, $input: IssueUpdateInput!) {
  issueUpdate(id: $id, input: $input) { success issue { updatedAt } } }"""
COMMENT = "mutation Comment($input: CommentCreateInput!) { commentCreate(input: $input) { success } }"
CREATE = "mutation File($input: IssueCreateInput!) { issueCreate(input: $input) { success issue { id identifier } } }"
BLOCKS = "mutation Block($input: IssueRelationCreateInput!) { issueRelationCreate(input: $input) { success } }"
NEW_STATE = "mutation State($input: WorkflowStateCreateInput!) { workflowStateCreate(input: $input) { success workflowState { id } } }"
NEW_LABEL = "mutation Label($input: IssueLabelCreateInput!) { issueLabelCreate(input: $input) { success issueLabel { id } } }"


def kept_in(name):
    """A file of the project's own: another workspace can have a team and an issue of the same name. The first project takes
    over what an older version kept for all of them."""
    old, new = places.home() / name, places.project() / name
    if old.exists():
        new.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        old.unlink() if new.exists() else old.rename(new)
    return new


def member(user):
    """A guest is not one, nor is an integration, unless it is Pushboat's own sign-in."""
    return bool(user) and user["active"] and not user["guest"] and (user["isMe"] or not user["app"])


def moment(text):
    return datetime.fromisoformat(text).timestamp()


class Linear:
    def __init__(self, settings, transport=None, key=lambda: keychain.get(KEY_NAME), clock=time.time):
        self.settings, self.key, self.clock = settings, key, clock
        self.transport = transport or urllib_transport(URL, "Linear", "application/json")  # it answers 406 to GitHub's own type
        self.has_releases, self.known_team = True, None

    @property
    def team_key(self):
        return self.settings.linear.get("team", "")

    def state_name(self, state):
        return self.settings.linear.get(state) or STATE_NAMES[state]

    # ---- the one way in
    def send(self, query, **variables):
        operation = re.match(r"\s*(query|mutation)\b[^{]*\{\s*(\w+)", query)
        if not operation or operation[1] == "mutation" and operation[2] not in MAY_CHANGE:
            raise PermissionError("Linear is not asked for that change.")
        key = self.key()
        if not key:
            raise SignedOut("There is no Linear key in the Keychain")
        # a personal key goes bare, an app's token as a bearer token
        authorization = f"Bearer {key}" if key.startswith("lin_oauth_") else key
        status, headers, text = self.transport("POST", "", json.dumps({"query": query, "variables": variables}).encode(), authorization)
        try:
            got = json.loads(text)
        except ValueError:
            got = {}
        errors = got.get("errors") or []
        codes = {(e.get("extensions") or {}).get("code") for e in errors}
        if status == 401 or "AUTHENTICATION_ERROR" in codes:
            raise SignedOut("Linear refused the key")
        if status == 429 or "RATELIMITED" in codes:
            reset = {k.lower(): v for k, v in headers.items()}.get("x-ratelimit-requests-reset")
            raise offline("Linear asks to slow down", float(reset) / 1000 if reset else None)
        if status >= 500 or status == 200 and "data" not in got and not errors:
            raise offline(f"Linear answered HTTP {status}")
        if errors or status >= 400:
            said = "; ".join(str(e.get("message", "?")) for e in errors)[:200]
            raise Refused(status, f"Linear refused the request: {said or status}")
        for result in got["data"].values() if operation[1] == "mutation" else ():
            if not result["success"]:
                raise Refused(status, "Linear did not make the change")
        return got["data"]

    def team(self, fresh=False):
        """The team's id, its states by name in lower case, and its labels likewise."""
        if fresh or not self.known_team:
            data = self.send(TEAM, team=self.team_key)
            if not data["teams"]["nodes"]:
                raise Refused(404, f"Linear has no team with the key {self.team_key}")
            states = sorted(data["workflowStates"]["nodes"], key=lambda s: s["position"])
            self.known_team = {
                "id": data["teams"]["nodes"][0]["id"], "states": {s["name"].lower(): s for s in states},
                "labels": {label["name"].lower(): label["id"] for label in data["issueLabels"]["nodes"]
                           if (label["team"] or {}).get("key", self.team_key) == self.team_key}}
        return self.known_team

    # ---- reading
    def issues(self, query, **variables):
        nodes, after = [], None
        while True:
            fields = FIELDS + (RELEASE_FIELD if self.has_releases else "")
            try:
                page = self.send(query.replace("FIELDS", fields), team=self.team_key, after=after, **variables)["issues"]
            except Refused as e:
                if not self.has_releases or "release" not in str(e).lower():
                    raise
                self.has_releases = False  # this workspace's plan has none
                continue
            nodes += page["nodes"]
            if not page["pageInfo"]["hasNextPage"]:
                return nodes
            after = page["pageInfo"]["endCursor"]

    def tickets(self, nodes):
        writes, taken = self.writes(), self.taken()
        found = [self.ticket(n, writes.get(n["identifier"])) for n in nodes if KEY.fullmatch(n["identifier"])]
        return [t for t in found if self.wanted(t.labels) or t.key in taken]

    def wanted(self, labels):
        """Whether these labels, in lower case, make a ticket one of Pushboat's. Any other is not seen or written to."""
        return not self.settings.linear_label or self.settings.linear_label.lower() in labels

    def given(self, ticket):
        """Whether the owner still gives this ticket to Pushboat, once a run was started on it."""
        return ticket.state in ("ready", "started") and self.wanted(ticket.labels)

    def taken(self):
        """The tickets a run was started on. One that loses the label stays seen, like one moved out of ready."""
        saved, _ = memory.read(places.project() / "lanes.json")
        return {key for key, record in saved.items() if isinstance(record, dict) and record.get("started")}

    def open_tickets(self):
        return self.tickets(self.issues(OPEN))

    def release_tickets(self, name):
        return self.tickets(self.issues(IN_RELEASE, release=name)) if self.has_releases else []

    def open_releases(self):
        """{name: id} of the releases that are not out yet."""
        try:
            return {r["name"]: r["id"] for r in self.send(RELEASES)["releases"]["nodes"]}
        except Refused as e:
            if "release" not in str(e).lower():
                raise
            return {}

    def releases(self):
        return list(self.open_releases())

    def over(self, state):
        """Whether nothing waits for an issue in this status any more. A team may keep merged work in a status of its own that
        Linear does not count as completed, until it ships."""
        return state["type"] in ("completed", "canceled", "duplicate") or state["name"].lower() == self.state_name("done").lower()

    def state_of(self, state):
        name, kind = state["name"].lower(), state["type"]
        if name == self.state_name("done").lower():
            return "done"
        if kind in ("completed", "canceled", "duplicate"):
            return "done" if kind == "completed" else "canceled"
        for ours in ("ready", "started"):
            if name == self.state_name(ours).lower():
                return ours
        return {"started": "started", "triage": "unsorted"}.get(kind, "backlog")

    def ticket(self, node, wrote=None):
        labels = {label["name"].lower() for label in node["labels"]["nodes"]}
        state, ours = self.state_of(node["state"]), False
        # Linear can serve an older copy for a while after a write: then what was written stands
        if wrote and moment(node["updatedAt"]) < moment(wrote["at"]):
            state, ours = wrote.get("state", state), wrote.get("state") == "ready"
            labels = (labels | set(wrote["added"])) - set(wrote["removed"])
        by, since, distrust = ("", "", "") if ours else self.trust(node, state)
        if state == "started" and not since and (acted_on := self.marks().get(node["identifier"])):
            by, since = acted_on  # Linear joins quick moves into one entry and shows only the latest
            distrust = self.changed(node, since)
        areas = sorted(m[1] for label in labels if (m := re.fullmatch(r"area\s*:\s*(.+)", label)))
        releases = (node.get("releases") or {}).get("nodes") or [{}]
        blockers = tuple(r["issue"]["identifier"] for r in node["inverseRelations"]["nodes"]
                         if r["type"] == "blocks" and not self.over(r["issue"]["state"])
                         and KEY.fullmatch(r["issue"]["identifier"]))
        dropped = tuple(r["issue"]["identifier"] for r in node["inverseRelations"]["nodes"]
                        if r["type"] == "blocks" and self.state_of(r["issue"]["state"]) == "canceled" and KEY.fullmatch(r["issue"]["identifier"]))
        return Ticket(key=node["identifier"], title=node["title"], body=node["description"] or "",
                      priority=int(node["priority"] or 0), created=node["createdAt"], labels=frozenset(labels),
                      points=float(node["estimate"] or 0), blockers=blockers, dropped=dropped, state=state,
                      area=areas[0] if areas else (node["project"] or {}).get("name", ""), release=releases[0].get("name", ""),
                      url=node["url"], ready_by=by, ready_since=since, distrust=distrust, id=node["id"], project=(node["project"] or {}).get("id") or "")

    def trust(self, node, state):
        """(who put it in ready, since when, why its text may not reach an agent)."""
        ready = self.team()["states"].get(self.state_name("ready").lower(), {}).get("id")
        moves = sorted((h for h in node["history"]["nodes"] if h["toStateId"]), key=lambda h: h["createdAt"])
        marks = [h for h in moves if h["toStateId"] == ready]
        made_in = moves[0]["fromStateId"] if moves else node["state"]["id"]
        if marks:
            who, since = marks[-1]["actor"], marks[-1]["createdAt"]
        elif made_in == ready and not node["history"]["pageInfo"]["hasNextPage"]:
            who, since = node["creator"], node["createdAt"]
        else:
            if state in ("ready", "started"):
                return "", "", NOT_BY_MEMBER
            if not self.settings.line_up:
                return "", "", ""
            # lining up work gives this text to a model, so then every hand in it has to be a member's
            return "", "", self.changed(node, node["createdAt"]) if member(node["creator"]) else NOT_WRITTEN
        return (who or {}).get("name", ""), since, self.changed(node, since) if member(who) else NOT_BY_MEMBER

    def changed(self, node, since):
        """Why the text it has now is not the one that was marked, or "". Linear joins edits that follow each other into one
        entry, so one counts when any part of it came after the mark. Its actor made all of it but the description, which
        names its own editors."""
        found = node["history"]
        for entry in found["nodes"]:
            made, last = moment(entry["createdAt"]), moment(entry["updatedAt"])
            if max(made, last) < moment(since):
                continue
            hands = [entry["actor"]] if entry["fromTitle"] is not None else []
            if entry["updatedDescription"]:  # with nobody named, a joined entry does not say whose hand it was
                hands += entry["descriptionUpdatedBy"] or [entry["actor"] if last - made < 1 else None]
            if not all(map(member, hands)):
                return CHANGED
        reached = min((moment(entry["createdAt"]) for entry in found["nodes"]), default=0)
        return UNSEEN if found["pageInfo"]["hasNextPage"] and reached > moment(since) else ""

    def comments(self, ticket):
        """(who, whether they are a member, text), oldest first. A comment an integration brought in has no member."""
        found = self.send(COMMENTS, id=ticket.id)["issue"]["comments"]["nodes"]
        return [((user or {}).get("name", ""), member(user), c["body"] or "")
                for c in sorted(found, key=lambda c: c["createdAt"]) for user in [c["user"]]]

    def can_mark_ready(self):
        return [u["name"] for u in self.send(USERS)["users"]["nodes"] if u["active"] and not u["guest"]]

    # ---- writing
    def marks(self):
        """{key: [who, since when]}: the trusted mark behind each ticket Pushboat took."""
        return memory.read(kept_in("linear-marks.json"))[0]

    def writes(self):
        """What was written lately, by key: Linear may not show it yet, also after a restart."""
        kept = memory.read(kept_in("linear-writes.json"))[0]
        return {key: w for key, w in kept.items() if self.clock() - w["when"] < LAGS_AT_MOST}

    def update(self, ticket, changes, state=None, added=(), removed=()):
        got = self.send(UPDATE, id=ticket.id, input=changes)["issueUpdate"]["issue"]
        writes = self.writes()
        wrote = writes.get(checked(ticket.key), {"added": [], "removed": []})
        wrote.update(at=got["updatedAt"], when=self.clock(),
                     added=sorted(set(wrote["added"]) - set(removed) | set(added)),
                     removed=sorted(set(wrote["removed"]) - set(added) | set(removed)))
        if state:
            wrote["state"] = state
        places.write_private(kept_in("linear-writes.json"), json.dumps({**writes, ticket.key: wrote}))

    def state_id(self, state):
        states = self.team()["states"]
        if state in STATE_NAMES:
            found = states.get(self.state_name(state).lower())
        else:
            kind = {"canceled": "canceled", "backlog": "backlog"}.get(state)
            found = next((s for s in states.values() if s["type"] == kind), None)
        if not found:
            raise Refused(404, f"The team {self.team_key} has no state for {state}")
        return found["id"]

    def set_state(self, ticket, state):
        marks = self.marks()
        if state == "started" and ticket.ready_since and not ticket.distrust:
            marks[ticket.key] = [ticket.ready_by, ticket.ready_since]
        elif state != "started":
            marks.pop(ticket.key, None)
        if marks != self.marks():
            places.write_private(kept_in("linear-marks.json"), json.dumps(marks))
        self.update(ticket, {"stateId": self.state_id(state)}, state=state)

    def label_id(self, name):
        found = self.team()["labels"].get(name.lower()) or self.team(fresh=True)["labels"].get(name.lower())
        if found:
            return found
        made = self.send(NEW_LABEL, input={"name": name, "teamId": self.team()["id"]})["issueLabelCreate"]["issueLabel"]
        self.team()["labels"][name.lower()] = made["id"]
        return made["id"]

    def label(self, ticket, name, on):
        found = self.label_id(name)
        which, lower = "addedLabelIds" if on else "removedLabelIds", [name.lower()]
        self.update(ticket, {which: [found]}, added=lower if on else (), removed=() if on else lower)

    def comment(self, ticket, text):
        self.send(COMMENT, input={"issueId": ticket.id, "body": text})

    def block(self, ticket, by):
        """This ticket waits for the one with the key `by`."""
        self.tie(self.send(ISSUE_ID, key=checked(by))["issue"]["id"], ticket.id)

    def tie(self, blocker, blocked):
        try:
            self.send(BLOCKS, input={"issueId": blocker, "relatedIssueId": blocked, "type": "blocks"})
        except Refused as e:
            if "already" not in str(e).lower() and "duplicate" not in str(e).lower():
                raise

    def file(self, title, body, priority, blocks=None, after=(), ready=True, like=None):
        """Files a ready ticket and returns its key. It moves to ready last, so it cannot start before what it waits
        for is linked. Run again after a cut, it finishes the same ticket. like: a ticket whose project and release it
        shares. ready: False leaves it in the backlog."""
        before = [self.send(ISSUE_ID, key=checked(key))["issue"]["id"] for key in after]
        made = next((t for t in self.open_tickets() if t.title == title and same(t.body, body)), None)
        if not made:
            new = {"teamId": self.team()["id"], "stateId": self.state_id("backlog"), "title": title, "description": body,
                   "priority": priority}
            if label := self.settings.linear_label:  # from the start, or it would not be seen again
                new["labelIds"] = [self.label_id(label)]
            if like and like.project:
                new["projectId"] = like.project
            if like and like.release and (release := self.open_releases().get(like.release)):
                new["releaseIds"] = [release]
            try:
                got = self.send(CREATE, input=new)["issueCreate"]["issue"]
            except Refused as e:
                if "releaseIds" not in new or "release" not in str(e).lower():
                    raise
                del new["releaseIds"]  # an issue outside of its release is better than none
                got = self.send(CREATE, input=new)["issueCreate"]["issue"]
            made = Ticket(key=got["identifier"], title=title, id=got["id"])
        links = [(one, made.id) for one in before] + ([(made.id, blocks.id)] if blocks else [])
        for blocker, blocked in links:
            self.tie(blocker, blocked)
        if ready and made.state in ("backlog", "unsorted"):  # one already taken is left where it is
            self.set_state(made, "ready")
        return made.key

    def ready_state(self):
        """(the state that means ready, whether that is settled, how many tickets are in it now). A state that is neither
        chosen nor named Ready is only a proposal: work would begin on everything already in it."""
        states, chosen = self.team(fresh=True)["states"], self.settings.linear.get("ready", "")
        found = states.get(chosen.lower()) if chosen else states.get("ready")
        proposed = found or states.get("ready") or states.get("todo") or next((s for s in states.values() if s["type"] == "unstarted"), None)
        if not proposed:
            return "", False, 0
        inside = self.send(IN_STATE, team=self.team_key, state=proposed["name"])["issues"]["nodes"]
        ours = [n for n in inside if self.wanted({label["name"].lower() for label in n["labels"]["nodes"]})]
        return proposed["name"], bool(found), len(ours)

    def add_ready(self):
        """A status named Ready for this team, right after Todo, unless it has one."""
        states = self.team(fresh=True)["states"]
        if "ready" in states:
            return
        places_ = [s["position"] for s in states.values() if s["type"] == "unstarted"]
        try:
            self.send(NEW_STATE, input={"teamId": self.team()["id"], "name": "Ready", "type": "unstarted", "color": "#0e8a16",
                                        "position": max(places_, default=0) + 0.5})
        except Refused as e:
            raise ValueError(f"Linear did not let {NAME} add it: {e}. An admin of the team can add a status named Ready under Issue statuses.") from None
        self.team(fresh=True)

    def prepare(self):
        """Settles which of the team's states mean ready, started and done, into `settings.linear` for the caller to save,
        and makes the needed label. Returns sentences about what it chose."""
        ready, settled, _ = self.ready_state()
        if not settled:
            raise ValueError("Say first which state in Linear means ready.")
        states, chosen = self.team()["states"], {"ready": ready}
        for ours, names, kind in (("started", ("in progress",), "started"), ("done", ("merged", "done"), "completed")):
            wanted = [self.settings.linear.get(ours, "").lower(), *names]
            found = next((states[n] for n in wanted if n in states), None)
            found = found or next((s for s in states.values() if s["type"] == kind), None)
            if not found:
                raise Refused(404, f"The team {self.team_key} has no state that can mean {ours}")
            chosen[ours] = found["name"]
        self.settings.linear = {**self.settings.linear, **chosen}
        self.label_id(HELD)
        return [f"In Linear, {name} means {ours}." for ours, name in chosen.items()]
