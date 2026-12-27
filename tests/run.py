"""Runs the test files at the same time, each in a process of its own. `python3 tests/run.py [word in a file's name]`.

Exits 1 when any failed. `python3 -m unittest discover -s tests -t .` runs the same tests one after the other."""
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(name):
    began = time.time()
    done = subprocess.run([sys.executable, "-m", "unittest", f"tests.{name}"], cwd=ROOT, capture_output=True, text=True)
    return name, done.returncode, done.stderr, time.time() - began


def main(words):
    names = sorted(p.stem for p in (ROOT / "tests").glob("test_*.py") if not words or any(w in p.stem for w in words))
    began, total, failed = time.time(), 0, []
    with ThreadPoolExecutor(max(2, (os.cpu_count() or 4) - 2)) as pool:
        for name, code, said, took in pool.map(run, names):
            ran = re.search(r"^Ran (\d+) test", said, re.M)
            total += int(ran[1]) if ran else 0
            skipped = re.search(r"skipped=(\d+)", said)
            print(f"{'ok    ' if code == 0 else 'FAILED'} {name:<28}{ran[1] if ran else 'none':>5} tests {took:6.1f} s"
                  + (f"  {skipped[1]} skipped" if skipped else ""))
            if code:
                failed.append((name, said))
    for name, said in failed:
        print(f"\n===== {name}\n{said[-6000:]}")
    print(f"\n{total} tests in {len(names)} files, {len(failed)} files failed, {time.time() - began:.0f} s")
    return 1 if failed or not names else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
