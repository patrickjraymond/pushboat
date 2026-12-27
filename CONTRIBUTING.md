# Change Pushboat

Pushboat has one maintainer. Small changes that fix one thing get an answer first.

## Before you write code

- For a fault, open an issue with the steps that show it.
- For a new feature, open an issue first. Say what you want to do, and what you do today without it.
- For a security problem, do not open an issue. [SECURITY.md](SECURITY.md) says what to do.

## Run it from the code

You need Python 3.11 or later and `gh`. Pushboat uses no other package.

```bash
git clone https://github.com/patrickjraymond/pushboat && cd pushboat
```

```bash
python3 -m pushboat demo
```

The demo needs no account. It shows the real page with a made-up project.

## Test a change

```bash
python3 tests/run.py
```

- All tests must pass on a Mac.
- A fix needs a test that fails without the fix.
- `docs/design.md` says how the parts work together. `docs/decisions/` says why.

## Add another issue tool

Pushboat reads GitHub Issues and Linear. Each one is a file in `pushboat/tracker/`. To add another tool:

1. Open an issue with the form **Another tool**, so that two people do not do the same work.
2. Write `pushboat/tracker/<name>.py` with the same functions as `linear.py`.
3. Add tests that use a made-up server, as `tests/fake_linear.py` does.
4. Add `skills/pushboat-issues/references/<name>.md` with the same headings as `linear.md`. A test fails without it.
5. Keep this rule: an issue starts only after a person who can write to the project marks it as ready. A later change by another person stops it.

## Changes that wait for the maintainer

These parts merge code, hold keys or start agents, so a change there takes longer: `runner.py`, `github.py`, `sandbox.py`, `agent.py`, `lanes.py`, `keychain.py` and `page/server.py`.
