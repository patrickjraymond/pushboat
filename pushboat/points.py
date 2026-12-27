"""What is still open about an issue: one list, from the step that finds a thing out to the one that settles it. Each later step
is told what is open, so nobody has to carry a finding over. No files, no clock and no git here.

A point is a plain dict in lanes.json, and only this file makes one or changes one:

n        its number in this issue, given once
kind     part: a part of the issue that is not built. look: built, and nobody looked at it or tried it. wrong: a fault.
         yes: something that needs the yes of the owner
by       writer, review or check
says     one sentence
blocks   of a fault: it stops the merge
before   of a fault: it was there before this change
proof    of a fault: severity, file, line, command, output, and files, the reviewer's own that show it
word     what the last writer says about it: "", or one of STATES with the reason. Only a claim while a review follows
seen     why the last review left it open. The owner reads it too, because it says what is true now
closed   "" while it is open, else one of WAYS and what belongs to it. Nothing else takes a point off the list"""
from __future__ import annotations

KINDS = ("part", "look", "wrong", "yes")
WAYS = ("fixed", "not so", "owner", "filed", "told")
SETTLES = WAYS[:2]
# What a writer or a reviewer can say of one. fixed: built or repaired, as far as the code and every run that is possible here show.
# open: it is still so. not so: it never was a fault, or the issue does not ask for it
STATES = ("fixed", "open", "not so")
MOST = 800  # letters of what an agent says of one


def plain(said, most=200):
    """An agent's words on one line, short enough for a list and never cut in the middle of a word."""
    said = " ".join(str(said).split())
    if len(said) > most:
        said = said[:most].rsplit(" ", 1)[0].rstrip(" .,;:") + "…"
    return said.rstrip(" .")


REVIEW = " (the last review: "


def now(one, most=MOST):
    """What it says, for a part why the last writer left it, and behind that what the last review saw of it."""
    why = one["word"].removeprefix("open, ") if one["kind"] == "part" and one["word"].startswith("open, ") else ""
    return (plain(one["says"], most) + (f", {plain(why, most)}" if why and why.lower() not in one["says"].lower() else "")
            + (f"{REVIEW}{plain(one['seen'], most)})" if one["seen"] else ""))


def still(points, *kinds):
    """Those that are open, of these kinds or of all."""
    return [one for one in points if not one["closed"] and (not kinds or one["kind"] in kinds)]


def strictest(said):
    """Of all that an agent said of one point, each as (state, why): what leaves it open comes first, and then what has a reason."""
    return min(said, key=lambda one: (("open", "not so", "fixed").index(one[0]), not one[1]))


def next_number(points):
    return max((one["n"] for one in points), default=0) + 1


def add(points, kind, by, says, blocks=False, before=False, **proof):
    """The point for this: a new one, or the one that is open already or that the owner settled. A fault that is open keeps its
    number and gets the newer proof."""
    says = plain(says, MOST)
    same = lambda kind, says, proof: (kind, says.lower(), proof.get("file"), proof.get("line"))
    for one in points:
        if one["closed"] in ("", "owner") and same(one["kind"], one["says"], one["proof"]) == same(kind, says, proof):
            if not one["closed"] and blocks >= one["blocks"]:
                one.update(blocks=blocks, before=before, proof=proof)
            return one
    points.append({"n": next_number(points), "kind": kind, "by": by, "says": says, "blocks": blocks, "before": before, "proof": proof, "word": "", "seen": "", "closed": ""})
    return points[-1]


def close(one, way, what=""):
    if way not in WAYS:
        raise ValueError(f"no point is settled by “{way}”")
    one["closed"] = f"{way}: {what}" if what else way


# ---- the writer
def for_writer(points):
    """What a writer is told of: all that is open, but no small fault that was there before the change."""
    return [one for one in still(points) if one["blocks"] or not one["before"]]


def words(points, said):
    """said: {number: (state, why)} of the writer that ended. It is the last one, so what it leaves out has no word any more, but for the word of an earlier one that it is open."""
    for one in still(points):
        if one["n"] in said or not one["word"].startswith("open"):
            one["word"] = plain(", ".join(filter(None, said.get(one["n"], ()))), MOST)


def left(points, kind, says):
    """What a writer itself names as not built, or as something that nobody looked at."""
    one = add(points, kind, "writer", says)
    one["word"] = one["word"] if one["closed"] or one["word"].startswith("open") else "open"


def unbuilt(points):
    """The parts that the last writer does not call built."""
    return [one for one in still(points, "part") if not one["word"].startswith(SETTLES)]


def back(points):
    """What a writer can be sent for: an open fault that stops the merge, and an open part. Not a part that the last writer itself left open: the owner decides about that."""
    return [one for one in still(points) if one["blocks"] or one["kind"] == "part" and not one["word"].startswith("open")]


def denied(points):
    """Whether the writer says `not so`, with a reason, of all that sent the change back. The check is no opinion."""
    those = back(points)
    return bool(those) and all(one["by"] != "check" and one["word"].startswith("not so, ") for one in those)


