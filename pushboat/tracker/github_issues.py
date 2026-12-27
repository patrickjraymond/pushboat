"""Tickets as GitHub Issues. A ticket's state is its labels; who may mark one ready is who has write access."""
from __future__ import annotations

import base64
import re
import time
from urllib.parse import quote

from pushboat import NAME
from pushboat.github import Refused, Writers
from pushboat.shapes import Ticket
from pushboat.ticket import calls_nobody, ticket_form
from pushboat.tracker import checked

READY, STARTED, HELD = "ready", "in-progress", "needs-you"
PRIORITIES = {"urgent": 1, "high": 2, "medium": 3, "low": 4}
LABELS = {"ask-me": "fbca04", READY: "0e8a16", STARTED: "1d76db", HELD: "d93f0b", "report": "5319e7", "urgent": "b60205", "high": "d93f0b", "medium": "fbca04", "low": "c2e0c6"}
FORM_PATH = ".github/ISSUE_TEMPLATE/ticket.yml"
NOT_BY_WRITER = "Marked ready by someone without write access"
BY_OUTSIDER = "Written by someone without write access"
CHANGED = "Changed after it was marked ready by someone without write access"

FIELDS = """databaseId number title body url createdAt state stateReason author { __typename login }
  lastEditedAt editor { __typename login }
  milestone { title } labels(first: 50) { nodes { name } }
  blockedBy(first: 50) { nodes { number state stateReason repository { nameWithOwner } } }
  timelineItems(itemTypes: [LABELED_EVENT, RENAMED_TITLE_EVENT], last: 100) { nodes { __typename
    ... on LabeledEvent { createdAt actor { __typename login } label { name } }
    ... on RenamedTitleEvent { createdAt actor { __typename login } } } }
  userContentEdits(first: 100) { pageInfo { hasNextPage } nodes { editedAt editor { __typename login } } }"""
PAGE = "pageInfo { hasNextPage endCursor } nodes { " + FIELDS + " }"
OPEN = """query OpenIssues($owner: String!, $name: String!, $after: String) { repository(owner: $owner, name: $name) {
  issues(first: 100, after: $after, states: [OPEN]) { %s } } }""" % PAGE
RELEASE = """query ReleaseIssues($owner: String!, $name: String!, $after: String, $milestone: String!) {
  repository(owner: $owner, name: $name) {
  issues(first: 100, after: $after, states: [OPEN, CLOSED], filterBy: {milestoneNumber: $milestone}) { %s } } }""" % PAGE
ONE = """query OneIssue($owner: String!, $name: String!, $number: Int!) { repository(owner: $owner, name: $name) {
  issue(number: $number) { %s } } }""" % FIELDS


def number_of(key):
    """A GitHub ticket's key is its issue number."""
    if not checked(key).isdigit():
        raise ValueError("That is not an issue number.")
    return int(key)


