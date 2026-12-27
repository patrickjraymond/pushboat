"""Asks Linear itself whether it understands every question and every change that Pushboat sends: python3 tests/ask_linear.py

It needs the internet and sends no key. Linear reads the words first and the key second, so a good question is turned away
for the key and a bad one for its words, and nothing can change. The other tests use a made-up Linear, which cannot know what
the real one accepts. Run this after a change to a question, and before a release."""
import json
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pushboat import setup  # noqa: E402
from pushboat.tracker import linear  # noqa: E402

INPUT = {"UPDATE": {"stateId": "x"}, "COMMENT": {"issueId": "x", "body": "x"}, "CREATE": {"teamId": "x", "title": "x"},
         "BLOCKS": {"issueId": "x", "relatedIssueId": "y", "type": "blocks"}, "NEW_LABEL": {"teamId": "x", "name": "x"},
         "NEW_STATE": {"teamId": "x", "name": "x", "type": "unstarted", "color": "#fff"}}


def questions():
    found = {**vars(linear), "TEAMS": setup.TEAMS}
    return {n: v.replace("FIELDS", linear.FIELDS + linear.RELEASE_FIELD) for n, v in found.items()
            if isinstance(v, str) and v.lstrip().startswith(("query", "mutation"))}


def ask(name, words):
    values = {v: INPUT[name] if v == "input" else "x" for v in re.findall(r"\$(\w+)\s*:", words) if v != "after"}
    request = urllib.request.Request(linear.URL, json.dumps({"query": words, "variables": values}).encode(),
                                     {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "pushboat"})
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            text = reply.read()
    except urllib.error.HTTPError as e:
        text = e.read()
    errors = json.loads(text).get("errors") or [{"message": "Linear answered without a key"}]
    good = {(e.get("extensions") or {}).get("code") for e in errors} == {"AUTHENTICATION_ERROR"}
    return name, "" if good else errors[0]["message"]


if __name__ == "__main__":
    asked = questions()
    with ThreadPoolExecutor(4) as pool:
        wrong = [(n, said) for n, said in pool.map(ask, asked, asked.values()) if said]
    for name, said in wrong:
        print(f"{name}: {said}")
    print(f"{len(asked) - len(wrong)} of {len(asked)} understood")
    sys.exit(bool(wrong))
