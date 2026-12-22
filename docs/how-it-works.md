# How it works

For people who want to change Pushboat or check what it does. The contract every part is written to, `docs/design.md`, comes with the code.

## The two drawings

<picture>
<source media="(prefers-color-scheme: dark)" srcset="assets/parts-dark.svg">
<img alt="Everything runs on your Mac and reaches out to three services" src="assets/parts-light.svg">
</picture>

One background program holds three things: the belt, which decides each ticket's next step, the page, and the history file. Each lane is a folder with one agent in it. The program reaches GitHub, your tickets and, through the agents, Claude.

<picture>
<source media="(prefers-color-scheme: dark)" srcset="assets/ticket-path-dark.svg">
<img alt="A ticket goes from Ready to a writer, a check, a review and a merge" src="assets/ticket-path-light.svg">
</picture>

The top row is a ticket that goes well. The bottom row is what happens when one stops: code first, one investigation next, you last.

## The rules it is built to

- Python 3.11 or later with its standard library only. The page is plain HTML, CSS and JavaScript with no build step.
- One process and one page. No model runs in the loop.
- The belt decides and a world acts. The belt never calls a tracker, git or a model, so the same belt runs against real services, in the tests and in the demo.
- What comes from outside is checked where it comes in: a ticket's text, a file name, a model's answer, a request to the page.
- A step that can be cut off halfway can be run again and ends the same way.

## One sweep

The program sweeps every 30 seconds on one thread, so two sweeps cannot meet. A lock file makes sure only one copy of the program runs.

1. **Read.** Tickets and pull requests are read again when the last reading is 2 minutes old, or at once after Pushboat wrote to them. Releases are read every 10 minutes. The main branch and the `pushboat/` branches are fetched into Pushboat's own copy of the repository, and the project's rules are read again when the main branch moved.
2. **Move.** Each ticket that holds a lane moves one step if that step is done: write, publish, check, review, merge. The record of each ticket is saved after every step.
3. **Save what was left.** Work in a lane nobody is working in is committed.
4. **Take answers.** Answers you pressed more than 20 seconds ago are acted on.
5. **Look at every ticket.** The belt names its state, finds that state's row in the table below and takes the row's step when it is due and a lane is free. A gap of more than 5 minutes between two sweeps was sleep, and counts against no ticket.
6. **Look at the whole line.** If tickets wait and nothing has merged for three working hours, one stopped ticket runs again. If a lane is free and nothing may start, you are told once. If lining up work is on and fewer than 3 tickets can start, the backlog is planned.
7. **Publish.** A snapshot is made for the page. The page is given the last finished snapshot and never waits for a sweep.

Beside the sweep, one thread reads this Mac every 10 seconds and keeps one row for every 5 minutes, and one reads new lines of Claude Code's logs.

Agents and checks are processes of their own that outlive the program. Each leaves its exit code in a file, so a restarted program reads how a run ended.

## Every ticket state

The belt puts each open ticket in one of these states and takes the step beside it. The first row that fits wins.

| State | Step | Waits first | Tries |
| --- | --- | --- | --- |
| over its time | Stop it, then investigate. The question is whether to split | | |
| merged without the runner, or ended: merged | Tell the tracker it merged | | |
| waits for the owner, blocked by another ticket, may not start | Nothing | | |
| ready to start | Start | | |
| the owner approved | Start | | 12 |
| the owner answered, or its fix is done | Start | | 4 |
| running, writing, and silent | Start again | 30 minutes | 1 |
| running, conflicts with its base | Tell the writer to settle it | 5 minutes | 1 |
| running, no check started | Start again | 10 minutes | 1 |
| running, its change is over an hour old | Start again | | 1 |
| running, anything else, and silent | Start again | 180 minutes | 1 |
| conflicts with its base | Tell the writer to settle it | | 1 |
| pull request closed | Ask: drop it? | | |
| refused at the start | Start again | 10 minutes | 12 |
| ended: waits for approval to merge | Ask: merge? | | |
| ended: waits for approval to push | Ask: push? | | |
| ended: report posted | Ask: is it enough? | | |
| ended: nothing to change | Close the ticket | | |
| stopped without a word, or ended in a way a fresh run can mend | Start again | | 1 |
| ended: fix rounds used up, merge refused, too many handoffs | Investigate | | |
| no run on record | Investigate | 240 minutes | |
| anything else | Investigate, and note the new kind in the record | | |

"Silent" means nothing about the ticket changed: not its pull request, not its checks, not its agent's output. A build or a test running under the agent is not silence.

**How a stop climbs.** Each level gets one go: code, for the tries in the table, then one investigation, then you. A try lost to an outage or to sleep does not count. When a stop has no question of its own, code goes round once more after 30 minutes before you hear of it.

**What an investigation can decide.** One model call with no tools is given how the ticket stopped, the ticket, trusted comments, the agent's last report and the end of its log. It answers with one of four:

| Decision | What Pushboat does |
| --- | --- |
| restart | Starts a writer again with a note that says what went wrong |
| split | Asks you whether to split the ticket into the parts it named |
| fix | Files a new ready ticket for something outside this one, such as a broken check, and makes this ticket wait for it. Never for a ticket that was itself filed this way |
| ask | Asks you one question with the answer it recommends |

## How a run can end

A run ends in exactly one of these, and the table above has a row for each: merged; merged, a part not done; report posted; nothing to change; waits for approval to merge; waits for approval to push; fix rounds used up; merge refused; check not finished; check could not run; review gave no verdict; conflicts with its base; base not merged in; writer stopped early; too many handoffs; GitHub lost; agent not signed in; stopped.

## Git

Pushboat keeps a bare copy of the repository in its settings folder. A lane is a clone of that copy whose push address is not an address. Your own git settings reach none of Pushboat's git calls. Before every git call inside a lane, the lane's git settings are written fresh, and hooks, file watchers and signing are switched off for the call. Everything that needs a sign-in happens in the copy. What a change touches is read there, never from what an agent says.

## Where things live in the repository

The code is not public yet. This is where things will be.

| What | Where |
| --- | --- |
| How it is built | `docs/design.md` |
| Decisions, numbered, each with its reason | `docs/decisions/` |
| The release file's shape | `docs/release-file.md` |
| The tests | `tests/`, run with `python3 tests/run.py` |
| Where the build stands | `PROGRESS.md` |

## Credits and license

Pushboat is under the MIT license, copyright 2026 Patrick Raymond.

- **pstack.** The default writer method, `pushboat/prompts/method.md`, was written for Pushboat from the ideas in pstack, which is under the MIT license, copyright 2026 Lauren Tan and Michael Denyer.
- **Arc UI.** The page's type sizes, spacing, corners, shadows, easing, grays and the shapes of its controls come from Arc UI, under the MIT license, copyright 2026 Elia Kuratli.
- **Inter and Geist.** The page's two fonts, unchanged, under the SIL Open Font License 1.1. Each license ships beside its font.
- **minitart.** Its documentation was read to learn how complete and candid such pages should be. None of its code or text is used.

The full license texts are in `THIRD-PARTY.md`.

Pushboat installs no other library. At run time it calls programs that are already on your Mac or that you installed: git, GitHub's command-line tool, Claude Code, Tailscale if you use it, and macOS's own `launchctl`, `security`, `osascript`, `caffeinate`, `lsof`, `ps`, `sysctl`, `vm_stat`, `openssl` and `open`.
