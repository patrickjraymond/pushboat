"""Fills in the Homebrew recipe for a release: `python3 homebrew/recipe.py 0.1.0 > Formula/pushboat.rb`.

It fetches the archive of the tag `v0.1.0` from the public repository, takes its checksum and prints the recipe. It
prints nothing when the archive holds another version. The same version and checksum go into the release note."""
import hashlib
import io
import re
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pushboat import ACCOUNT, COMMAND  # noqa: E402


def address(version):
    return f"https://github.com/{ACCOUNT}/{COMMAND}/archive/refs/tags/v{version}.tar.gz"


def fill(version, archive):
    """The recipe for this version, from the bytes of its archive."""
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(f"{version!r} is not a version")
    with tarfile.open(fileobj=io.BytesIO(archive)) as packed:
        name = next((n for n in packed.getnames() if n.endswith(f"/{COMMAND}/__init__.py") and n.count("/") == 2), "")
        inside = re.search(r'^VERSION = "(.+)"$', packed.extractfile(name).read().decode(), re.M) if name else None
    if not inside or inside[1] != version:
        raise ValueError(f"The archive holds version {inside[1] if inside else 'none'}, not {version}")
    text = (ROOT / "homebrew/pushboat.rb").read_text()
    for blank, value in (("@URL@", address(version)), ("@VERSION@", version), ("@SHA@", hashlib.sha256(archive).hexdigest())):
        text = text.replace(blank, value)
    return text


if __name__ == "__main__":
    with urllib.request.urlopen(address(sys.argv[1]), timeout=60) as answer:
        print(fill(sys.argv[1], answer.read()), end="")
