"""An in-memory Linear workspace with one team. It is a transport: give it to `Linear(settings, linear, key=...)`.

It takes only its own `key`, refuses ids it does not know, records what was asked in `asked`, and can go `offline`,
refuse the key (`signed_out`), spend its rate limit (`limited`) or show a write late (`slow`, a number of reads)."""
from __future__ import annotations

import copy
import json
import re
from datetime import datetime, timedelta, timezone

from pushboat.github import offline

KEY = "lin_api_fake"
STATES = (("Triage", "triage"), ("Backlog", "backlog"), ("Ready", "unstarted"), ("In Progress", "started"),
          ("Done", "completed"), ("Canceled", "canceled"))


class No(Exception):
    def __init__(self, message, code="INVALID_INPUT", status=400):
        self.message, self.code, self.status = message, code, status


class FakeLinear:
    def __init__(self, team="BIR"):
        self.team, self.asked = team, []
        self.states = {f"state-{i}": {"id": f"state-{i}", "name": name, "type": kind, "position": i}
                       for i, (name, kind) in enumerate(STATES)}
        self.labels, self.issues, self.relations, self.comments = {}, {}, [], {}
        self.releases = []  # names of the open ones
        self.has_releases = True
        self.closed_releases = False  # whether this key may put nothing into one
        self.users = [{"name": "Owner", "active": True, "guest": False, "app": False, "isMe": True}]
        self.offline = self.signed_out = self.limited = False
        self.slow, self.behind, self.stale = 0, None, 0
        self.time = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def now(self):
        self.time += timedelta(minutes=1)
        return self.time.strftime("%Y-%m-%dT%H:%M:%S.000Z")

    def state_id(self, name):
        return next(i for i, s in self.states.items() if s["name"] == name)

    def label_id(self, name):
        for key, value in self.labels.items():
            if value.lower() == name.lower():
                return key
        key = f"label-{len(self.labels)}"
        self.labels[key] = name
        return key

    def person(self, name):
        """The user of that name, or None: what an integration does has no person behind it."""
        return next((u for u in self.users if u["name"] == name), None)

    def add_issue(self, title, body="", state="Backlog", priority=0, labels=(), release="", estimate=None, by="Owner", made_in="Backlog"):
        number = len(self.issues) + 1
        issue = {"id": f"issue-{number}", "identifier": f"{self.team}-{number}", "title": title, "description": body,
                 "priority": priority, "estimate": estimate, "createdAt": self.now(), "updatedAt": self.now(),
                 "state": self.state_id(made_in), "labels": [self.label_id(n) for n in labels], "release": release,
                 "creator": self.person(by), "history": []}
        self.issues[issue["id"]] = issue
        if release and release not in self.releases:
            self.releases.append(release)
        if state != "Backlog":
            self.move(issue["identifier"], state, by)
        return issue["identifier"]

    def find(self, key):
        for issue in self.issues.values():
            if key in (issue["id"], issue["identifier"]):
                return issue
        raise No("Entity not found: Issue")

    def move(self, key, state, by="Owner"):
        issue = self.find(key)
        before, issue["state"], issue["updatedAt"] = issue["state"], self.state_id(state), self.now()
        self.happened(issue, by, fromStateId=before, toStateId=issue["state"])

    def happened(self, issue, by, **what):
        at = issue["updatedAt"]
        issue["history"].insert(0, {"createdAt": at, "updatedAt": at, "actor": self.person(by), "fromStateId": None, "toStateId": None,
                                    "fromTitle": None, "updatedDescription": None, "descriptionUpdatedBy": None, **what})

    def edit(self, key, by, title=None, body=None, joined=False):
        """joined: Linear puts it into the entry before, which keeps its time and its actor."""
        issue = self.find(key)
        issue["updatedAt"], what = self.now(), {}
        if title is not None:
            what["fromTitle"], issue["title"] = issue["title"], title
        if body is not None:
            issue["description"] = body
            what.update(updatedDescription=True, descriptionUpdatedBy=[p for p in [self.person(by)] if p] or None)
        if joined:
            issue["history"][0].update(what, updatedAt=issue["updatedAt"])
        else:
            self.happened(issue, by, **what)

    def comment_as(self, key, user, body):
        """user: one of `users`, or None for what an integration brought in."""
        self.comments.setdefault(self.find(key)["id"], []).append({"createdAt": self.now(), "body": body, "user": user})

    def __call__(self, method, target, data, authorization):
        if self.offline:
            raise offline("Linear is not answering: no route to host")
        sent = json.loads(data)
        kind, name = re.match(r"\s*(query|mutation) (\w+)", sent["query"]).groups()
        self.asked.append((name, sent["variables"]))
        try:
            if self.signed_out or authorization != KEY:
                raise No("Authentication required", "AUTHENTICATION_ERROR")
            if self.limited:
                raise No("Rate limit exceeded", "RATELIMITED")
            if kind == "query" and self.stale:
                self.stale -= 1
                current, self.issues = self.issues, self.behind
                try:
                    result = getattr(self, name)(sent["query"], sent["variables"])
                finally:
                    self.issues = current
            else:
                if kind == "mutation" and self.slow:
                    self.behind, self.stale = copy.deepcopy(self.issues), self.slow
                result = getattr(self, name)(sent["query"], sent["variables"])
        except No as e:
            return e.status, {}, json.dumps({"errors": [{"message": e.message, "extensions": {"code": e.code}}]})
        return 200, {}, json.dumps({"data": result})

    # ---- queries, one method for each name
    def Team(self, query, v):
        found = v["team"] == self.team
        return {"teams": {"nodes": [{"id": "team-1"}] if found else []},
                "workflowStates": {"nodes": list(self.states.values()) if found else []},
                "issueLabels": {"nodes": [{"id": i, "name": n, "team": {"key": self.team}} for i, n in self.labels.items()]}}

    def node(self, issue, query):
        blockers = [{"type": "blocks", "issue": {"identifier": self.issues[a]["identifier"],
                                                 "state": {k: self.states[self.issues[a]["state"]][k] for k in ("name", "type")}}}
                    for a, b in self.relations if b == issue["id"] and a in self.issues]
        node = {**issue, "url": f"https://linear.app/x/issue/{issue['identifier']}", "project": None,
                "state": self.states[issue["state"]], "labels": {"nodes": [{"name": self.labels[i]} for i in issue["labels"]]},
                "inverseRelations": {"nodes": blockers}, "history": {"nodes": issue["history"][:20], "pageInfo": {"hasNextPage": len(issue["history"]) > 20}}}
        if "releases(" in query:
            node["releases"] = {"nodes": [{"name": issue["release"]}] if issue["release"] else []}
        return node

    def page(self, query, v, found):
        if "releases" in query and not self.has_releases:
            raise No("Releases are not available on this plan")
        start, most = int(v.get("after") or 0), int(re.search(r"issues\(first: (\d+)", query)[1])
        return {"issues": {"pageInfo": {"hasNextPage": len(found) > start + most, "endCursor": str(start + most)},
                           "nodes": [self.node(i, query) for i in found[start:start + most]]}}

    def OpenIssues(self, query, v):
        ended = ("completed", "canceled")
        return self.page(query, v, [i for i in self.issues.values() if self.states[i["state"]]["type"] not in ended])

    def ReleaseIssues(self, query, v):
        return self.page(query, v, [i for i in self.issues.values() if i["release"] == v["release"]])

    def InState(self, query, v):
        found = [i for i in self.issues.values() if self.states[i["state"]]["name"] == v["state"]]
        return {"issues": {"nodes": [{"id": i["id"], "labels": {"nodes": [{"name": self.labels[n]} for n in i["labels"]]}}
                                     for i in found[:250]]}}

    def Releases(self, query, v):
        if re.search(r'nin: \["', query):  # a stage is one of Linear's own words, so it stands without quotes
            raise No('Enum "ReleaseStageType" cannot represent non-enum value', "GRAPHQL_VALIDATION_FAILED")
        if not self.has_releases:
            raise No("Releases are not available on this plan")
        return {"releases": {"nodes": [{"id": f"release-{name}", "name": name} for name in self.releases]}}

    def Users(self, query, v):
        return {"users": {"nodes": self.users}}

    def IssueId(self, query, v):
        return {"issue": {"id": self.find(v["key"])["id"]}}

    def Comments(self, query, v):
        return {"issue": {"comments": {"nodes": self.comments.get(self.find(v["id"])["id"], [])}}}

    # ---- the changes
    def Update(self, query, v):
        issue, new = self.find(v["id"]), v["input"]
        unknown = set(new) - {"stateId", "addedLabelIds", "removedLabelIds"}
        ids = [*new.get("addedLabelIds", []), *new.get("removedLabelIds", [])]
        if unknown or any(i not in self.labels for i in ids) or new.get("stateId", "state-0") not in self.states:
            raise No("Argument Validation Error")
        if "stateId" in new:
            self.move(issue["id"], self.states[new["stateId"]]["name"])
        issue["labels"] = [i for i in issue["labels"] if i not in new.get("removedLabelIds", [])]
        issue["labels"] += [i for i in new.get("addedLabelIds", []) if i not in issue["labels"]]
        issue["updatedAt"] = self.now()
        return {"issueUpdate": {"success": True, "issue": {"updatedAt": issue["updatedAt"]}}}

    def Comment(self, query, v):
        self.comment_as(v["input"]["issueId"], self.users[0], v["input"]["body"])
        return {"commentCreate": {"success": True}}

    def File(self, query, v):
        new = v["input"]
        if new["teamId"] != "team-1" or not new["title"] or new["stateId"] not in self.states:
            raise No("Argument Validation Error")
        if "releaseIds" in new and (self.closed_releases or not self.has_releases):
            raise No("You do not have access to this release")
        key = self.add_issue(new["title"], new["description"], self.states[new["stateId"]]["name"], new["priority"],
                             labels=[self.labels[i] for i in new.get("labelIds", [])],
                             release=next((one.removeprefix("release-") for one in new.get("releaseIds", [])), ""))
        return {"issueCreate": {"success": True, "issue": {"id": self.find(key)["id"], "identifier": key}}}

    def Block(self, query, v):
        new = v["input"]
        pair = (self.find(new["issueId"])["id"], self.find(new["relatedIssueId"])["id"])
        if pair in self.relations:
            raise No("Relation already exists")
        self.relations.append(pair)
        return {"issueRelationCreate": {"success": True}}

    def State(self, query, v):
        new = v["input"]
        made = f"state-{len(self.states) + 1}"
        self.states[made] = {"id": made, "name": new["name"], "type": new["type"], "position": new["position"]}
        return {"workflowStateCreate": {"success": True, "workflowState": {"id": made}}}

    def Label(self, query, v):
        if v["input"]["name"].lower() in (n.lower() for n in self.labels.values()):
            raise No("Duplicate label name")
        return {"issueLabelCreate": {"success": True, "issueLabel": {"id": self.label_id(v["input"]["name"])}}}
