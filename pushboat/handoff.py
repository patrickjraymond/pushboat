#!/usr/bin/env python3
"""PostToolUse hook that has a writer end itself, with a note for its replacement, before its conversation grows too big.

Usage: handoff.py <lane folder> <transcript.jsonl> <tokens>, with Claude Code's hook input on stdin.

The first time the conversation reaches the limit it tells the agent, once, to commit what is safe, write HANDOFF.md
and end. A .handoff file beside the transcript records that it was told. The note is never committed."""
import json
import sys
from pathlib import Path

NOTE = "HANDOFF.md"


def loaded(lines):
    """How much the model was last given: new input, what was cached and what was read again."""
    size = 0
    for line in lines:
        try:
            event = json.loads(line)
            if event.get("type") != "assistant" or event.get("parent_tool_use_id"):
                continue
            used = event["message"]["usage"]
            size = sum(used.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")) or size
        except (ValueError, KeyError, TypeError, AttributeError):
            continue  # a half-written last line, or a line of another kind
    return size


def message(folder, now, limit):
    return (f"Handoff: your conversation is {now:,} tokens, past the limit of {limit:,}. Finish no more of the issue: end "
            f"now, between steps. First commit what is safe, then write {folder / NOTE} with the files and line numbers that "
            "matter, the plan, what is done and what is left. Never commit it. Then end with your report. A fresh agent "
            "starts from your commits and that note.")


def main(argv):
    folder, transcript, limit = Path(argv[1]), Path(argv[2]), int(argv[3])
    told = transcript.with_suffix(".handoff")
    if told.exists():
        return 0
    with open(transcript, encoding="utf-8", errors="replace") as lines:
        now = loaded(lines)
    if now >= limit:
        told.write_text(f"{now}\n")
        said = {"hookEventName": "PostToolUse", "additionalContext": message(folder, now, limit)}
        print(json.dumps({"hookSpecificOutput": said}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
