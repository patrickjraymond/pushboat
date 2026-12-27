"""An in-memory GitHub. It is a transport: give it to `Owner(github)` or `App(settings, github)`.

It refuses what GitHub would refuse, records what was asked and as whom in `asked`, and can go `offline`, refuse every
sign-in (`signed_out`), spend its rate limit (`limited`) or show a write late (`slow`, a number of reads)."""
from __future__ import annotations

import base64
import copy
import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, unquote, urlsplit

from pushboat.github import offline

REPO = "larkspur/birdlist"
# What the App's token may change. Everything else it asks to change is refused.
APP_MAY_CHANGE = (("POST", r"pulls"), ("PATCH", r"pulls/\d+"), ("PUT", r"pulls/\d+/merge"), ("POST", r"issues/\d+/comments"),
                  ("DELETE", r"git/refs/heads/.+"))


class No(Exception):
    def __init__(self, status, message, headers=None):
        self.status, self.message, self.headers = status, message, headers or {}


def said_at(time):
    return time and time.strftime("%Y-%m-%dT%H:%M:%SZ")


def need(found, message="Not Found"):
    if not found:
        raise No(404, message)
    return found


class Data:
    """Everything the repository holds."""

    def __init__(self):
        self.private, self.merge_methods = True, {"allow_merge_commit": True, "allow_squash_merge": True, "allow_rebase_merge": True}
        self.people = {"owner": "admin"}  # login: admin, write or read
        self.issues, self.pulls, self.comments, self.files = {}, {}, {}, {}
        self.labels, self.milestones, self.rules = set(), [], []
        self.checks, self.statuses, self.suites, self.logs = {}, {}, {}, {}
        self.workflows, self.runs, self.jobs, self.reruns = [], [], {}, []
        self.deleted = []  # branches
        self.refuses = {}  # {the start of a branch: why a rule of the project lets no pull request from there merge}
        self.branches = {}  # the other branches than main, each with its files. `files` are main's


class Files:
    def __init__(self, files):
        self.files = files


