"""Claude Code's logs, counted. Two kinds: an agent's stream (one file for each run) and the chats under
~/.claude/projects. Only sizes and a chat's title are kept, never anything else that was written."""
from __future__ import annotations

import json
import os
import re
import time
from contextlib import suppress
from datetime import datetime
from pathlib import Path

from pushboat import lanes
from pushboat.history import SLOT
from pushboat.settings import LANES_NAME, home, startup_lanes
from pushboat.shapes import Tokens

PICTURE = 6000  # characters a picture is weighed as; its bytes in the log say nothing about what it costs
READERS = {"cat", "head", "tail", "sed", "grep", "rg", "find", "ls", "awk", "wc", "tree", "nl"}
FILE_TOOLS = {"Read", "Grep", "Glob", "LSP", "Edit", "Write", "NotebookEdit", "NotebookRead"}
WINDOWS = {"five_hour": "session", "seven_day": "weekly"}


def parsed(line):
    """The line as a dict, or None for a broken or half-written one."""
    try:
        found = json.loads(line)
    except ValueError:
        return None
    return found if isinstance(found, dict) else None


# ---- one conversation: how long it is, and what it is made of

def new_conversation():
    return {"size": 0, "out": 0, "made_of": {}, "added": {}, "calls": {}, "summarized": False, "start": 0, "last": ""}


def kind_of(name, args):
    """Which source a tool's result belongs to."""
    if name in FILE_TOOLS:
        return "files"
    if name not in ("Bash", "PowerShell", "BashOutput", "Monitor"):
        return "tools"
    command = str(args.get("command", "")) if isinstance(args, dict) else ""
    for part in re.split(r"&&|;|\n", command):
        words = part.split()
        if words[:1] == ["rtk"]:
            words = words[1:]
        if words and words[0] != "cd":
            git = words[0] == "git" and any(w in ("show", "diff", "log", "grep", "status") for w in words[1:4])
            return "files" if git or os.path.basename(words[0]) in READERS else "commands"
    return "commands"


def weight(content):
    if isinstance(content, str):
        return len(content)
    total = 0
    for block in content if isinstance(content, list) else ():
        if isinstance(block, dict):
            if block.get("type") == "image":
                total += PICTURE
            else:
                total += weight(block.get("text") or block.get("content") or "")
    return total


def add(conv, source, size):
    if size:
        conv["added"][source] = conv["added"].get(source, 0) + size


def note_calls(conv, message):
    content = message.get("content")
    for block in content if isinstance(content, list) else ():
        if block.get("type") == "tool_use":
            conv["calls"][block.get("id")] = kind_of(block.get("name", ""), block.get("input"))


def note_user(conv, line):
    """What a user line put into the conversation: tool results, the person's words, or the program's own."""
    content = (line.get("message") or {}).get("content")
    blocks = content if isinstance(content, list) else []
    results = [b for b in blocks if isinstance(b, dict) and b.get("type") == "tool_result"]
    for block in results:
        add(conv, conv["calls"].pop(block.get("tool_use_id"), "tools"), weight(block.get("content")))
    if results:
        return
    if line.get("isCompactSummary"):
        return add(conv, "wrote", weight(content))
    origin = (line.get("origin") or {}).get("kind")
    text = content if isinstance(content, str) else next((b.get("text", "") for b in blocks if b.get("type") == "text"), "")
    person = origin == "human" or not origin and not line.get("isMeta") and not text.startswith("<")
    add(conv, "you" if person else "added", weight(content))


def note_attachment(conv, line):
    """Only `rendered` reaches the model; the rest of an attachment is Claude Code's own bookkeeping."""
    attached = line.get("attachment") or {}
    rendered = line.get("rendered")
    typed = attached.get("commandMode") == "prompt" and (attached.get("origin") or {}).get("kind") == "human"
    add(conv, "you" if typed else "added", weight(rendered))


