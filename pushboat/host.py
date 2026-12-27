"""Pull requests, checks, merges and release workflows. Only branches of this repository are read, never a fork's.

Reading is done as the owner; what a pull request shows as its author is done as the agents' App."""
from __future__ import annotations

import base64
import json
import re
import time
from contextlib import suppress
from datetime import datetime
from fnmatch import fnmatchcase

from pushboat import BRANCH, LINE, brief
from pushboat.github import Refused, Writers
from pushboat.shapes import KEY, Offline, PullRequest
from pushboat.tracker import checked

PASSED = ("SUCCESS", "NEUTRAL", "SKIPPED")
BROKEN = ("CANCELLED", "TIMED_OUT", "STARTUP_FAILURE", "STALE")  # it did not finish, which says nothing of the change
LOG_CHARS = 6000
WAYS = {"merge": "allow_merge_commit", "squash": "allow_squash_merge", "rebase": "allow_rebase_merge"}  # to merge, with the setting of the repository that allows each
FIELDS = "number state headRefName headRefOid baseRefName mergeable createdAt closedAt url isCrossRepository"
CHECKS = """commits(last: 1) { nodes { commit {
    statusCheckRollup { contexts(first: 100) { nodes { __typename
      ... on CheckRun { status conclusion startedAt completedAt } ... on StatusContext { context state createdAt } } } }
    checkSuites(first: 30) { nodes { status conclusion createdAt workflowRun { databaseId } } } } } }"""
AT_ONCE = 15  # pull requests whose checks are asked for in one question: with more, GitHub can take longer than a minute
QUERY = """query PullRequests($owner: String!, $name: String!) { repository(owner: $owner, name: $name) {
  open: pullRequests(first: 100, states: [OPEN], orderBy: {field: UPDATED_AT, direction: DESC}) { nodes { %s } }
  ended: pullRequests(first: 100, states: [MERGED, CLOSED], orderBy: {field: UPDATED_AT, direction: DESC}) { nodes { %s } }
} }""" % (FIELDS, FIELDS)


def branch_of(key):
    """The branch of an issue. A branch of the merge line has its own name."""
    return key if re.fullmatch(LINE + r"\d+", key) else BRANCH + checked(key)


def when(text):
    return datetime.fromisoformat(text) if text else None


def lasted(start, end):
    """A step's time as the page writes it: "40 s", "3 min", or "" while it has none."""
    if not (start and end):
        return ""
    seconds = int((end - start).total_seconds())
    return f"{seconds} s" if seconds < 60 else f"{round(seconds / 60)} min"


def verdict(conclusion):
    return "pass" if conclusion == "SUCCESS" else "skipped" if conclusion in PASSED else "broken" if conclusion in BROKEN else "fail"


def contexts(commit):
    return ((commit["statusCheckRollup"] or {}).get("contexts") or {}).get("nodes", [])


def expected(commit):
    """The names of the statuses that GitHub expects for a commit and that nobody reported yet."""
    return tuple(c["context"] for c in contexts(commit) if c["__typename"] == "StatusContext" and c["state"] == "EXPECTED")


def tested(commit):
    """When the last check of a commit ended. None when none has."""
    return when(max(filter(None, (c["completedAt"] if c["__typename"] == "CheckRun" else c["createdAt"] if c["state"] not in ("PENDING", "EXPECTED") else None for c in contexts(commit))), default=None))


def testing(commit):
    """When the oldest check of a commit that has not ended was started, or queued when none was started yet. None when all have ended."""
    named = contexts(commit)
    runs = [c["startedAt"] for c in named if c["__typename"] == "CheckRun" and c["status"] != "COMPLETED" and c["startedAt"]]
    queued = [c["createdAt"] for c in named if c["__typename"] == "StatusContext" and c["state"] == "PENDING"]
    queued += [suite["createdAt"] for suite in commit["checkSuites"]["nodes"] if suite["workflowRun"] and (suite["status"] != "COMPLETED" or suite["conclusion"] == "ACTION_REQUIRED")]
    return when(min(filter(None, runs or queued), default=None))


