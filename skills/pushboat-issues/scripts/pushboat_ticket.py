"""The four parts of a ticket, and whether it is ready to be worked on. The same for every tracker."""
from __future__ import annotations

import re

PARTS = {"goal": "goal", "done when": "done", "where": "where", "how to check": "check"}
NAMES = "|".join(PARTS)
# `## Goal`, `**Done when**` or `Where:` on a line of its own
TITLE = re.compile(rf"^\s*(?:#{{1,6}}\s*(?:\*\*)?({NAMES})\s*:?(?:\*\*)?\s*:?[\s#]*|\*\*({NAMES})\s*:?\*\*\s*:?\s*|({NAMES})\s*:\s*)$", re.I)
# `Goal: what should be true`
LINE = re.compile(rf"^\s*(?:[-*]\s+)?(?:\*\*)?({NAMES})\s*(?:\*\*)?\s*:(?:\*\*)?\s*(\S.*)$", re.I)
HEADING = re.compile(r"^\s*#{1,6}\s")
BOLD = re.compile(r"^\s*(\*\*|__)[^*_]+(\*\*|__)\s*:?\s*$")
NO_ANSWER = "_No response_"  # what GitHub writes for a field of a form that was left empty
NOT_A_GOAL = re.compile(r"^\s*(#|blocked by\b|\W*expected size\b|```)", re.I)
MOST_LINES, MOST_FILES = 600, 25
FORM = (("goal", "Goal", "What should be true when this is done, in a sentence or two."),
        ("done", "Done when", "What someone can see or run to tell that it is done."),
        ("where", "Where", "The files, screens or pages it is about, if you know."),
        ("check", "How to check", "The command to run or the steps to take."))


# Code as GitHub draws it, its language apart from the words after it, which nobody sees
CODE = re.compile(r"^(?P<fence>(?P<mark>[`~])(?P=mark){2,})(?P<language>[ \t]*[\w+#.-]{0,20})[^`\n]*$"
                  r"(?P<code>.*?(?:^ {0,3}(?P=fence)(?P=mark)*[ \t]*$|\Z))", re.M | re.S)
IN_A_BLOCK = r"^[ \t]*(?:(?:>|[-*+]|\d{1,9}[.)])[ \t]*)*"  # a quote or a list
GAP = r"[ \t]*(?:\n[ \t>]*)?"
QUOTED = "|".join(rf"{a}(?:[^{no}\\\n]|\\.|\n(?![ \t]*\n))*{b}" for a, no, b in (('"', '"', '"'), ("'", "'", "'"), (r"\(", "()", r"\)")))
UNDRAWN = [(re.compile(r"<!--.*?(?:-->|\Z)|<\?.*?(?:\?>|\Z)|<![a-z\[].*?(?:>|\Z)", re.S | re.I), ""),
           # `[label]: address "title"`, over one line or a few
           (re.compile(rf"{IN_A_BLOCK}\[(?!\^)(?:[^\[\]\\]|\\.)+\]:{GAP}(?:<[^<>\n]*>|[^\0- ]+)(?:(?=\s){GAP}(?:{QUOTED}))?[ \t]*$", re.M | re.S), ""),
           (re.compile(rf"({IN_A_BLOCK}(?:```+|~~~+)[ \t]*[\w+#.-]{{0,20}})[^`\n]*$", re.M), r"\1")]
FOOTNOTE = re.compile(r"^[ \t>]*\[\^([^\]\s]+)\]:.*(?:\n(?![ \t>]*\[\^)[ \t]*\S.*|(?:\n[ \t]*)+\n[ \t]+\S.*)*", re.M)
INVISIBLE = re.compile("[\u200b\u2060-\u2064\ufeff\U000e0000-\U000e01ef]")
CALL = re.compile(rf"{CODE.pattern}|`[^`\n]*`|@(?!\u200b)", CODE.flags)  # code first: there GitHub calls nobody, and a command must stay as it is


def calls_nobody(text):
    """The text for GitHub, where "@types/node" calls a person of that name, and another name can start a bot. An agent never sees the mark (`seen`)."""
    return CALL.sub(lambda m: "@\u200b" if m[0] == "@" else m[0], text)


def seen(body):
    """What a person sees of it on the tracker's page. What GitHub does not draw never reaches an agent: nobody approved it.
    Some still does, such as the words that describe a picture, so a stranger's issue is worth a look at its raw text."""
    text, out, at = re.sub(r"\r\n?", "\n", body or ""), [], 0
    for m in CODE.finditer(text):
        before = text[at:m.start()]
        if not certain(before):
            break  # GitHub may read this line in another way, and then the ones after it too
        out += [without_undrawn(before), m["fence"], m["language"], m["code"]]
        at = m.end()
    return INVISIBLE.sub("", "".join([*out, without_undrawn(text[at:])]))


