"""Pushboat runs coding agents on your Mac and takes tickets from Ready to merged."""

NAME = "Pushboat"
COMMAND = "pushboat"
VERSION = "0.3.0"
BUILD = "$Format:%H$"  # the commit, which `git archive` puts here, in full: git makes a short one longer as a repository grows, and the archive with it
BUILD = "" if BUILD.startswith("$") else BUILD[:7]
# The GitHub account the public repository and the Homebrew tap live under. The background job is named after it, so a
# change would leave an installed job behind.
ACCOUNT = "patrickjraymond"

JOB = f"io.github.{ACCOUNT.lower()}.{COMMAND}"
BRANCH = f"{COMMAND}/"
LINE = f"{COMMAND}-line/"  # the branches on which changes are tested together before they merge
RULES = f".{COMMAND}"