def split(total, parts):
    """`total` shared out in proportion to `parts`, as whole numbers that add up to it."""
    whole = sum(parts.values())
    if not total or not whole:
        return {}
    exact = {k: total * v / whole for k, v in parts.items()}
    out = {k: int(v) for k, v in exact.items()}
    for k in sorted(out, key=lambda k: out[k] - exact[k])[:total - sum(out.values())]:
        out[k] += 1
    return {k: v for k, v in out.items() if v}


def turn(conv, size, reread):
    """A new message read `size` tokens, `reread` of them again. Returns where those came from."""
    made = conv["made_of"]
    if conv["summarized"]:
        # after a summary the conversation is the starting instructions and what the agent wrote down
        kept = min(conv["start"], size)
        made = {"start": kept, "wrote": size - kept}
        sources = split(reread, made)
    elif not conv["size"]:
        made, conv["start"] = {"start": size}, size
        sources = split(reread, made)
    else:
        sources = split(reread, made or {"start": 1})
        grew = size - conv["size"]
        if grew > 0:
            wrote = min(conv["out"], grew)
            made["wrote"] = made.get("wrote", 0) + wrote
            for source, part in (split(grew - wrote, conv["added"]) or {"added": grew - wrote}).items():
                made[source] = made.get(source, 0) + part
        else:
            made = {k: v * size / conv["size"] for k, v in made.items()}
    conv.update(made_of=made, size=size, added={}, summarized=False)
    return sources


def usage_of(message):
    """[new input, re-read, written] of one assistant message."""
    u = message.get("usage") or {}
    return [(u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0),
            u.get("cache_read_input_tokens") or 0, u.get("output_tokens") or 0]


def bare(model):
    return str(model or "").split("[")[0]


# ---- an agent's stream

def read_run(lines) -> Tokens:
    """What one run used. Each message counts once. The written count on a message is a placeholder, so the final
    result line is trusted; a run that was cut off has none and keeps the messages' counts."""
    events = [e for line in lines if (e := parsed(line))]
    seen, result = {}, {}
    for e in events:
        if e.get("type") == "assistant" and e["message"].get("model") != "<synthetic>":
            seen.setdefault(e["message"].get("id"), (e.get("parent_tool_use_id"), e["message"]))
        elif e.get("type") == "result" and e.get("modelUsage"):
            result = e["modelUsage"]  # each result line counts the whole run so far
    out = Tokens(steps=len(seen))
    for _, message in seen.values():
        row = out.by_model.setdefault(bare(message.get("model")), [0, 0, 0])
        row[:] = [a + b for a, b in zip(row, usage_of(message))]
    totals = {}
    for model, u in result.items():
        row = totals.setdefault(bare(model), [0, 0, 0])
        row[0] += (u.get("inputTokens") or 0) + (u.get("cacheCreationInputTokens") or 0)
        row[1] += u.get("cacheReadInputTokens") or 0
        row[2] += u.get("outputTokens") or 0
    for model, row in totals.items():
        out.by_model[model] = [max(a, b) for a, b in zip(row, out.by_model.get(model, [0, 0, 0]))]
    out.fresh, out.reread, out.written = (sum(r[i] for r in out.by_model.values()) for i in range(3))
    stream_sources(events, out, len(seen))
    return out


def stream_sources(events, out, steps):
    """Where the run's re-reading came from, and the longest its conversation got."""
    convs = {}
    typical = out.written // steps if steps else 0  # a message's own count is a placeholder
    for e in events:
        kind = e.get("type")
        parent = e.get("parent_tool_use_id")
        conv = convs.setdefault(parent, new_conversation())
        if kind == "assistant" and e["message"].get("model") != "<synthetic>":
            message = e["message"]
            note_calls(conv, message)
            if message.get("id") != conv["last"]:
                fresh, reread, _ = usage_of(message)
                for source, part in turn(conv, fresh + reread, reread).items():
                    out.sources[source] = out.sources.get(source, 0) + part
                conv.update(last=message.get("id"), out=typical)
                if not parent:
                    out.peak = max(out.peak, fresh + reread)
        elif kind == "user":
            note_user(conv, e)
        elif kind == "system" and e.get("subtype") == "compact_boundary":
            conv.update(summarized=True, added={})