def certain(before):
    """Whether a line of ``` after this text opens code for GitHub, too: not in a list, in HTML or in a comment."""
    left = re.sub(r"<!--.*?-->", "", before, flags=re.S)
    return not (re.search(r"```|~~~", before) or re.search(r"<(?:pre|script|style|textarea|[!?])", left, re.I)
                or re.search(r"^[ \t]*<", re.split(r"\n[ \t]*\n", left)[-1], re.M))


def without_undrawn(text):
    for pattern, kept in UNDRAWN:
        text = pattern.sub(kept, text)
    named = {name.lower() for name in re.findall(r"\[\^([^\[\]\s]+)\](?!:)", text)}  # a footnote is drawn only when something names it
    return FOOTNOTE.sub(lambda m: m[0] if m[1].lower() in named else "", text)


def parts(body):
    """{"goal", "done", "where", "check", "rest"}, each a text. With no Goal part the first sentence of the rest is it."""
    found = {name: [] for name in (*PARTS.values(), "rest")}
    into, one_paragraph, fenced = "rest", False, False
    for line in seen(body).splitlines():
        fenced ^= line.lstrip().startswith("```")
        title = None if fenced else TITLE.match(line)
        inline = None if fenced or title else LINE.match(line)
        if title:
            into, one_paragraph = PARTS[next(filter(None, title.groups())).lower()], False
            continue
        if inline:
            into, one_paragraph = PARTS[inline[1].lower()], True
            line = inline[2]
        elif not fenced and (HEADING.match(line) or one_paragraph and not line.strip()):
            into, one_paragraph = "rest", False
        if line.strip() != NO_ANSWER:
            found[into].append(line)
    made = {name: re.sub(r"\n\s*\n\s*", "\n\n", "\n".join(lines)).strip() for name, lines in found.items()}
    made["goal"] = made["goal"] or first_sentence(made["rest"])
    return made


def headings(body):
    """The headings of an issue that have text of their own under them, in order: `## Goal`, `Where:`, or a line in bold."""
    found, fenced = [], False  # [heading, whether something is under it]
    for line in seen(body).splitlines():
        fenced ^= line.lstrip().startswith(("```", "~~~"))
        if not fenced and (HEADING.match(line) or BOLD.match(line) or TITLE.match(line)):
            found.append([line.strip().strip("#*_ ").rstrip(":").strip("*_ "), False])
        elif found and line.strip() not in ("", NO_ANSWER):
            found[-1][1] = True
    return [heading for heading, filled in found if heading and filled]


def first_sentence(text):
    paragraph = []
    for line in text.splitlines():
        if line.strip() and not NOT_A_GOAL.match(line):
            paragraph.append(line.strip())
        elif paragraph:
            break
    return re.split(r"(?<=[.!?])\s+", " ".join(paragraph))[0]


def stated_size(body):
    """(lines, files) from the first `Expected size` line, 0 for a number it does not give."""
    own = CODE.sub("", re.sub(r"^\s*>.*$", "", body or "", flags=re.M))  # what is quoted is the size of something else
    line = re.search(r"^\W*expected size\b(.*)$", own, re.I | re.M)

    def number(word):
        found = line and re.search(rf"(\d[\d,]*)\s*{word}s?\b", line[1], re.I)
        return int(found[1].replace(",", "")) if found else 0
    return number("line"), number("file")


def not_ready(ticket, settings) -> str:
    """Why this ticket may not start, in words for the page, or "". The belt reads `blockers` itself."""
    if ticket.distrust:
        return ticket.distrust
    held = sorted(ticket.labels & {label.lower() for label in settings.hold_labels})
    if held:
        return f"Carries the {held[0]} label"
    said = parts(ticket.body)
    if not said["goal"]:
        return "Has no goal line, so nobody could tell when it is done"
    if settings.strict and not said["done"]:
        return "Has no Done-when line"
    lines, files = stated_size(ticket.body)
    if lines > MOST_LINES or files > MOST_FILES:
        size = f"{lines} lines" if lines > MOST_LINES else f"{files} files"
        return f"Planned at {size}, so it needs to be split first"
    return ""


def ticket_form():
    """The four parts as a GitHub issue form and as a Linear template."""
    fields = "".join(f'  - type: textarea\n    id: {key}\n    attributes:\n      label: {label}\n      description: "{hint}"\n'
                     + ("    validations:\n      required: true\n" if key == "goal" else "") for key, label, hint in FORM)
    return {"github": f'name: Issue\ndescription: "A change an agent can take from start to merge."\nbody:\n{fields}',
            "linear": "".join(f"### {label}\n\n<!-- {hint} -->\n\n" for _, label, hint in FORM)}


def written(goal, done="", where="", check="", note=""):
    """A ticket's body in that form. A part with nothing in it is left out."""
    said = {"goal": goal, "done": done, "where": where, "check": check}
    blocks = [f"### {label}\n\n{said[key].strip()}" for key, label, _ in FORM if said[key].strip()]
    if note.strip():
        blocks.append(f"### Notes\n\n{note.strip()}")
    return "\n\n".join(blocks) + "\n"
