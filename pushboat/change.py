"""What a change touches, read from git by code: what a person sees, tests that are gone, and what decides whether it passes."""
from __future__ import annotations

import re
from fnmatch import fnmatchcase

from pushboat import lanes

SEEN = re.compile(r"\.(html?|css|scss|sass|less|jsx|tsx|vue|svelte|astro|storyboard|xib|qml|xaml|axaml|erb|hbs|ejs|haml|slim|twig|liquid)$", re.I)
SEEN_IN = {".swift": re.compile(r"^import (SwiftUI|UIKit|AppKit|WidgetKit)\b", re.M), ".kt": re.compile(r"@Composable\b"), ".dart": re.compile(r"\bWidget\b"),
           ".js": re.compile(r"\b(innerHTML|createElement|appendChild)\b|<\w+[^>]*>.*</\w+>"), ".ts": re.compile(r"\b(innerHTML|createElement|appendChild)\b")}
A_TEST = re.compile(r"(^|/)((?-i:[\w.]*Tests)|tests?|specs?|__tests__|testing|e2e|cypress)/|(^|/)test_[^/]+$|[._-](test|spec|tests|cy)\.\w+$|(Tests?|Spec)\.\w+$|\.(bats|rs)$", re.I)
NAMES = re.compile(r"""^\s*(?:(?:async\s+)?def\s+(test\w*)"""
                   r"""|(?:it|test|describe|specify|scenario|context|feature|testWidgets|Deno|t\.Run)(?:\.\w+)*(?:\s*\(\s*|\s+|\.each[^'"`]*\)\s*\(\s*)(?:"(.+?)"|'(.+?)'|`(.+?)`)"""
                   r"""|@Test\("(.+?)"|@test\s+["'](.+?)["']|TEST(?:_F|_P)?\s*\(\s*(\w+\s*,\s*\w+)"""
                   r"""|.*\bfunc\s+(test\w*|Test\w*)\s*\(|.*\bfn\s+(test\w*)\s*\(|.*\b(?:void|fun|function)\s+`?(test[\w ]*)`?\s*\()""")
# A line that makes the next function a test, whatever its name is, and that function
MARKED = re.compile(r"^\s*(@(\w+\.)*(Test|ParameterizedTest|RepeatedTest)\b|#\[(\w+::)?(test|rstest)\b|\[(Fact|Theory|Test|TestMethod|TestCase)\b)")
A_FUNCTION = re.compile(r"""^.*?\b(?:fun|func|fn|void|Task|def)\s+(?:`([^`]+)`|(\w+))\s*[(<]""")
OPENS = re.compile(r"^\s*(it|test|describe|Deno)(\.\w+)*\(\s*$")  # its name is on the next line
OFF = re.compile(r"^\s*(x(it|test|describe)\b|(it|test|describe|context)\.(skip|todo)\b)|#\[ignore|@Disabled|@Ignore")
MOST = 25  # tests that a reviewer is asked about one by one


def shown(key, path):
    return lanes.in_repo("show", f"refs/heads/{lanes.branch(key)}:{path}", ok=(0, 128)).stdout


def visible(key, main):
    """The files of the change that decide what a person sees. A test is none of them."""
    found = []
    for path in sorted(lanes.changes(key, main)):
        inside = SEEN_IN.get("." + path.rsplit(".", 1)[-1].lower())
        if not A_TEST.search(path) and (SEEN.search(path) or inside and inside.search(shown(key, path))):
            found.append(path)
    return tuple(found)


def tests_gone(key, main):
    """The names of tests that the change takes away and puts nowhere else."""
    gone, there = [], set()
    for path in sorted(lanes.changes(key, main)):
        if A_TEST.search(path):
            for name, sign, off in named(lanes.changed_lines(key, main, path).split("\n")):
                if sign == "-":
                    gone.append(name)
                elif not off:
                    there.add(name)
    found = [*dict.fromkeys(name for name in gone if name not in there)]
    return tuple(found if len(found) <= MOST else [*found[:MOST], f"and {len(found) - MOST} more tests, which `git diff` shows"])


def named(lines):
    """(name, + or -, whether it is switched off) of each test in these changed lines."""
    marked = {"+": "", "-": ""}
    for line in lines:
        sign, text = line[:1], line[1:]
        if sign not in marked:
            continue
        above, marked[sign] = marked[sign], ""
        m = NAMES.match(text) or OPENS.match(above.strip("\n")) and re.match(r"""\s*["'`](.+?)["'`]""", text) or (above or MARKED.match(text)) and A_FUNCTION.match(text)
        if m:
            yield next(filter(None, m.groups())), sign, bool(OFF.search(f"{above}\n{text}") or OFF.match(text))
        elif above or MARKED.match(text) or OPENS.match(text):
            marked[sign] = f"{above}\n{text}"


def gate(key, main, rules):
    """The files of the change that the project's own check names or is made of. The rules themselves come from main."""
    words = set(re.findall(r"[\w./-]+", f"{rules.check} {rules.quick}"))
    found = []
    for path in sorted(lanes.changes(key, main)):
        by_name = path in words or any(word.strip("./") == path for word in words if "/" in word or "." in word)
        runs = path.rsplit("/", 1)[-1] == "package.json" and re.search(r'"(pre|post)?(test|check|lint|build)[\w:-]*"\s*:', lanes.changed_lines(key, main, path))
        if by_name or runs or fnmatchcase(path, ".github/workflows/*"):
            found.append(path)
    return tuple(found)