def read_ending(lines) -> dict:
    """What the stream says about the model's limits and how it ended.
    limits: [(kind, percent used, resets)], kind session or weekly. How far the week has gone is left out: only a run says it,
    so it is old as soon as the owner works anywhere else. A week that is used up counts, because Claude then refuses. reached: when a reached limit lifts, else None.
    failed: the result line says it is an error, which a reached limit does while its subtype still says success."""
    limits, reached, failed = {}, None, False
    for line in lines:
        e = parsed(line) or {}
        if e.get("type") == "result":
            failed = bool(e.get("is_error"))
        if e.get("type") != "rate_limit_event":
            continue
        info = e.get("rate_limit_info") or {}
        for name, window in (info.get("unifiedWindows") or {}).items():
            if WINDOWS.get(name) == "session" and window.get("utilization") is not None:
                limits[WINDOWS[name]] = (round(100 * window["utilization"], 1), window.get("resetsAt"))
        if info.get("status") == "rejected" and info.get("resetsAt"):
            reached = info["resetsAt"]
            if kind := WINDOWS.get(info.get("rateLimitType")):
                limits[kind] = (100, reached)
    return {"limits": [(k, *v) for k, v in limits.items()], "reached": reached, "failed": failed}


def add_run_tokens(history, at, who, tokens):
    """A run's tokens in the five-minute rows Usage reads. who: w writers, r reviewers, o other calls."""
    for model, (fresh, reread, written) in tokens.by_model.items():
        parts = split(reread, tokens.sources)
        history.add_tokens(at, who, model, "", fresh, 0 if parts else reread, written)
        for source, part in parts.items():
            history.add_tokens(at, who, model, source, 0, part, 0)


# ---- the chats

def slug(folder):
    """How Claude Code names a project's log folder."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(folder))


# lanes on another disk, whichever it was: the choice can change while the program runs
ON_A_DISK = re.compile(rf"-Volumes-.*-{LANES_NAME}-.*lane-\d+")


def projects_home():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


REMOTE = re.compile(r"([\w.-]+/[\w.-]+?)(?:\.git)?/*$")


def title_in(path):
    """A chat's title, read from its log."""
    title, named = "", False
    with suppress(OSError), open(path, "rb") as log:
        for raw in log:
            if b'-title"' in raw[:200] and (line := parsed(raw)):
                title, named = titled(line, title, named)
    return title


def titled(line, title, named):
    """A title that someone gave beats the one that was made up for the chat."""
    found, given = line.get("customTitle") or line.get("aiTitle"), line.get("type") == "custom-title"
    return (" ".join(str(found).split())[:120], given) if found and (given or not named) else (title, named)


