"""The demo as plain files: the page's own, and one data script for each situation. The same bytes every time, so the
committed demo can be checked against the program."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from pushboat.fakes import situations

STATIC = Path(__file__).resolve().parent.parent / "page" / "static"
MARK = "<!-- demo scripts -->"


def script_name(name):
    return "data-" + name.lower().replace(" ", "-") + ".js"


def data_script(name):
    with tempfile.TemporaryDirectory() as folder:
        found = situations.data(name, folder)
    body = json.dumps(found, ensure_ascii=False, separators=(",", ":"))
    return f"PB.demo = PB.demo || {{ situations: {{}} }};\nPB.demo.situations[{json.dumps(name)}] = {body};\n"


def export(folder):
    """Writes the demo into `folder` and returns the names of the files."""
    folder = Path(folder)
    files = {str(p.relative_to(STATIC)): p.read_bytes() for p in sorted(STATIC.rglob("*")) if p.is_file()}
    scripts = [script_name(n) for n in situations.NAMES]
    for name, script in zip(situations.NAMES, scripts):
        files[script] = data_script(name).encode()
    tags = "\n".join(f'<script defer src="{s}"></script>' for s in [*scripts, "demo.js"])
    files["index.html"] = files["index.html"].decode().replace(MARK, tags).encode()
    for name, content in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(content)
    return sorted(files)
