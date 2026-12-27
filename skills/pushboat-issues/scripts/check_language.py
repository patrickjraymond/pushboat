#!/usr/bin/env python3
"""Finds text that does not agree with the rules of ASD-STE100, Simplified Technical English.

  python3 check_language.py list.md      shows each sentence that has a fault, and the rule
  python3 check_language.py -            does the same for text from standard input

This program finds long sentences, the passive voice, -ing verbs, contractions, two instructions in one sentence, words
such as "should", and some usual words that have a better word. The numbers are the rule numbers of issue 9.

The dictionary of ASD-STE100 is not in this file, because its owner does not permit copies. Thus a text without a fault here
can have words that the dictionary does not approve.

The program counts code, a link and text in quotation marks as one word. It does not examine their contents.
The command exits with 0 when there is no fault, and with 1 when there is a fault."""
from __future__ import annotations

import re
import sys
from pathlib import Path

STEP, OTHER, PARAGRAPH = 20, 25, 6  # the most words in an instruction and in any other sentence, the most sentences together
CODE, QUOTE = "Xcode", "Xquote"  # what stands for them while a sentence is examined

# Words that a writer uses often and that have a more exact word in technical English. This is Pushboat's own list.
BETTER = {
    "make sure, or examine": "check checks checked checking verify verifies verified ensure ensures ensured confirm confirms",
    "must": "should shall ought", "can": "may might could able", "must, or write that it is necessary": "need needs needed",
    "select": "choose chooses chose chosen pick picks picked", "make": "create creates created generate generates generated",
    "start": "begin begins began launch launches launched", "stop, or complete": "finish finishes finished end ends ended",
    "show": "display displays displayed appear appears appeared", "give": "provide provides provided",
    "let": "allow allows allowed enable enables enabled", "do": "perform performs performed execute executes executed",
    "use": "utilize utilizes utilized leverage leverages", "get": "obtain obtains obtained retrieve retrieves",
    "find": "discover discovers detect detects", "tell, or show": "say says said mention mentions",
    "occur": "happen happens happened", "change": "modify modifies modified alter alters tweak tweaks",
    "large": "big bigger biggest huge", "sufficient": "enough", "but": "however although", "thus": "therefore hence",
    "if": "whether", "only": "merely", "approximately": "roughly", "incorrect": "wrong", "many": "lots numerous",
    "do not": "never", "easy": "simply easily", "with the rule or the number": "properly appropriately suitable nice nicer nicely",
    "through": "via", "at this time": "currently presently",
}
INSTEAD = {word: better for better, words in BETTER.items() for word in words.split()}
NOUNS_TOO = set("check checks end ends need needs display displays look launch".split())  # the noun is correct: "the check"
BEFORE_A_NOUN = re.compile(r"\b(?:the|a|an|this|that|each|its|your|one|no|of|for|after|before|at)(?: \w+)? $", re.I)
TITLES = re.compile(r"^[^\w\n]*(?:Goal|Done when|Where|How to check)[^\w\n]*$|^[^\w\n]*(?:Blocked by|Labels:|Expected size)\b.*$", re.I | re.M)  # Pushboat's own
PHRASES = {
    "in order to": "to", "prior to": "before", "as well as": "and", "a lot of": "many", "such that": "so that", "in case": "if",
    "instead of": "in place of", "have to": "must", "has to": "must", "had to": "must", "would like": "want",
}
# Rule 9.3: two words that have one meaning together
TWO_WORDS = re.compile(r"\b(?:carr(?:y|ies)|cut|figure|find|fill|get|go(?:es)?|hand|leave|left|look|make|pick|put|run|set|show|sort|take|throw|turn|wind|write|wrote"
                       r"|written|work|break|bring|come|end|give|keep|start|went|took|gave|came|got|cut|broke|brought)s? (?:up|off|out|away|over|down|back|along|around)\b", re.I)
IRREGULAR = ("made kept sent read written told given taken run held shown cut built left found put set done seen known chosen drawn got lost "
             "brought caught hidden stopped split").split()
PASSIVE = re.compile(rf"\b(?:is|are|was|were|be|been|being|gets?|got) (?:(?:not|also|only|then|already|always|\w+ly) )*((?!red\b|hundred\b|indeed\b)\w+ed|{'|'.join(IRREGULAR)})\b", re.I)
PERFECT = re.compile(rf"\b(?:has|have|had) (?:(?:not|already|also) )?(been|\w+ed|{'|'.join(IRREGULAR)})\b", re.I)
NOT_VERBS = set("""anything everything nothing something during following string king thing things ring spring morning evening building setting settings
warning warnings heading headings drawing drawings meaning beginning opening pricing billing coding missing remaining shopping training spelling timing listing writing""".split())  # rule 3.5
SHORT = re.compile(r"\b(?:\w+n['’]t|\w+['’](?:re|ll|ve|m)|(?:it|that|there|what|here|let|he|she|who)['’]s)\b", re.I)
LATIN = re.compile(r"\b(?:e\.g|i\.e|etc|vs|cf|viz)\b\.?|\bper se\b|\bad hoc\b", re.I)
ORDERS = ("add|ask|change|close|compare|copy|correct|delete|do|examine|find|get|give|go|install|make|merge|move|open|paste|press|put|read|remove|"
          "replace|run|save|select|send|set|show|start|stop|tell|try|type|use|wait|write")
TWO_ORDERS = re.compile(rf"^(?:(?:then|if [^,]+,|when [^,]+,) )?(?:{ORDERS})\b.*?(?:,| and| then) (?:then )?(?:{ORDERS})\b(?! {CODE})", re.I)