class ChatReader:
    """Reads what is new in every chat log. How far it got is kept in the history's `logs` table. repo: the project. Each
    message counts for the folder it worked in. Of one that worked elsewhere the number of tokens is kept and how long its
    conversation was, and a chat with no message in the project has no title here. None: everything is the project's."""

    def __init__(self, history, root=None, days=31, skip=None, clock=time.time, repo=None):
        self.history, self.days, self.clock, self.repo = history, days, clock, repo
        self.root = Path(root or projects_home())
        # our own agents' logs are counted from their streams, not as chats
        self.skip = tuple(slug(f) for f in (skip if skip is not None else (startup_lanes(), home())))
        self.seen, self.place, self.folders = None, history and history.place, {}

    def files(self):
        """Every log written lately, oldest first, so a copied message counts where it was first."""
        cutoff = self.clock() - self.days * 86400
        found = []
        for folder, _, names in os.walk(self.root):
            project = os.path.relpath(folder, self.root).split(os.sep)[0]
            if self.skip and project.startswith(self.skip) or ON_A_DISK.match(project):
                continue
            for name in names:
                if name.endswith(".jsonl"):
                    path = os.path.join(folder, name)
                    try:
                        st = os.stat(path)
                    except OSError:
                        continue
                    if st.st_mtime >= cutoff:
                        found.append((getattr(st, "st_birthtime", st.st_mtime), path, st.st_size))
        return [(path, size) for _, path, size in sorted(found)]

    def ours(self, folder):
        """Whether this folder is in a copy of the project's repository, by the end of the address it came from: that is the
        same with each name that a person gave to GitHub's host. A working copy that is gone lay in the project, or it did not."""
        if self.repo is None:
            return True
        if folder not in self.folders:
            at = folder if os.path.isabs(folder) else os.sep
            while not os.path.isdir(at):
                at = os.path.dirname(at)
            said = ""
            with suppress(lanes.LaneError):
                said = lanes.run_git(["-C", at, "config", "--get", "remote.origin.url"]).stdout
            found = REMOTE.search(said.strip())
            self.folders[folder] = bool(found and found[1].lower() == self.repo.lower())
        return self.folders[folder]

    def read(self):
        """Returns how many messages were new."""
        self.folders = {}  # asked anew each time: a disk can be back, and git can have failed for a moment
        known = {r["path"]: r for r in self.history.all("SELECT * FROM logs")}
        if self.seen is None:
            self.seen = {r["id"] for r in self.history.all("SELECT id FROM seen")}
        count = 0
        for path, size in self.files():
            row = known.get(path)
            if row and row["size"] == size:
                continue
            try:
                count += self.read_file(path, size, row)
            except OSError:
                continue
        return count

    def read_file(self, path, size, row):
        parts = Path(path).relative_to(self.root).parts
        main = "subagents" not in parts
        chat = Path(path).stem if main else parts[parts.index("subagents") - 1]
        state = json.loads(row["state"]) if row else {"convs": {}, "named": False, "in": ""}
        offset = row["size"] if row and row["size"] <= size else 0
        new = Batch()
        with open(path, "rb") as log:
            log.seek(offset)
            for raw in log:
                if not raw.endswith(b"\n"):
                    break  # still being written: read it next time
                offset += len(raw)
                self.read_line(raw, state, main, new)
        self.store(path, offset, chat, state, new, self.root / parts[0] / f"{chat}.jsonl")
        self.seen.update(new.ids)
        return len(new.ids)

    def read_line(self, raw, state, main, new):
        # most of a log is bookkeeping, some of it very large: leave it unparsed
        if raw.startswith((b'{"type":"api-request', b'{"type":"data-flow', b'{"type":"queue-operation')):
            return
        line = parsed(raw)
        if not line:
            return
        kind = line.get("type")
        if kind in ("custom-title", "ai-title"):
            if main:
                new.title, state["named"] = titled(line, new.title, state["named"])
            return
        if kind not in ("assistant", "user", "attachment", "system"):
            return
        if isinstance(line.get("cwd"), str):
            state["in"] = line["cwd"]
        side = bool(line.get("isSidechain"))
        conv = state["convs"].setdefault(line.get("agentId") or "side" if side else "", new_conversation())
        if kind == "user":
            note_user(conv, line)
        elif kind == "attachment":
            note_attachment(conv, line)
        elif kind == "system":
            if line.get("subtype") == "compact_boundary":
                conv.update(summarized=True, added={})
        else:
            self.read_message(line, conv, main and not side, new, state["in"])

    def read_message(self, line, conv, talk, new, folder):
        """`talk` marks the chat's own conversation, whose sizes are kept."""
        message = line.get("message") or {}
        mid = message.get("id")
        if not mid or message.get("model") == "<synthetic>":
            return
        note_calls(conv, message)
        if mid == conv["last"]:
            return  # one message is written as several lines
        fresh, reread, written = usage_of(message)
        if not fresh + reread + written:
            return  # some copies of a message carry empty counts
        summarized = conv["summarized"]
        sources = turn(conv, fresh + reread, reread)
        conv.update(last=mid, out=written)
        if talk:
            if summarized:
                new.cuts.append(len(new.sizes))
            new.sizes.append(round((fresh + reread) / 1000))
            new.peak = max(new.peak, fresh + reread)
        try:
            at = datetime.fromisoformat(line["timestamp"]).timestamp()
        except (KeyError, ValueError):
            return
        if mid not in self.seen and mid not in new.ids:
            new.count(mid, at, bare(message.get("model")), [fresh, reread, written], sources, self.ours(folder))

    def store(self, path, offset, chat, state, new, own_log):
        """One transaction, so a read that is cut off is simply read again."""
        history = self.history
        old = history.one("SELECT * FROM chats WHERE id = ?", chat) or {}
        in_project = new.slots or history.one("SELECT 1 AS n FROM slots WHERE chat = ? LIMIT 1", chat)
        title = (new.title or old.get("title") or title_in(own_log)) if in_project else ""
        with history.lock, history.db as db:
            if history.place != self.place:
                raise RuntimeError("another project was chosen while the chats were read")
            for (at, who, model, source), row in new.tokens.items():
                db.execute("INSERT INTO tokens VALUES (?,?,?,?,?,?,?) ON CONFLICT DO UPDATE SET fresh = fresh + "
                           "excluded.fresh, reread = reread + excluded.reread, written = written + excluded.written",
                           (at, who, model, source, *row))
            for at, row in new.slots.items():
                db.execute("INSERT INTO slots VALUES (?,?,?,?,?) ON CONFLICT DO UPDATE SET fresh = fresh + excluded.fresh, "
                           "reread = reread + excluded.reread, written = written + excluded.written", (chat, at, *row))
            db.executemany("INSERT OR IGNORE INTO seen VALUES (?)", [(i,) for i in new.ids])
            if new.ids or old and (new.sizes or new.title):  # copies alone make no chat
                db.execute("INSERT OR REPLACE INTO chats VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", new.chat_row(chat, title, old))
            db.execute("INSERT OR REPLACE INTO logs VALUES (?,?,?)", (path, offset, json.dumps(state)))


