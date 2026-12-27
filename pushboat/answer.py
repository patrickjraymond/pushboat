#!/usr/bin/env python3
"""Stop hook that has an agent complete its answer before it ends: what the program would not be able to read costs a whole new run.

Usage: answer.py <transcript.jsonl> <lane folder>, with Claude Code's hook input on stdin. What the answer needs is in the .asks file beside the
transcript. It sends the agent back two times at most, which it counts in the .asked file, and then lets it end."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pushboat import brief  # noqa: E402
from pushboat.handoff import NOTE  # noqa: E402

MOST = 2


def last_words(lines):
    """The text of the last message that the agent itself wrote."""
    for line in reversed(lines):
        try:
            event = json.loads(line)
            if event.get("type") == "assistant" and not event.get("parent_tool_use_id"):
                if text := "".join(part.get("text", "") for part in event["message"]["content"] if part.get("type") == "text"):
                    return text
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return ""


def main(argv):
    transcript, call = Path(argv[1]), json.load(sys.stdin)
    box = json.loads(transcript.with_suffix(".asks").read_text(encoding="utf-8"))
    asked = transcript.with_suffix(".asked")
    times = int(asked.read_text() or 0) if asked.exists() else 0
    if times >= MOST or box["role"] == "write" and Path(argv[2], NOTE).exists():
        return 0
    text = call.get("last_assistant_message") or last_words(transcript.read_text(encoding="utf-8", errors="replace").splitlines())
    asks = brief.Asks(**{name: tuple(value) if isinstance(value, list) else value for name, value in box["asks"].items()} | {"folder": argv[2]})
    if why := brief.lacks(box["role"], text, box["rule"], asks, box["repair"]):
        asked.write_text(str(times + 1))
        print(f"Your answer is not complete: {why}. Give the whole answer again, in the form of your instructions, with that in it.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Exception:  # an agent is never kept from ending by this
        sys.exit(0)