class GitHubIssues:
    def __init__(self, settings, github, clock=time.monotonic):
        self.settings, self.github, self.repo = settings, github, settings.repo
        self.writers = Writers(github, settings.repo, clock)
        self.open_keys = set()

    @property
    def path(self):
        return f"repos/{self.repo}"

    # ---- reading
    def query(self, query, **variables):
        owner, name = self.repo.split("/")
        return self.github.graphql(query, {"owner": owner, "name": name, **variables})["repository"]

    def issues(self, query, **variables):
        nodes, after = [], None
        while True:
            page = self.query(query, after=after, **variables)["issues"]
            nodes += page["nodes"]
            if not page["pageInfo"]["hasNextPage"]:
                return nodes
            after = page["pageInfo"]["endCursor"]

    def open_tickets(self):
        nodes = self.issues(OPEN)
        self.open_keys = {str(n["number"]) for n in nodes}
        return [self.ticket(n) for n in nodes]

    def release_tickets(self, name):
        for milestone in self.github.pages(f"{self.path}/milestones", {"state": "all"}):
            if milestone["title"] == name:
                return [self.ticket(n) for n in self.issues(RELEASE, milestone=str(milestone["number"]))]
        return []

    def releases(self):
        return [m["title"] for m in self.github.pages(f"{self.path}/milestones", {"state": "open"})]

    def ticket(self, node):
        labels = frozenset(label["name"].lower() for label in node["labels"]["nodes"])
        key, body = str(node["number"]), node["body"] or ""
        release = (node["milestone"] or {}).get("title", "")
        if node["state"] == "CLOSED":
            state = "canceled" if node["stateReason"] in ("NOT_PLANNED", "DUPLICATE") else "done"
        elif STARTED in labels:
            state = "started"
        elif READY in labels:
            state = "ready"
        else:
            state = "backlog" if labels or release else "unsorted"
        ready_by, ready_since, distrust = self.trust(node, labels) if node["state"] == "OPEN" else ("", "", "")
        priorities = [PRIORITIES[m[1]] for label in labels if (m := re.fullmatch(r"(?:priority\s*:\s*)?(urgent|high|medium|low)", label))]
        areas = sorted(m[1] for label in labels if (m := re.fullmatch(r"area\s*:\s*(.+)", label)))
        return Ticket(key=key, title=node["title"], body=body, priority=min(priorities, default=0), created=node["createdAt"],
                      labels=labels, blockers=self.blockers(node, body), dropped=self.dropped(node), state=state, area=areas[0] if areas else "",
                      release=release, url=node["url"], ready_by=ready_by, ready_since=ready_since, distrust=distrust,
                      id=str(node["databaseId"]))

    def dropped(self, node):
        """Of GitHub's own links, those to an issue that was closed as not planned. A `Blocked by #12` line does not tell."""
        return tuple(str(b["number"]) for b in node["blockedBy"]["nodes"] if b["state"] != "OPEN" and b["stateReason"] in ("NOT_PLANNED", "DUPLICATE")
                     and b["repository"]["nameWithOwner"].lower() == self.repo.lower())

    def blockers(self, node, body):
        """GitHub's own links, and `Blocked by #12` lines that name an open issue."""
        found = {str(b["number"]) for b in node["blockedBy"]["nodes"]
                 if b["state"] == "OPEN" and b["repository"]["nameWithOwner"].lower() == self.repo.lower()}
        for line in re.findall(r"^\W*blocked by\b(.*)$", body, re.I | re.M):
            found |= set(re.findall(r"(?<![\w/])#(\d+)", line)) & self.open_keys
        return tuple(sorted(found - {str(node["number"])}, key=int))

    def writes(self, actor):
        """A bot's login can be a person's too, so only a person counts."""
        return bool(actor) and actor["__typename"] == "User" and self.writers.can(actor["login"]) is True

    def trust(self, node, labels):
        """(who marked it ready, since when, why its text may not reach an agent)."""
        events = node["timelineItems"]["nodes"]
        marks = [e for e in events if e["__typename"] == "LabeledEvent" and e["label"]["name"].lower() == READY]
        if not marks:
            return "", "", NOT_BY_WRITER if labels & {READY, STARTED} else self.unread(node, events)
        mark = max(marks, key=lambda e: e["createdAt"])
        since, by = mark["createdAt"], (mark["actor"] or {}).get("login", "")
        if not self.writes(mark["actor"]):
            return by, since, NOT_BY_WRITER
        edits = node["userContentEdits"]
        changed = [e["actor"] for e in events if e["__typename"] == "RenamedTitleEvent" and e["createdAt"] >= since]
        changed += [e["editor"] for e in edits["nodes"] if e["editedAt"] >= since]
        if (node["lastEditedAt"] or "") >= since:
            changed.append(node["editor"])
        if edits["pageInfo"]["hasNextPage"] or not all(map(self.writes, changed)):
            return by, since, CHANGED
        return by, since, ""

    def unread(self, node, events):
        """Nobody has vouched for a ticket that was never marked ready. Lining up work would give its text to a model, so
        then every hand in it has to be a writer's. Asked only when that is on: it is a question for each person."""
        if not self.settings.line_up:
            return ""
        edits = node["userContentEdits"]
        hands = [node["author"], *(e["actor"] for e in events if e["__typename"] == "RenamedTitleEvent"),
                 *(e["editor"] for e in edits["nodes"])]
        return "" if all(map(self.writes, hands)) and not edits["pageInfo"]["hasNextPage"] else BY_OUTSIDER

    def comments(self, ticket):
        """(who, whether they have write access, text), oldest first."""
        found = self.github.pages(f"{self.path}/issues/{number_of(ticket.key)}/comments")
        return [(user.get("login", ""), user.get("type") == "User" and self.writers.can(user["login"]) is True, c["body"] or "")
                for c in found for user in [c["user"] or {}]]

    def can_mark_ready(self):
        people = self.github.pages(f"{self.path}/collaborators", {"permission": "push"})
        return [p["login"] for p in people if p.get("type") == "User"]

    def given(self, ticket):
        """Whether the owner still gives this ticket to Pushboat, once a run was started on it. The ready label stays on
        until the end, so taking it off takes the ticket back."""
        return READY in ticket.labels

    # ---- writing
    def set_state(self, ticket, state):
        number = number_of(ticket.key)
        if state == "ready":
            self.mark_ready(number)
        elif state == "started":  # the ready label stays: putting it back later would vouch for whatever the text is by then
            self.add(number, STARTED)
        elif state == "backlog":
            self.remove(number, READY)
            self.remove(number, STARTED)
        elif state in ("done", "canceled"):
            reason = "completed" if state == "done" else "not_planned"
            self.github.call("PATCH", f"{self.path}/issues/{number}", {"state": "closed", "state_reason": reason})
            for name in (READY, STARTED, HELD):
                self.remove(number, name)
        else:
            raise ValueError(f"An issue cannot be set to {state}.")

    def mark_ready(self, number):
        """Never adds the label over an edit that would be distrusted: that would make Pushboat vouch for it."""
        fresh = self.ticket(self.query(ONE, number=number)["issue"])
        if fresh.state in ("done", "canceled"):
            self.github.call("PATCH", f"{self.path}/issues/{number}", {"state": "open"})
        if READY not in fresh.labels and not fresh.distrust:
            self.add(number, READY)
        self.remove(number, STARTED)

    def add(self, number, name):
        self.github.call("POST", f"{self.path}/issues/{number}/labels", {"labels": [name]})

    def remove(self, number, name):
        try:
            self.github.call("DELETE", f"{self.path}/issues/{number}/labels/{quote(name, safe='')}")
        except Refused as e:
            if e.status != 404:  # it was not on
                raise

    def label(self, ticket, name, on):
        if on and name.lower() == READY:
            self.mark_ready(number_of(ticket.key))
        elif on:
            self.add(number_of(ticket.key), name)
        else:
            self.remove(number_of(ticket.key), name)

    def comment(self, ticket, text):
        self.github.call("POST", f"{self.path}/issues/{number_of(ticket.key)}/comments", {"body": calls_nobody(text)})

    def block(self, ticket, by):
        """This ticket waits for the one with the key `by`."""
        self.link(number_of(ticket.key), self.github.call("GET", f"{self.path}/issues/{number_of(by)}")["id"])

    def file(self, title, body, priority, blocks=None, after=(), ready=True, like=None):
        """Files a ready ticket and returns its key. The ready label goes on last, so it cannot start before what it
        waits for is linked. Run again after a cut, it finishes the same ticket. like: a ticket whose milestone and area it
        shares. ready: False leaves it in the backlog."""
        waits = [number_of(key) for key in after]
        blocked = number_of(blocks.key) if blocks else None
        body = calls_nobody(body)
        # the exact text only: the ready label vouches for whatever the issue says
        made = next((t for t in self.open_tickets() if t.title == title and t.body.replace("\r\n", "\n") == body), None)
        if made:
            number, database_id = int(made.key), int(made.id)
        else:
            labels = [name for name, rank in PRIORITIES.items() if rank == priority]
            new = {"title": title, "body": body, "labels": labels + ([f"area: {like.area}"] if like and like.area else [])}
            if like and like.release:
                new |= {"milestone": m["number"] for m in self.github.pages(f"{self.path}/milestones", {"state": "open"}) if m["title"] == like.release}
            got = self.github.call("POST", f"{self.path}/issues", new)
            number, database_id = got["number"], got["id"]
        for before in waits:
            self.link(number, self.github.call("GET", f"{self.path}/issues/{before}")["id"])
        if blocked:
            self.link(blocked, database_id)
        if ready and (not made or READY not in made.labels):
            self.add(number, READY)
        return str(number)

    def link(self, number, blocker_id):
        try:
            self.github.call("POST", f"{self.path}/issues/{number}/dependencies/blocked_by", {"issue_id": blocker_id})
        except Refused as e:
            if e.status != 422:  # already linked
                raise

    def prepare(self):
        """Makes the labels and the ticket form. Returns what it could not do, in words for the page."""
        for name, color in LABELS.items():
            try:
                self.github.call("POST", f"{self.path}/labels", {"name": name, "color": color})
            except Refused as e:
                if e.status != 422:  # it is there already
                    raise
        try:
            self.github.call("GET", f"{self.path}/contents/{FORM_PATH}")
            return []
        except Refused as e:
            if e.status != 404:
                raise
        content = base64.b64encode(ticket_form()["github"].encode()).decode()
        try:  # on the default branch, whichever one is worked from: GitHub reads forms from there only
            self.github.call("PUT", f"{self.path}/contents/{FORM_PATH}",
                             {"message": f"Add the issue form for {NAME}", "content": content})
        except Refused as e:
            return [f"The issue form was not added: {e}"]
        return []