class Batch:
    """What one reading of one file found. `slots`, `models` and `sources` are of the messages that worked in the project."""

    def __init__(self):
        self.tokens, self.slots, self.models, self.sources = {}, {}, {}, {}
        self.ids, self.sizes, self.cuts = set(), [], []
        self.peak, self.start, self.end, self.title = 0, None, None, ""

    def count(self, mid, at, model, row, sources, ours):
        self.ids.add(mid)
        slot = int(at // SLOT * SLOT)
        fresh, reread, written = row

        def put(where, key, values):
            where[key] = [a + b for a, b in zip(where.get(key, (0, 0, 0)), values)]
        if not ours:
            return put(self.tokens, (slot, "x", "", ""), row)
        self.start, self.end = min(at, self.start or at), max(at, self.end or at)
        put(self.slots, slot, row)
        put(self.models, model, row)
        put(self.tokens, (slot, "c", model, ""), [fresh, 0 if sources else reread, written])
        for source, part in sources.items():
            put(self.tokens, (slot, "c", model, source), [0, part, 0])
            self.sources[source] = self.sources.get(source, 0) + part

    def chat_row(self, chat, title, old):
        models, sources = json.loads(old.get("models") or "{}"), json.loads(old.get("sources") or "{}")
        for model, row in self.models.items():
            models[model] = [a + b for a, b in zip(models.get(model, (0, 0, 0)), row)]
        for source, part in self.sources.items():
            sources[source] = sources.get(source, 0) + part
        sizes, cuts = json.loads(old.get("sizes") or "[]"), json.loads(old.get("cuts") or "[]")
        cuts += [len(sizes) + c for c in self.cuts]
        totals = [sum(r[i] for r in models.values()) for i in range(3)]
        starts = [t for t in (old.get("start"), self.start) if t]
        ends = [t for t in (old.get("end"), self.end) if t]
        return (chat, title, min(starts, default=None), max(ends, default=None), *totals,
                max(old.get("peak") or 0, self.peak), json.dumps(models), json.dumps(sources),
                json.dumps(sizes + self.sizes), json.dumps(cuts))