def believe(points, by_hand=False):
    """No review follows, so the word of the writer counts. What the check found is for the check to settle, and a yes is for the owner.
    by_hand: somebody merged the change before a review looked. Then a fault is gone only when it is small and the writer repaired it."""
    for one in still(points):
        way = next((way for way in SETTLES if one["word"].startswith(way)), "")
        doubted = by_hand and one["kind"] == "wrong" and (one["blocks"] or way == "not so")
        if way and one["by"] != "check" and one["kind"] != "yes" and not doubted:
            close(one, way, one["word"][len(way):].strip(" ,"))


# ---- the reviewer
def for_review(points):
    """What a reviewer answers for: all that is open but what the check found."""
    return [one for one in still(points) if one["by"] != "check"]


def answered(points, said):
    """said: {number: (state, why)} of a review. Of what stays open, a writer's word that it is settled was wrong, so that goes. Why a writer called it no fault stays to be read."""
    for one in for_review(points):
        state, why = said.get(one["n"], ("", ""))
        if state in SETTLES:
            close(one, state, why)
        elif state:
            word = one["word"]
            one.update(word=word if word.startswith("open") else "", seen=why + (f". A writer had said: {word}" if word.startswith("not so, ") else "") if why else one["seen"])


def blocking(points):
    return [one for one in for_review(points) if one["blocks"]]


# ---- the check
def failed(points, says, output):
    """The check failed. It has one point for that, which says how it failed last."""
    for one in still(points, "wrong"):
        if one["by"] == "check":
            one.update(says=plain(says, MOST), proof={"output": output}, word="")
            return one
    return add(points, "wrong", "check", says, blocks=True, output=output)


def passed(points, tested):
    """The check passed. tested: whether it ran something. Without that, what it did not test stays open."""
    for one in still(points):
        if one["by"] == "check" and (tested or one["kind"] == "wrong"):
            close(one, "fixed")


# ---- the owner and the merge
def agreed(points):
    """The owner said yes to the change as it is."""
    for one in still(points, "part", "yes"):
        close(one, "owner")


def merged(points):
    """The change is in. What nobody settled, the owner did by merging it as it is, and a look that nobody made is told."""
    for one in still(points):
        close(one, "told" if one["kind"] == "look" else "owner")


def settled(points, *kinds):
    """What the owner decided. No agent names it again, and nobody is asked again."""
    return [one for one in points if one["closed"] == "owner" and one["kind"] in kinds]


# ---- reading a record
FIELDS = {"n": int, "kind": str, "by": str, "says": str, "blocks": bool, "before": bool, "proof": dict, "word": str, "seen": str, "closed": str}
PROOF = {"severity": str, "file": str, "line": int, "command": str, "output": str, "files": list}


def fitted(box, fields):
    """Each of the fields, empty where the box has none of that form."""
    return {name: box[name] if type(box.get(name)) is form else form() for name, form in fields.items()}


def sound(found):
    """(the points of a saved list, one line for each entry that nobody can read any more), so that one broken entry stops nothing."""
    points, twice, lost = [], [], [] if isinstance(found, list) else ["its open points could not be read"]
    for box in found if isinstance(found, list) else ():
        one = fitted(box if isinstance(box, dict) else {}, FIELDS)
        if one["n"] < 1 or one["kind"] not in KINDS or not one["says"].strip():
            lost.append(f"an open point could not be read: {plain(box)}")
            continue
        if one["proof"]:
            one["proof"] = fitted(one["proof"], PROOF)
            one["proof"]["files"] = [file for file in one["proof"]["files"] if isinstance(file, (list, tuple)) and [type(said) for said in file] == [str, str]]
        one["by"] = one["by"] if one["by"] in ("writer", "check") else "review"
        one["closed"] = one["closed"] if one["closed"].startswith(WAYS) else ""
        twice += [one] if one["n"] in [other["n"] for other in points] else []
        points.append(one)
    for one in twice:
        one["n"] = next_number(points)
    return points, lost


def of_old(rec, of_the_check=()):
    """The notes that a record had before there was a list, as points."""
    points, notes = [], lambda name, form=str: [one for one in rec[name] if isinstance(one, form)] if isinstance(rec.get(name), list) else []
    for said in notes("let_go"):
        close(add(points, "part", "writer", said), "owner")
    for name, kind in (("not_done", "part"), ("not_checked", "look")):
        for said in notes(name):
            left(points, kind, said)
    for name, kind, by in (("noted", "look", "check"), ("needs", "yes", "review")):
        for said in notes(name):
            if name != "noted" or said in of_the_check:
                add(points, kind, by, said)
    if rec.get("merge_ok") and rec["merge_ok"] == rec.get("reviewed"):  # the owner said yes just before
        agreed(points)
    if rec.get("blocked_for"):
        add(points, "wrong", "review", "the last review blocked the change", blocks=True, output=rec["blocked_for"])
    for one in notes("faults", dict):
        add(points, "wrong", "review", one.get("title") or "a fault without a title", before=bool(one.get("before")), **{name: one.get(name, "") for name in ("severity", "file", "line", "command", "output")})
    return points
