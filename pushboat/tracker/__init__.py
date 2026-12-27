"""Where tickets live. GitHub Issues and Linear answer the same calls."""
from __future__ import annotations

import re

from pushboat.shapes import KEY


def open_tracker(settings, github):
    """The tracker the settings name. `github` is the owner's way to GitHub."""
    from pushboat.tracker.github_issues import GitHubIssues
    from pushboat.tracker.linear import Linear
    return Linear(settings) if settings.tracker == "linear" else GitHubIssues(settings, github)


def checked(key):
    """A key that may reach a path or a query. Anything else stops here."""
    if not KEY.fullmatch(str(key)):
        raise ValueError("That is not an issue's key.")
    return str(key)


def same(one, other):
    """Two bodies that say the same: a tracker may rewrite bullets and line ends."""
    return re.sub(r"\W+", "", one) == re.sub(r"\W+", "", other)