class FakeGitHub:
    def __init__(self, repo=REPO):
        self.repo, self.data, self.asked, self.tokens = repo, Data(), [], {}
        self.offline = self.signed_out = self.limited = False
        self.scopes = None  # what GitHub says a sign-in may do; it says nothing for a fine-grained token
        self.slow, self.behind, self.stale = 0, None, 0
        self.time = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)

    # ---- setting the scene
    def now(self):
        self.time += timedelta(minutes=1)
        return self.time.strftime("%Y-%m-%dT%H:%M:%SZ")

    def actor(self, login):
        return {"__typename": "Bot" if login.endswith("[bot]") else "User", "login": login.removesuffix("[bot]")}

    def add_issue(self, title, body="", by="owner", labels=(), milestone="", number=None):
        number = number or 1 + max([*self.data.issues, *self.data.pulls], default=0)
        self.data.issues[number] = {"number": number, "id": 1000 + number, "title": title, "body": body, "by": by, "labels": [],
                                    "state": "OPEN", "reason": None, "milestone": milestone, "created": self.now(), "events": [],
                                    "edits": [], "blocked_by": []}
        if milestone and milestone not in self.data.milestones:
            self.data.milestones.append(milestone)
        for name in labels:
            self.add_label(number, name, by)
        return number

    def add_label(self, number, name, by="owner"):
        issue = self.data.issues[number]
        self.data.labels.add(name)
        if name not in issue["labels"]:
            issue["labels"].append(name)
            issue["events"].append({"__typename": "LabeledEvent", "createdAt": self.now(), "actor": self.actor(by),
                                    "label": {"name": name}})

    def edit(self, number, by, title=None, body=None):
        issue, at = self.data.issues[number], self.now()
        if title is not None:
            issue["title"] = title
            issue["events"].append({"__typename": "RenamedTitleEvent", "createdAt": at, "actor": self.actor(by)})
        if body is not None:
            issue["body"] = body
            issue["edits"].insert(0, {"editedAt": at, "editor": self.actor(by)})

    def comment_as(self, number, who, text):
        login = who.removesuffix("[bot]")
        self.data.comments.setdefault(number, []).append(
            {"body": text, "created_at": self.now(), "user": {"login": login, "type": self.actor(who)["__typename"]}})

    def push(self, branch, sha, repo=None):
        """A branch got a new head; its open pull request follows."""
        for pull in self.data.pulls.values():
            if pull["ref"] == branch and pull["from"] == (repo or self.repo) and pull["state"] == "open":
                pull["sha"] = sha

    def add_pull(self, branch, sha="a" * 40, repo=None, title="A change", body=""):
        number = 1 + max([*self.data.issues, *self.data.pulls], default=0)
        self.data.pulls[number] = {"number": number, "ref": branch, "sha": sha, "from": repo or self.repo, "title": title,
                                   "body": body, "base": "main", "state": "open", "merged": False, "mergeable": "MERGEABLE",
                                   "created": self.now(), "closed": None, "by": "owner"}
        return number

    def check(self, sha, name, conclusion="success", status="completed", log="", app="github-actions"):
        """A check of a commit. The same name again is the same check, further on: queued, then in progress, then completed."""
        run = next((one for one in self.data.checks.get(sha, ()) if one["name"] == name), None)
        if not run:
            run = {"id": 1 + sum(map(len, self.data.checks.values())), "name": name, "app": {"slug": app}, "output": {}, "queued": self.time, "started": None, "ended": None}
            self.data.checks.setdefault(sha, []).append(run)
        run.update(status=status, conclusion=conclusion if status == "completed" else None, started=run["started"] or (None if status == "queued" else self.time),
                   ended=self.time if status == "completed" else None)
        self.data.logs[run["id"]] = log

    def workflow(self, file, name, text):
        self.data.files[f".github/workflows/{file}"] = text
        self.data.workflows.append({"id": 1 + len(self.data.workflows), "name": name, "path": f".github/workflows/{file}"})

    def run_of(self, workflow_id, title, status="completed", conclusion="success", steps=()):
        """A workflow run with one job; steps are (name, conclusion)."""
        run_id = 100 + len(self.data.runs)
        at = self.now()
        self.data.runs.insert(0, {"id": run_id, "workflow": workflow_id, "display_title": title, "head_branch": "main",
                                  "status": status, "conclusion": conclusion, "created_at": at, "run_started_at": at,
                                  "html_url": f"https://github.com/{self.repo}/actions/runs/{run_id}"})
        self.data.jobs[run_id] = [{"name": "release", "steps": [
            {"name": n, "status": "completed" if c else "in_progress", "conclusion": c, "started_at": at, "completed_at": self.now()}
            for n, c in steps]}]
        return run_id

    # ---- the transport
    def __call__(self, method, target, data, authorization):
        if self.offline:
            raise offline("GitHub is not answering: no route to host")
        url = urlsplit(target)
        body = json.loads(data) if data else None
        who = self.who(authorization)
        self.asked.append((who, method, url.path, body))
        try:
            if self.signed_out or not who:
                raise No(401, "Bad credentials")
            if self.limited:
                raise No(403, "API rate limit exceeded", {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1893456000"})
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            status, result = self.route(who, method, url.path, query, body)
        except No as e:
            return e.status, e.headers, json.dumps({"message": e.message})
        said = {} if self.scopes is None else {"X-Oauth-Scopes": self.scopes}
        return status, said, result if isinstance(result, str) else json.dumps(result)

    def who(self, authorization):
        if authorization is None:
            return "owner"
        token = authorization.removeprefix("Bearer ")
        if token.count(".") == 2:
            return "jwt"
        return "app" if token in self.tokens else ""

    def reading(self):
        if self.stale:
            self.stale -= 1
            return self.behind
        return self.data

    def writing(self):
        if self.slow:
            self.behind, self.stale = copy.deepcopy(self.data), self.slow
        return self.data

    def route(self, who, method, path, query, body):
        if path == "graphql":
            return 200, self.graphql(body["query"], body["variables"])
        if match := re.fullmatch(r"app-manifests/([^/]+)/conversions", path):
            need(match[1] == "good-code")
            return 201, {"id": 77, "slug": "birdlist-builder", "pem": "-----BEGIN KEY-----\n"}
        if match := re.fullmatch(r"app/installations/(\d+)/access_tokens", path):
            return self.new_token(who, int(match[1]), body)
        if path == "user" and who == "owner":
            return 200, {"login": "owner"}
        prefix = f"repos/{self.repo}"
        need(path == prefix or path.startswith(prefix + "/"))
        rest = path[len(prefix) + 1:]
        if rest == "installation":
            if who != "jwt":
                raise No(401, "A JSON web token could not be decoded")
            return 200, {"id": 9}
        if who == "jwt":
            raise No(401, "Bad credentials")
        if method != "GET" and who == "app" and not any(m == method and re.fullmatch(p, rest) for m, p in APP_MAY_CHANGE):
            raise No(403, "Resource not accessible by integration")
        data = self.reading() if method == "GET" else self.writing()
        for wanted, pattern, handler in ROUTES:
            if wanted == method and (match := re.fullmatch(pattern, rest)):
                result = handler(self, data, query, body, *match.groups())
                if isinstance(result, list):
                    size, page = int(query.get("per_page", 30)), int(query.get("page", 1))
                    assert size <= 100, "GitHub gives a hundred at most"
                    result = result[(page - 1) * size:page * size]
                return 201 if method == "POST" else 200, result
        raise No(404, "Not Found")

    def new_token(self, who, installation, body):
        if who != "jwt":
            raise No(401, "A JSON web token could not be decoded")
        need(installation == 9)
        if "workflows" in body["permissions"] or body["repositories"] != [self.repo.split("/")[1]]:
            raise No(422, "The permissions requested are not granted to this installation.")
        token = f"ghs_{len(self.tokens) + 1:036d}"
        self.tokens[token] = body
        later = (datetime.now(timezone.utc) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return 201, {"token": token, "expires_at": later}

    # ---- GraphQL, told apart by the query's name
    def graphql(self, query, variables):
        name = re.match(r"query (\w+)", query)[1]
        if f"{variables['owner']}/{variables['name']}" != self.repo:
            return {"errors": [{"type": "NOT_FOUND", "message": "Could not resolve to a Repository"}]}
        if any(int(n) > 100 for n in re.findall(r"(?:first|last): (\d+)", query)):
            return {"errors": [{"message": "Requesting more than 100 records is not allowed."}]}
        data = self.reading()
        if name == "PullRequests":
            pulls = [self.pull_node(data, p) for p in reversed(list(data.pulls.values()))]
            return {"data": {"repository": {"open": {"nodes": [p for p in pulls if p["state"] == "OPEN"]},
                                            "ended": {"nodes": [p for p in pulls if p["state"] != "OPEN"]}}}}
        if name == "Checks":
            wanted = [int(n) for n in re.findall(r"pullRequest\(number: (\d+)\)", query)]
            assert len(wanted) <= 20, "too much in one question"
            return {"data": {"repository": {f"p{n}": self.pull_node(data, data.pulls[n]) for n in wanted}}}
        if name == "OneIssue":
            return {"data": {"repository": {"issue": self.issue_node(data, data.issues[variables["number"]])}}}
        found = sorted(data.issues.values(), key=lambda i: i["number"])
        if name == "OpenIssues":
            found = [i for i in found if i["state"] == "OPEN"]
        else:
            found = [i for i in found if i["milestone"] == data.milestones[int(variables["milestone"]) - 1]]
        start = int(variables.get("after") or 0)
        page = {"pageInfo": {"hasNextPage": len(found) > start + 100, "endCursor": str(start + 100)},
                "nodes": [self.issue_node(data, i) for i in found[start:start + 100]]}
        return {"data": {"repository": {"issues": page}}}

    def issue_node(self, data, i):
        blockers = [{"number": n, "state": data.issues[n]["state"], "stateReason": data.issues[n]["reason"], "repository": {"nameWithOwner": self.repo}}
                    for n in i["blocked_by"]]
        return {"databaseId": i["id"], "number": i["number"], "title": i["title"], "body": i["body"], "createdAt": i["created"],
                "url": f"https://github.com/{self.repo}/issues/{i['number']}", "state": i["state"], "stateReason": i["reason"],
                "author": self.actor(i["by"]), "lastEditedAt": i["edits"][0]["editedAt"] if i["edits"] else None,
                "editor": i["edits"][0]["editor"] if i["edits"] else None,
                "milestone": {"title": i["milestone"]} if i["milestone"] else None,
                "labels": {"nodes": [{"name": n} for n in i["labels"]]}, "blockedBy": {"nodes": blockers},
                "timelineItems": {"nodes": i["events"][-100:]},
                "userContentEdits": {"pageInfo": {"hasNextPage": len(i["edits"]) > 100}, "nodes": i["edits"][:100]}}

    def pull_node(self, data, p):
        def upper(value):
            return value and value.upper()
        contexts = [{"__typename": "CheckRun", "status": upper(c["status"]), "conclusion": upper(c["conclusion"]), "startedAt": said_at(c["started"]), "completedAt": said_at(c["ended"])}
                    for c in data.checks.get(p["sha"], [])]
        contexts += [{"__typename": "StatusContext", "context": s["context"], "state": upper(s["state"]), "createdAt": said_at(self.time)} for s in data.statuses.get(p["sha"], [])]
        commit = {"statusCheckRollup": {"contexts": {"nodes": contexts}} if contexts else None,
                  "checkSuites": {"nodes": [{"createdAt": said_at(self.time), **suite} for suite in data.suites.get(p["sha"], ())] or self.suite_of(data, p["sha"])}}
        return {"number": p["number"], "state": "MERGED" if p["merged"] else p["state"].upper(), "headRefName": p["ref"],
                "headRefOid": p["sha"], "baseRefName": p["base"], "mergeable": p["mergeable"], "createdAt": p["created"],
                "closedAt": p["closed"], "url": f"https://github.com/{self.repo}/pull/{p['number']}",
                "isCrossRepository": p["from"] != self.repo, "commits": {"nodes": [{"commit": commit}]}}

    @staticmethod
    def suite_of(data, sha):
        """The suite that GitHub shows for the checks of a workflow, with its run. Another service's checks have none."""
        own = [c for c in data.checks.get(sha, []) if c["app"]["slug"] == "github-actions"]
        said = {c["conclusion"] for c in own}
        ended = all(c["status"] == "completed" for c in own)
        worst = next((one for one in ("failure", "timed_out", "action_required", "cancelled", "success", "skipped", "neutral") if one in said), next(iter(said - {None}), None))
        return [{"status": "COMPLETED" if ended else "IN_PROGRESS", "conclusion": worst.upper() if ended and worst else None, "createdAt": said_at(min(c["queued"] for c in own)),
                 "workflowRun": {"databaseId": 7}}] if own else []

    # ---- REST, one function a route
    def awaited(self, data, p):
        """The names of the statuses that the rules ask for and that nobody reported yet for this pull request."""
        return [s["context"] for s in data.statuses.get(p["sha"], []) if s["state"] == "expected"]

    def rest_pull(self, p):
        return {"number": p["number"], "state": p["state"], "merged": p["merged"], "title": p["title"], "body": p["body"],
                "mergeable_state": "blocked" if p.get("blocked") or self.awaited(self.data, p) else "clean", "head": {"ref": p["ref"], "sha": p["sha"], "repo": {"full_name": p["from"]}}, "base": {"ref": p["base"]}}

    def get_repo(self, data, query, body):
        return {"full_name": self.repo, "private": data.private, **data.merge_methods}

    def get_permission(self, data, query, body, login):
        return {"permission": data.people[need(login in data.people and login)]}

    def get_collaborators(self, data, query, body):
        keep = ("admin", "write") if query.get("permission") == "push" else ("admin", "write", "read")
        return [{"login": who, "type": "User"} for who, may in data.people.items() if may in keep]

    def get_milestones(self, data, query, body):
        return [{"number": n, "title": title} for n, title in enumerate(data.milestones, 1)]

    def post_issue(self, data, query, body):
        if not body.get("title"):
            raise No(422, "Validation Failed")
        number = self.add_issue(body["title"], body.get("body", ""), labels=body.get("labels", ()))
        return {"number": number, "id": data.issues[number]["id"]}

    def get_issue(self, data, query, body, number):
        return {"number": int(number), "id": data.issues[need(int(number) in data.issues and int(number))]["id"]}

    def patch_issue(self, data, query, body, number):
        issue = data.issues[need(int(number) in data.issues and int(number))]
        issue["state"], issue["reason"] = body["state"].upper(), (body.get("state_reason") or "").upper() or None
        return {"number": int(number)}

    def post_issue_labels(self, data, query, body, number):
        need(int(number) in data.issues)
        for name in body["labels"]:
            self.add_label(int(number), name)
        return []

    def delete_issue_label(self, data, query, body, number, name):
        labels = data.issues[need(int(number) in data.issues and int(number))]["labels"]
        need(unquote(name) in labels, "Label does not exist")
        labels.remove(unquote(name))
        return []

    def get_comments(self, data, query, body, number):
        return data.comments.get(int(number), [])

    def post_comment(self, data, query, body, number):
        need(int(number) in data.issues or int(number) in data.pulls)
        self.comment_as(int(number), "owner", body["body"])
        return {}

    def get_blocked_by(self, data, query, body, number):
        return [{"number": n} for n in data.issues[int(number)]["blocked_by"]]

    def post_blocked_by(self, data, query, body, number):
        blocker = next((i["number"] for i in data.issues.values() if i["id"] == body["issue_id"]), None)
        need(blocker)
        if blocker in data.issues[int(number)]["blocked_by"] or blocker == int(number):
            raise No(422, "Validation Failed")
        data.issues[int(number)]["blocked_by"].append(blocker)
        return {}

    def post_label(self, data, query, body):
        if body["name"] in data.labels:
            raise No(422, "Validation Failed")
        data.labels.add(body["name"])
        return {}

    def get_branches(self, data, query, body):
        return [{"name": name} for name in sorted(["main", *data.branches])]

    def get_contents(self, data, query, body, path):
        data = Files(data.branches.get(query.get("ref"), data.files))
        if path in data.files:
            return {"name": path.split("/")[-1], "sha": f"sha-of-{path}", "content": base64.b64encode(data.files[path].encode()).decode()}
        inside = [{"name": p[len(path) + 1:]} for p in data.files if p.startswith(path + "/")]
        return need(inside)

    def put_contents(self, data, query, body, path):
        data = Files(data.branches.get(body.get("branch"), data.files))
        if path in data.files and "sha" not in body:
            raise No(422, "\"sha\" wasn't supplied")
        data.files[path] = base64.b64decode(body["content"]).decode()
        return {}

    def get_rules(self, data, query, body, branch):
        return data.rules

    def get_pulls(self, data, query, body):
        owner, _, ref = query.get("head", ":").partition(":")
        return [self.rest_pull(p) for p in data.pulls.values()
                if (not ref or p["ref"] == ref and p["from"].split("/")[0] == owner)
                and query.get("state", "open") in ("all", p["state"])]

    def get_pull(self, data, query, body, number):
        return self.rest_pull(data.pulls[need(int(number) in data.pulls and int(number))])

    def post_pull(self, data, query, body):
        if any(p["ref"] == body["head"] and p["state"] == "open" and p["from"] == self.repo for p in data.pulls.values()):
            raise No(422, "A pull request already exists")
        number = self.add_pull(body["head"], title=body["title"], body=body["body"])
        data.pulls[number]["base"] = body["base"]
        return {"number": number}

    def patch_pull(self, data, query, body, number):
        data.pulls[int(number)].update({k: v for k, v in body.items() if k in ("title", "body", "state")}, **({"closed": self.now()} if body.get("state") == "closed" else {}))
        return {}

    def delete_ref(self, data, query, body, name):
        if name in data.deleted or not any(p["ref"] == name for p in data.pulls.values()):
            raise No(422, "Reference does not exist")
        data.deleted.append(name)
        for pull in data.pulls.values():  # without its branch a pull request is closed, merged or not
            if pull["ref"] == name and pull["state"] == "open":
                pull.update(state="closed", closed=self.now())

    def put_merge(self, data, query, body, number):
        pull = data.pulls[need(int(number) in data.pulls and int(number))]
        if why := pull.get("blocked") or next((why for start, why in data.refuses.items() if pull["ref"].startswith(start)), ""):
            raise No(405, why)
        if awaited := self.awaited(data, pull):
            raise No(405, f'Required status check "{awaited[0]}" is expected.')
        if pull["state"] != "open" or pull["mergeable"] == "CONFLICTING":
            raise No(405, "Pull Request is not mergeable")
        if body["sha"] != pull["sha"]:
            raise No(409, "Head branch was modified. Review and try the merge again.")
        if not data.merge_methods[{"merge": "allow_merge_commit", "squash": "allow_squash_merge",
                                   "rebase": "allow_rebase_merge"}[body["merge_method"]]]:
            raise No(405, "Merge method not allowed")
        for rule in data.rules:
            if body["merge_method"] not in ((rule.get("parameters") or {}).get("allowed_merge_methods") or (body["merge_method"],)) or rule["type"] == "required_linear_history" and body["merge_method"] == "merge":
                raise No(405, "Repository rule violations found: Merge method not allowed")
        pull.update(state="closed", merged=True, closed=self.now())
        return {"merged": True}

    def get_review_comments(self, data, query, body, number):
        return []

    def get_reviews(self, data, query, body, number):
        return []

    def get_check_runs(self, data, query, body, sha):
        runs = [{**{name: value for name, value in run.items() if name not in ("queued", "started", "ended")}, "started_at": said_at(run["started"])} for run in data.checks.get(sha, [])]
        return {"total_count": len(runs), "check_runs": runs}

    def get_status(self, data, query, body, sha):
        return {"statuses": data.statuses.get(sha, [])}

    def get_log(self, data, query, body, job):
        return need(data.logs.get(int(job)))

    def get_workflows(self, data, query, body):
        return {"workflows": data.workflows}

    def get_runs(self, data, query, body, workflow):
        return {"workflow_runs": [r for r in data.runs if r["workflow"] == int(workflow)][:int(query.get("per_page", 30))]}

    def get_jobs(self, data, query, body, run):
        return {"jobs": data.jobs[int(run)]}

    def post_rerun(self, data, query, body, run):
        need(any(r["id"] == int(run) for r in data.runs))
        data.reruns.append(int(run))
        return {}


F = FakeGitHub
ROUTES = (
    ("DELETE", r"git/refs/heads/(.+)", F.delete_ref),
    ("GET", r"", F.get_repo), ("GET", r"collaborators/([^/]+)/permission", F.get_permission),
    ("GET", r"collaborators", F.get_collaborators), ("GET", r"milestones", F.get_milestones), ("POST", r"issues", F.post_issue),
    ("GET", r"issues/(\d+)", F.get_issue), ("PATCH", r"issues/(\d+)", F.patch_issue),
    ("POST", r"issues/(\d+)/labels", F.post_issue_labels), ("DELETE", r"issues/(\d+)/labels/([^/]+)", F.delete_issue_label),
    ("GET", r"issues/(\d+)/comments", F.get_comments), ("POST", r"issues/(\d+)/comments", F.post_comment),
    ("GET", r"issues/(\d+)/dependencies/blocked_by", F.get_blocked_by),
    ("POST", r"issues/(\d+)/dependencies/blocked_by", F.post_blocked_by), ("POST", r"labels", F.post_label),
    ("GET", r"contents/(.+)", F.get_contents), ("PUT", r"contents/(.+)", F.put_contents), ("GET", r"rules/branches/(.+)", F.get_rules),
    ("GET", r"branches", F.get_branches), ("GET", r"pulls", F.get_pulls), ("GET", r"pulls/(\d+)", F.get_pull), ("POST", r"pulls", F.post_pull),
    ("PATCH", r"pulls/(\d+)", F.patch_pull), ("PUT", r"pulls/(\d+)/merge", F.put_merge),
    ("GET", r"pulls/(\d+)/comments", F.get_review_comments), ("GET", r"pulls/(\d+)/reviews", F.get_reviews),
    ("GET", r"commits/([0-9a-f]+)/check-runs", F.get_check_runs), ("GET", r"commits/([0-9a-f]+)/status", F.get_status),
    ("GET", r"actions/jobs/(\d+)/logs", F.get_log), ("GET", r"actions/workflows", F.get_workflows),
    ("GET", r"actions/workflows/(\d+)/runs", F.get_runs), ("GET", r"actions/runs/(\d+)/jobs", F.get_jobs),
    ("POST", r"actions/runs/(\d+)/rerun-failed-jobs", F.post_rerun),
)
