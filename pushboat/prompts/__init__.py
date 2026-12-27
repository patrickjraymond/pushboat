"""The words Pushboat uses with agents and with its owner. A file of the same name in the settings folder's prompts/
is used instead of the one here."""
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(name, home=None):
    own = home and Path(home) / "prompts" / name
    return (own if own and own.is_file() else HERE / name).read_text(encoding="utf-8")


def questions(home=None):
    return {**tomllib.loads((HERE / "questions.toml").read_text(encoding="utf-8")), **tomllib.loads(read("questions.toml", home))}


def question(kind, home=None, **fields):
    """(the question, the line under it) for one kind of stop."""
    form = questions(home)[kind]
    return tuple(" ".join(form[part].format(**fields).split()) for part in ("question", "body"))


def buttons(kind, home=None):
    """[(label, answer)], the recommended one first."""
    return [tuple(b) for b in questions(home)[kind]["buttons"]]