def plain(text):
    """The text with what is not prose taken out or made into one word."""
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    text = re.sub(r"^[ \t]*(```|~~~).*?^[ \t]*\1[ \t]*$", "", text, flags=re.S | re.M)
    text = re.sub(r"(?:(?<=\n\n)|\A)(?:(?: {4}|\t).*(?:\n|\Z))+", "", text)  # code without ```
    text = re.sub(r"<!--.*?-->|<[^<>\n]+>", " ", text, flags=re.S)
    text = re.sub(r"`[^`\n]+`", CODE, text)
    text = re.sub(r"\[([^\]\n]*)\]\([^)\n]*\)", CODE, text)
    text = re.sub(r"https?://\S+", CODE, text)
    return re.sub(r"“[^”\n]*”|\"[^\"\n]*\"|\*\*[^*\n]*[^*\n.:]\*\*", QUOTE, text)  # bold is a name on a screen, or a short title with a period


def blocks(text):
    """(sentences, whether they are instructions) for each paragraph, list item, heading and table cell."""
    together, step = [], False
    for line in [*plain(TITLES.sub("", text)).splitlines(), ""]:
        line = line.rstrip()
        starts = re.match(r"\s*(?:(\d+[.)])|[-*+]|#{1,6}|>)\s+", line)
        if together and (not line or starts or line.lstrip().startswith("|")):
            yield " ".join(together), step
            together = []
        if not line or re.match(r"\s*\|?[\s|:-]+\|?$", line):
            continue
        if line.lstrip().startswith("|"):
            for cell in line.strip().strip("|").split("|"):
                yield cell.strip(), False
            continue
        if not together:
            step = bool(starts and starts[1])
        together.append(re.sub(r"^\s*(?:- \[[ x]\] )?", "", line[starts.end():] if starts else line))


def sentences(block):
    block = block.replace("**", "")
    return [s.strip() for s in re.split(r"(?<=[.?!:])\s+(?=[\"“A-Z0-9(])", block) if re.search(r"[A-Za-z]", s)]


def words(sentence):
    """Rules 8.5 to 8.7: text in parentheses, a number and a word with hyphens each count as one."""
    return re.findall(r"[A-Za-z0-9](?:[\w'’./+-]*\w)?", re.sub(r"\([^()]*\)", " Xaside ", sentence))


def faults_in(sentence, step=False):
    count, most = len(words(sentence)), STEP if step else OTHER
    if count > most:
        yield f"This sentence has {count} words. The maximum is {most} (rule {'5.1' if step else '6.3'})."
    if m := re.search(r"\w[^;]*;|\s[-–—]\s|—", sentence):
        yield f"Use a period or a comma in place of “{m[0].strip()[-1]}” (rule 8.1)."
    if m := SHORT.search(sentence):
        yield f"“{m[0]}” is a contraction. Write all the words (rule 4.2)."
    if m := LATIN.search(sentence):
        yield f"Write “{m[0]}” in English."
    if m := PERFECT.search(sentence):
        yield f"Use the simple past or the present in place of “{m[0]}” (rule 3.2)."
    elif m := PASSIVE.search(sentence):
        yield f"“{m[0]}” is the passive voice. Write who does the action (rule 3.6)."
    for m in re.finditer(r"\b[a-z]{2,}ing\b", sentence):
        describes = re.search(r"\b(?:the|a|an|this|each|no) $", sentence[:m.start()], re.I) and re.match(r" [a-z]", sentence[m.end():])  # "a running total"
        if (word := m[0]) not in NOT_VERBS and not describes:
            yield f"Do not use “{word}” as a verb (rule 3.5)."
    if m := TWO_WORDS.search(sentence):
        yield f"Use one exact verb in place of “{m[0]}” (rule 9.3)."
    for phrase, better in PHRASES.items():
        if re.search(rf"\b{phrase}\b", sentence, re.I):
            yield f"Use “{better}” in place of “{phrase}”."
    used = [m[0].lower() for m in re.finditer(r"[A-Za-z]+", sentence)
            if m[0].lower() in INSTEAD and not (m[0].lower() in NOUNS_TOO and BEFORE_A_NOUN.search(sentence[:m.start()]))]
    for word in dict.fromkeys(w for w in used if not (m := PASSIVE.search(sentence)) or w not in m[0].lower()):
        yield f"Use “{INSTEAD[word]}” in place of “{word}”."
    if step and TWO_ORDERS.search(sentence):
        yield "Give one instruction in one sentence (rule 5.2)."


def faults(text):
    """[(sentence, [what is wrong])] for the sentences that have a fault."""
    found = []
    for block, step in blocks(text):
        said = sentences(block)
        found += [(one, wrong) for one in said if (wrong := list(faults_in(one, step)))]
        if len(said) > PARAGRAPH:
            found.append((said[0], [f"This paragraph has {len(said)} sentences. The maximum is {PARAGRAPH} (rule 6.6)."]))
    return found


def shown(sentence):
    sentence = sentence.replace(CODE, "`...`").replace(QUOTE, "“...”")
    return sentence if len(sentence) <= 90 else sentence[:87].rstrip() + "..."


def main(names):
    if not names:
        print(__doc__)
        return 2
    count = 0
    for name in names:
        for sentence, wrong in faults(sys.stdin.read() if name == "-" else Path(name).read_text(encoding="utf-8")):
            count += len(wrong)
            print(f"{shown(sentence)}\n" + "\n".join(f"  {why}" for why in wrong))
    print(f"The program found {count or 'no'} fault{'' if count == 1 else 's'}.")
    return 1 if count else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
