"""Nothing private reaches the public repository. The words are kept outside it, in the file PUSHBOAT_PRIVATE_WORDS names."""
import os
import tempfile
import unittest
from pathlib import Path

from pushboat import ACCOUNT

REPO = Path(__file__).resolve().parent.parent
LIST = "PUSHBOAT_PRIVATE_WORDS"


def ours(file, line):
    """Where the owner's own name stands in public: the license, the page about the license and the signature on the site."""
    return (file in ("LICENSE", "skills/pushboat-issues/LICENSE.txt") and line.startswith("Copyright (c)")
            or file == "docs/how-it-works.md" and line.startswith("Pushboat is under the MIT license, copyright 2026 ")
            or file == "docs/index.md" and bool(line) and ACCOUNT.startswith(line.lower()))


def found(repo, words):
    """"path:line: word" for every listed word in a file name or a text file, case ignored. The account's own name is public:
    it is in the install line. A listed word that holds it, such as a mail address, is looked for as it stands."""
    hits, account = [], ACCOUNT.lower()
    for folder, folders, files in os.walk(repo):
        folders[:] = [f for f in folders if f != ".git"]
        for name in [*folders, *(f for f in files if f != ".git")]:  # which is a file in a worktree
            path = Path(folder, name)
            shown = path.relative_to(repo).as_posix()
            hits += [f"{shown}: {word}" for word in words if word in name.lower()]
            data = path.read_bytes() if path.is_file() else b""
            if b"\0" in data:
                continue
            for number, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
                if not ours(shown, line):
                    whole = line.lower()
                    without = whole.replace(account, "")
                    hits += [f"{shown}:{number}: {word}" for word in words if word in (whole if account in word else without)]
    return hits


class TheSearch(unittest.TestCase):
    def test_the_accounts_name_is_public_and_a_mail_address_that_holds_it_is_not(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a.md").write_text(f"brew install {ACCOUNT}/tap\n<{ACCOUNT.title()}@example.com>\nBob lives here\n")
            self.assertEqual(found(Path(folder), [f"{ACCOUNT.lower()}@example.com", ACCOUNT.lower()[:7], "bob"]),
                             [f"a.md:2: {ACCOUNT.lower()}@example.com", "a.md:3: bob"])

    def test_the_owner_signs_the_site_and_the_license_and_nothing_else(self):
        first, whole = ACCOUNT[:7].title(), "copyright 2026 " + ACCOUNT[:7].title()
        with tempfile.TemporaryDirectory() as folder:
            for name in ("index", "how-it-works", "start"):
                Path(folder, "docs").mkdir(exist_ok=True)
                Path(folder, "docs", name + ".md").write_text(f"{first}\nPushboat is under the MIT license, {whole}.\n")
            self.assertEqual(found(Path(folder), [first.lower()]), [f"docs/{at}: {first.lower()}" for at in (
                "how-it-works.md:1", "index.md:2", "start.md:1", "start.md:2")])


@unittest.skipUnless(os.environ.get(LIST), f"{LIST} is not set")
class PrivateWords(unittest.TestCase):
    def test_no_private_word_is_in_the_repository(self):
        lines = Path(os.environ[LIST]).read_text(encoding="utf-8").splitlines()
        words = [line.strip().lower() for line in lines if line.strip() and not line.startswith("#")]
        self.assertTrue(words)
        self.assertEqual(found(REPO, words), [])


if __name__ == "__main__":
    unittest.main()
