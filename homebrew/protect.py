"""Sets the rules that keep a repository's main branch and its releases as they were published:
`python3 homebrew/protect.py patrickjraymond/pushboat`, and the same for the Homebrew tap. It can be run again.

Nobody can overwrite or delete the main branch, and nobody can move or delete a release tag. Only an admin of the
repository can make one. These rules are free for public repositories. It asks GitHub as you, through `gh`."""
import json
import subprocess
import sys

ADMIN = [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}]
KEPT = [{"type": "deletion"}, {"type": "non_fast_forward"}]
RULES = (
    {"name": "The main branch stays", "target": "branch", "enforcement": "active", "bypass_actors": [],
     "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH", "refs/heads/main"], "exclude": []}}, "rules": KEPT},
    {"name": "A release stays", "target": "tag", "enforcement": "active", "bypass_actors": [],
     "conditions": {"ref_name": {"include": ["refs/tags/v*"], "exclude": []}}, "rules": [*KEPT, {"type": "update"}]},
    {"name": "Only an admin makes a release tag", "target": "tag", "enforcement": "active", "bypass_actors": ADMIN,
     "conditions": {"ref_name": {"include": ["refs/tags/v*"], "exclude": []}}, "rules": [{"type": "creation"}]},
)


def ask(method, path, body=None):
    given = ["--input", "-"] if body else []
    done = subprocess.run(["gh", "api", "-X", method, path, *given], input=json.dumps(body) if body else None,
                          capture_output=True, text=True, check=False)
    if done.returncode:
        sys.exit(f"GitHub said no: {done.stderr.strip() or done.stdout.strip()}")
    return json.loads(done.stdout) if done.stdout.strip() else None


def protect(repo, asked=ask):
    """Makes each rule, or puts it back as it is here."""
    there = {rule["name"]: rule["id"] for rule in asked("GET", f"repos/{repo}/rulesets")}
    for rule in RULES:
        if rule["name"] in there:
            asked("PUT", f"repos/{repo}/rulesets/{there[rule['name']]}", rule)
        else:
            asked("POST", f"repos/{repo}/rulesets", rule)
    return [rule["name"] for rule in RULES]


if __name__ == "__main__":
    print("\n".join(protect(sys.argv[1])))