def verdicts(commit):
    """pass, fail, waiting, skipped, broken or expected for each check of a commit."""
    named = contexts(commit)
    for c in named:
        if c["__typename"] == "StatusContext":
            yield {"SUCCESS": "pass", "PENDING": "waiting", "EXPECTED": "expected"}.get(c["state"], "fail")
        elif c["status"] != "COMPLETED" or c["conclusion"] == "ACTION_REQUIRED":
            yield "waiting"
        else:
            yield verdict(c["conclusion"])
    # a workflow that waits for approval, or died before its first job, shows only here
    for suite in commit["checkSuites"]["nodes"]:
        if suite["conclusion"] == "ACTION_REQUIRED" or suite["status"] == "WAITING":
            yield "waiting"
        elif suite["workflowRun"] and suite["status"] != "COMPLETED":
            yield "waiting"
        elif suite["workflowRun"] and not (named and suite["conclusion"] == "CANCELLED"):  # which stays there when a newer run replaced it
            yield verdict(suite["conclusion"])


def reaches(pattern, path):
    """GitHub's own patterns for paths: `*` stays in one folder and `**` does not."""
    made = re.sub(r"\\\*\\\*/?|\\\*|\\\?", lambda m: {"\\*": "[^/]*", "\\?": "?"}.get(m[0], ".*"), re.escape(pattern))
    try:
        return bool(re.fullmatch(made, path))
    except re.error:
        return True  # not to be read here, so nothing is left out for it


def runs_on_pull_requests(workflow, main="", paths=None):
    """Whether a workflow file's `on:` names pull requests, and those into this branch when it names branches. paths: the files of one
    change, when the question is whether the workflow starts for it."""
    text = re.sub(r"(^|\s)#.*", "", workflow)
    block = re.search(r"""^["']?on["']?\s*:(.*(?:\n(?:[ \t-].*|))*)""", text, re.M)
    if not (block and re.search(r"\bpull_request(_target)?\b", block[1])):
        return False
    part = re.search(r"^([ \t]+)pull_request(?:_target)?\s*:(.*(?:\n(?:\1[ \t]+.*|\s*))*)", block[1], re.M)

    def named(word):
        found = part and re.search(rf"^[ \t]+{word}\s*:(.*(?:\n[ \t]*-.*)*)", part[2], re.M)
        rows = [re.sub(r"^\s*-\s+", "", one).strip(" \t\"'") for one in re.split(r"[\[\],\n]", found[1])] if found else None
        return rows and [one for one in rows if one]
    only, never = named("branches"), named("branches-ignore")
    fits = lambda names: any(fnmatchcase(main, name.lstrip("- ")) for name in names)
    if main and not ((only is None or fits(only)) and not (never and fits(never))):
        return False
    wanted, ignored = named("paths"), named("paths-ignore")
    if paths is None or wanted is None and ignored is None:
        return True

    def listed(path, patterns):  # the last one that fits decides, and one with ! takes a file off again
        return next((not p.startswith("!") for p in reversed(patterns) if reaches(p.lstrip("!"), path)), False)
    return any(listed(p, wanted) for p in paths) if wanted is not None else not all(listed(p, ignored) for p in paths)


