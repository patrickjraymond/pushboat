"""The Homebrew recipe: it is whole, it fetches nothing without a checksum, and what it puts in place runs."""
import hashlib
import io
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

from homebrew import protect, recipe
from pushboat import VERSION

ROOT = Path(__file__).resolve().parent.parent


def archive(version=VERSION):
    """The program as GitHub packs a tag."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as packed:
        text = f'NAME = "Pushboat"\nVERSION = "{version}"\n'.encode()
        entry = tarfile.TarInfo(f"pushboat-{version}/pushboat/__init__.py")
        entry.size = len(text)
        packed.addfile(entry, io.BytesIO(text))
    return out.getvalue()


class TheRecipe(unittest.TestCase):
    def test_it_names_the_tags_archive_and_its_checksum_and_has_no_blank(self):
        packed = archive()
        text = recipe.fill(VERSION, packed)
        self.assertIn(f'url "https://github.com/patrickjraymond/pushboat/archive/refs/tags/v{VERSION}.tar.gz"', text)
        self.assertIn(f'sha256 "{hashlib.sha256(packed).hexdigest()}"', text)
        self.assertEqual(re.findall(r"@[A-Z]+@", text), [])

    def test_an_archive_of_another_version_or_a_strange_version_fills_nothing(self):
        for version, packed in (("0.9.9", archive()), ("0.1", archive()), ('0.1.0"; system "x', archive())):
            with self.assertRaises(ValueError):
                recipe.fill(version, packed)

    def test_no_package_tool_runs_so_nothing_is_fetched_without_a_checksum(self):
        text = (ROOT / "homebrew/pushboat.rb").read_text()
        for tool in ("pip", "virtualenv", "setuptools", "resource", "curl"):
            self.assertNotRegex(text, rf"\b{tool}", tool)

    def test_what_it_puts_in_place_runs_with_nothing_installed_beside_it(self):
        text = (ROOT / "homebrew/pushboat.rb").read_text()
        script = re.search(r"<<~PYTHON\n(.*?)\n    PYTHON", text, re.S)[1]
        with tempfile.TemporaryDirectory() as folder:
            libexec, program = Path(folder, "libexec"), Path(folder, "pushboat")
            libexec.mkdir()
            (libexec / "pushboat").symlink_to(ROOT / "pushboat")
            script = "\n".join(line.strip() for line in script.splitlines()).replace("#{opt_libexec}", str(libexec))
            program.write_text(re.sub(r"^#!\S+", f"#!{sys.executable}", script) + "\n")
            program.chmod(0o755)

            def run(*args):
                return subprocess.run([str(program), *args], cwd=folder, env={"PATH": "/usr/bin:/bin", "HOME": folder}, capture_output=True, text=True)
            self.assertEqual(run("--version").stdout.split()[0], VERSION, run("--version").stderr)  # in an archive the commit follows
            self.assertEqual(run("demo", "--export", f"{folder}/demo").returncode, 0)
            self.assertTrue(Path(folder, "demo/index.html").exists())


class ThePack(unittest.TestCase):
    @unittest.skipUnless((ROOT / ".git").exists() and shutil.which("git"), "needs the repository")
    def test_a_packed_copy_says_which_commit_it_is(self):
        packed = subprocess.run(["git", "-C", str(ROOT), "archive", "HEAD", "pushboat/__init__.py"], capture_output=True, check=True).stdout
        with tarfile.open(fileobj=io.BytesIO(packed)) as files:
            said = files.extractfile("pushboat/__init__.py").read().decode()
        commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        self.assertTrue(commit.startswith(re.search(r'^BUILD = "(\w+)"', said, re.M)[1]))


class TheRules(unittest.TestCase):
    def test_they_are_made_once_and_put_back_when_someone_changed_them(self):
        kept = {7: {"id": 7, "name": "A release stays", "enforcement": "disabled"}}

        def github(method, path, body=None):
            if method == "GET":
                return list(kept.values())
            number = int(path.rsplit("/", 1)[1]) if method == "PUT" else max(kept) + 1
            kept[number] = {**body, "id": number}
        protect.protect("me/tap", github)
        protect.protect("me/tap", github)
        self.assertEqual(sorted(r["name"] for r in kept.values()), sorted(r["name"] for r in protect.RULES))
        self.assertEqual({r["enforcement"] for r in kept.values()}, {"active"})
        branch = next(r for r in kept.values() if r["target"] == "branch")
        self.assertEqual(({r["type"] for r in branch["rules"]}, branch["bypass_actors"]), ({"deletion", "non_fast_forward"}, []))
        tags = {frozenset(r["type"] for r in rule["rules"]): (rule["conditions"]["ref_name"]["include"], [a["actor_id"] for a in rule["bypass_actors"]])
                for rule in kept.values() if rule["target"] == "tag"}
        self.assertEqual(tags, {frozenset({"deletion", "non_fast_forward", "update"}): (["refs/tags/v*"], []),  # nobody moves or deletes one
                                frozenset({"creation"}): (["refs/tags/v*"], [5])})  # and only an admin makes one


if __name__ == "__main__":
    unittest.main()
