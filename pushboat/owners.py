"""GitHub's CODEOWNERS file, read as the owner's own list of files that ask before a merge."""
from __future__ import annotations

import re

PLACES = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")  # GitHub takes the first one that is there


def lines(text):
    """[(pattern, whether it names an owner)], or nothing when no file has one. A line for every file is left out: it says who
    reviews, not what is important."""
    found = []
    for line in (text or "").splitlines():
        pattern, *owners = re.split(r"(?<!\\)\s+", re.sub(r"(?:^|\s)#.*", "", line).strip())
        if pattern.strip("/*") and pattern != "*.*":
            found.append((pattern.replace("\\ ", " "), bool(owners)))
    return tuple(found) if any(has for _, has in found) else ()


def owned(path, listed):
    """Whether the file has an owner. The last line that matches decides, and one without a name takes the owner away."""
    return next((has for pattern, has in reversed(listed) if re.fullmatch(shape(pattern), path, re.I)), False)


def shape(pattern):
    """GitHub's form as a regular expression: a pattern with a slash inside starts at the top, any other one matches in every
    folder, and a folder stands for all that is in it."""
    body = pattern.strip("/")
    out = "" if pattern.startswith("/") or "/" in body else "(?:.*/)?"
    for part in re.split(r"(\*\*/|\*\*|\*|\?)", body):
        out += {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}.get(part, re.escape(part))
    return out + ("/.*" if pattern.endswith("/") else "" if body.endswith("/*") else "(?:/.*)?")