class Host:
    def __init__(self, settings, owner, app, clock=time.monotonic):
        self.settings, self.owner, self.app, self.clock = settings, owner, app, clock
        self.writers = Writers(owner, settings.repo, clock)
        self.checks_known = self.rules_known = self.merging_known = None
        self.own_workflow = False  # whether the project's check is a workflow of its own that no rule names

    @property
    def path(self):
        return f"repos/{self.settings.repo}"

    # ---- reading
    def is_public(self):
        return self.owner.call("GET", self.path)["private"] is False

    def pull_requests(self):
        """{ticket key, or branch of the merge line: PullRequest}: the open one for its branch, else the latest that ended."""
        owner, name = self.settings.repo.split("/")
        got = self.owner.graphql(QUERY, {"owner": owner, "name": name})["repository"]
        mine = [node["number"] for node in got["open"]["nodes"] if node["headRefName"].startswith((BRANCH, LINE)) and not node["isCrossRepository"]]
        checks = {}
        for at in range(0, len(mine), AT_ONCE):
            asked = " ".join(f"p{n}: pullRequest(number: {n}) {{ number {CHECKS} }}" for n in mine[at:at + AT_ONCE])
            said = self.owner.graphql(f"query Checks($owner: String!, $name: String!) {{ repository(owner: $owner, name: $name) {{ {asked} }} }}", {"owner": owner, "name": name})
            checks |= {node["number"]: node for node in said["repository"].values() if node}
        found = {}
        for node in [*got["open"]["nodes"], *sorted(got["ended"]["nodes"], key=lambda n: -n["number"])]:
            key = node["headRefName"].removeprefix(BRANCH)
            ours = node["headRefName"].startswith(BRANCH) and KEY.fullmatch(key) or re.fullmatch(LINE + r"\d+", key)
            if node["isCrossRepository"] or not ours or key in found:
                continue
            its = checks[node["number"]]["commits"]["nodes"] if node["state"] == "OPEN" and node["number"] in checks else []
            found[key] = PullRequest(
                number=node["number"], state=node["state"], head=node["headRefOid"], base=node["baseRefName"],
                mergeable=node["mergeable"], checks=self.checks_of(its) if its else "", testing=testing(its[0]["commit"]) if its else None,
                tested=tested(its[0]["commit"]) if its else None, expected=expected(its[0]["commit"]) if its else (),
                opened=when(node["createdAt"]), ended=when(node["closedAt"]), url=node["url"])
        return found

    def checks_of(self, commits):
        said = [v for c in commits for v in verdicts(c["commit"])]
        if set(said) == {"expected"}:
            said = []  # nobody has begun anything
        if self.has_checks() and self.own_workflow and not any(
                suite["workflowRun"] and suite["conclusion"] == "SUCCESS" for c in commits for suite in c["commit"]["checkSuites"]["nodes"]):
            said = ["elsewhere" if v == "pass" else v for v in said]  # only another service said yes: a preview, or tests that run there
        for worst in ("fail", "waiting", "broken", "expected", "pass", "elsewhere", "skipped"):
            if worst in said:
                return worst
        return "" if self.has_checks() else "pass"

    def has_checks(self):
        """Whether GitHub checks this project's pull requests. Asked every ten minutes."""
        if self.checks_known and self.clock() - self.checks_known[1] < 600:
            return self.checks_known[0]
        rules = self.optional(f"{self.path}/rules/branches/{self.settings.main}") or []
        found = any(r["type"] == "required_status_checks" for r in rules)
        self.own_workflow = not found  # with a required check GitHub itself says which one counts
        for entry in self.optional(f"{self.path}/contents/.github/workflows", {"ref": self.settings.main}) or []:
            if found or not re.fullmatch(r"[\w.-]+\.ya?ml", entry["name"]):
                continue
            file = self.owner.call("GET", f"{self.path}/contents/.github/workflows/{entry['name']}",
                                   params={"ref": self.settings.main})
            found = runs_on_pull_requests(base64.b64decode(file["content"]).decode(errors="replace"), self.settings.main)
        self.checks_known = (found, self.clock())
        return found

    def starts_for(self, paths):
        """Whether a check should come for a change to these files. Asked only when none came. With a required check GitHub waits for
        it whatever the files are."""
        if self.has_checks() and not self.own_workflow:
            return True
        for entry in self.optional(f"{self.path}/contents/.github/workflows", {"ref": self.settings.main}) or []:
            if re.fullmatch(r"[\w.-]+\.ya?ml", entry["name"]):
                file = self.owner.call("GET", f"{self.path}/contents/.github/workflows/{entry['name']}", params={"ref": self.settings.main})
                if runs_on_pull_requests(base64.b64decode(file["content"]).decode(errors="replace"), self.settings.main, paths):
                    return True
        return False

    def unmet_rules(self):
        """What the rules of the main branch ask for that no program can give, in words. Asked once an hour."""
        if self.rules_known and self.clock() - self.rules_known[1] < 3600:
            return self.rules_known[0]
        found = []
        for rule in self.optional(f"{self.path}/rules/branches/{self.settings.main}") or []:
            many = (rule.get("parameters") or {}).get("required_approving_review_count") or 0
            if rule["type"] == "pull_request" and many:
                found.append(f"It asks for {many} approving review{'s' if many > 1 else ''} of a person before each merge. Take that off, or approve each pull request on GitHub.")
            elif rule["type"] == "required_signatures":
                found.append("It asks for signed commits, and agents do not sign.")
            elif rule["type"] == "merge_queue":
                found.append("It asks for GitHub's merge queue, which only a person can use for these pull requests.")
        self.rules_known = (found, self.clock())
        return found

    def merge_rules(self):
        """(the ways to merge that the project takes, the first one first, and all that its rules say, to see that they changed). Asked every ten minutes."""
        if self.merging_known and self.clock() - self.merging_known[1] < 600:
            return self.merging_known[0]
        repo, rules = self.owner.call("GET", self.path), self.optional(f"{self.path}/rules/branches/{self.settings.main}") or []
        no_merge_commits = {"required_linear_history", "merge_queue"} & {rule["type"] for rule in rules}
        ways = [way for way, field in WAYS.items() if repo.get(field, True) and not (way == "merge" and no_merge_commits)
                and all(way in ((rule.get("parameters") or {}).get("allowed_merge_methods") or WAYS) for rule in rules)]
        self.merging_known = ((ways, json.dumps([[repo.get(field, True) for field in WAYS.values()], rules], sort_keys=True)), self.clock())
        return self.merging_known[0]

    def blocked(self, number):
        """Whether GitHub would not merge this pull request by itself, as when somebody asked for a change in it or closed it. A group must not carry it past that."""
        pull = self.own(number)
        return pull["state"] != "open" or bool(pull.get("draft")) or pull.get("mergeable_state") in ("blocked", "draft")

    def optional(self, path, params=None):
        """What is at this path, or None when there is nothing."""
        try:
            return self.owner.call("GET", path, params=params)
        except Refused as e:
            if e.status not in (403, 404):
                raise
            return None

    def passing_checks(self, head):
        """(name, the end of its log) for each check of a commit that did its work and passed. Each log is a download, so
        only the first ones have theirs. It only saves a reviewer time, so GitHub not telling it holds up nothing."""
        found = {}
        with suppress(Refused, Offline):
            runs = self.owner.call("GET", f"{self.path}/commits/{head}/check-runs", params={"filter": "latest", "per_page": 100})
            for run in (r for r in runs["check_runs"] if (r["conclusion"] or "").upper() == "SUCCESS"):
                found[run["name"]] = self.log_of(run) if sum(map(len, found.values())) < LOG_CHARS else ""
        return list(found.items())

    def log_of(self, run):
        log = ""
        if (run.get("app") or {}).get("slug") == "github-actions":  # there a check's id is its job's
            log = self.optional(f"{self.path}/actions/jobs/{int(run['id'])}/logs") or ""
        output = run.get("output") or {}
        return self.tail(str(log or output.get("summary") or output.get("title") or "")) or "GitHub gave no log of it."

    def failed_on(self, commit):
        """The names of the checks that failed on this commit, or None when none ran there."""
        runs = self.owner.call("GET", f"{self.path}/commits/{commit}/check-runs", params={"filter": "latest", "per_page": 100})["check_runs"]
        done = [run for run in runs if run["status"] == "completed"]
        return {run["name"] for run in done if verdict((run["conclusion"] or "").upper()) == "fail"} if done else None

    def failing_checks(self, head):
        """(name, the end of its log) for each failing check of a commit."""
        if not re.fullmatch(r"[0-9a-f]{7,64}", head):
            raise ValueError("That is not a commit.")
        found = []
        runs = self.owner.call("GET", f"{self.path}/commits/{head}/check-runs", params={"filter": "latest", "per_page": 100})
        for run in runs["check_runs"]:
            if run["status"] == "completed" and (run["conclusion"] or "").upper() not in (*PASSED, "ACTION_REQUIRED"):
                found.append((run["name"], self.log_of(run)))
        for status in self.owner.call("GET", f"{self.path}/commits/{head}/status")["statuses"]:
            if status["state"] in ("failure", "error"):
                found.append((status["context"], status.get("description") or ""))
        return found

    def tail(self, log):
        plain = re.sub(r"\x1b\[[\d;]*[A-Za-z]|^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ", "", log, flags=re.M)
        plain = re.split(r"^Post job cleanup\.$", plain, maxsplit=1, flags=re.M)[0]  # GitHub's own work after the job's
        return brief.telling(plain.rstrip(), LOG_CHARS)

    def comments(self, number):
        """(who, text) from people with write access, oldest first. Nobody else's words leave here."""
        number = self.own(number)["number"]
        found = []
        for path, at in ((f"issues/{number}/comments", "created_at"), (f"pulls/{number}/comments", "created_at"),
                         (f"pulls/{number}/reviews", "submitted_at")):
            for c in self.owner.pages(f"{self.path}/{path}"):
                user = c["user"] or {}
                if c["body"] and user.get("type") == "User" and self.writers.can(user["login"]) is True:
                    found.append((c.get(at) or "", user["login"], c["body"]))
        return [(who, text) for _, who, text in sorted(found)]

    def own(self, number):
        """The pull request, when it is one of Pushboat's branches in this repository."""
        pull = self.owner.call("GET", f"{self.path}/pulls/{int(number)}")
        head = pull["head"]
        if not (head["repo"] and head["repo"]["full_name"].lower() == self.settings.repo.lower() and head["ref"].startswith((BRANCH, LINE))):
            raise Refused(403, f"#{int(number)} is not one of this repository's own branches")
        return pull

    # ---- writing
    def open_pull_request(self, key, title, body):
        """The number of this ticket's open pull request, opened or brought up to date."""
        branch = branch_of(key)
        head = f"{self.settings.repo.split('/')[0]}:{branch}"
        for pull in self.owner.call("GET", f"{self.path}/pulls", params={"head": head, "state": "open"}):
            if (pull["head"]["repo"] or {}).get("full_name", "").lower() == self.settings.repo.lower():
                self.update(pull["number"], title, body)
                return pull["number"]
        new = {"title": title, "body": body, "head": branch, "base": self.settings.main}
        return self.app.call("POST", f"{self.path}/pulls", new)["number"]

    def update(self, number, title, body):
        number = self.own(number)["number"]
        self.app.call("PATCH", f"{self.path}/pulls/{number}", {"title": title, "body": body})

    def comment(self, number, text):
        number = self.own(number)["number"]
        self.app.call("POST", f"{self.path}/issues/{number}/comments", {"body": text})

    def merge(self, number, head, whole=False):
        """Merges this exact head. ("merged", ""), ("already merged", "") or ("refused", why). whole: with a merge commit and in no other way, so that
        each commit in it is then in the main branch."""
        pull = self.own(number)
        if done := self.ended(pull, head):
            return done
        if (base := pull["base"]["ref"]) != self.settings.main:  # opened before the owner chose another branch
            return "refused", f"it goes into {base}, not {self.settings.main}"
        self.merging_known = None  # as they are now
        way = "merge" if whole else next(iter(self.merge_rules()[0]), "merge")
        try:
            self.app.call("PUT", f"{self.path}/pulls/{pull['number']}/merge",
                          {"sha": head, "merge_method": way})
        except Refused as e:
            return self.ended(self.own(number), head) or ("refused", str(e))
        return "merged", ""

    def close(self, number):
        """Closes this pull request, unless it merged or closed already."""
        pull = self.own(number)
        if pull["state"] == "open":
            self.app.call("PATCH", f"{self.path}/pulls/{pull['number']}", {"state": "closed"})

    def delete_branch(self, key):
        """Drops a ticket's branch on GitHub. One that is gone already is fine."""
        try:
            self.app.call("DELETE", f"{self.path}/git/refs/heads/{branch_of(key)}")
        except Refused as e:
            if e.status not in (404, 422):
                raise

    def drop(self, name):
        """Closes the open pull request of this branch and deletes the branch."""
        for pull in self.owner.call("GET", f"{self.path}/pulls", params={"head": f"{self.settings.repo.split('/')[0]}:{branch_of(name)}", "state": "open"}):
            self.close(pull["number"])
        self.delete_branch(name)

    def ended(self, pull, head):
        """What merging means for a pull request that is no longer open, or None."""
        if pull["merged"]:
            return ("already merged", "") if pull["head"]["sha"] == head else ("refused", "it was merged at another commit")
        return ("refused", "it is closed") if pull["state"] == "closed" else None

    # ---- a release the project builds itself
    def builds(self, count=3):
        """The release workflow's latest runs, for the page."""
        name = self.settings.release_workflow
        if not name:
            return []
        flows = self.owner.pages(f"{self.path}/actions/workflows", under="workflows")
        flow = next((f for f in flows if name in (f["name"], f["path"].split("/")[-1])), None)
        if not flow:
            return []
        runs = self.owner.call("GET", f"{self.path}/actions/workflows/{int(flow['id'])}/runs", params={"per_page": count})
        return [self.build(run) for run in runs["workflow_runs"]]

    def build(self, run):
        jobs = self.owner.pages(f"{self.path}/actions/runs/{int(run['id'])}/jobs", under="jobs")
        steps = []
        for job in jobs:
            for step in job.get("steps") or []:
                if re.match(r"(Set up job|Complete job|Post )", step["name"]):
                    continue
                kind = {"success": "yes", "failure": "no", "cancelled": "no", "timed_out": "no", "skipped": "off"}.get(
                    step["conclusion"], "run" if step["status"] == "in_progress" else "off")
                start, end = when(step.get("started_at")), when(step.get("completed_at"))
                steps.append({"t": f"{job['name']}: {step['name']}" if len(jobs) > 1 else step["name"], "k": kind,
                              "took": lasted(start, end), "note": "",
                              "do": {"rerun": str(run["id"])} if kind == "no" else None})
        failed = next((s["t"] for s in steps if s["k"] == "no"), "")
        if run["status"] != "completed":
            words = "Waiting for approval" if run["status"] == "waiting" else "Running"
        elif run["conclusion"] == "success":
            words = "Finished"
        else:
            words = f"Failed at {failed}" if failed else "Did not finish"
        started = when(run.get("run_started_at") or run["created_at"])
        return {"id": str(run["id"]), "name": run.get("display_title") or run["head_branch"], "when": f"{started.astimezone():%b} {started.astimezone().day}",
                "words": words, "url": run["html_url"], "steps": steps}

    def rerun(self, run_id):
        """Runs a failed run's failed jobs again, as the owner."""
        self.owner.call("POST", f"{self.path}/actions/runs/{int(run_id)}/rerun-failed-jobs")
