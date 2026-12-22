# How it works

This page is for people who want to change Pushboat or check what it does. You do not need it to use Pushboat. The full design is in `docs/design.md`, which comes with the code.

## The parts

<picture>
<source media="(prefers-color-scheme: dark)" srcset="assets/parts-dark.svg">
<img alt="The parts of Pushboat on your Mac, and the services that they connect to" src="assets/parts-light.svg">
</picture>

Pushboat is one program that runs in the background. It has three parts. The belt decides the next step of each ticket. The page shows you the work and takes your answers. The history file stores what happened.

Each lane is a folder with one agent in it. The program connects to GitHub and to your tickets, and the agents connect to Claude.

## The path of a ticket

<picture>
<source media="(prefers-color-scheme: dark)" srcset="assets/ticket-path-dark.svg">
<img alt="The path of a ticket, from ready to merged, and what happens when it stops" src="assets/ticket-path-light.svg">
</picture>

The top row shows a ticket without problems. The bottom row shows a ticket that stops. Pushboat first tries to correct the problem with fixed rules in the code. If that does not work, it starts one investigation. It asks you last.

## The rules of the code

- Pushboat uses Python 3.11 or later and only the standard library. The page is plain HTML, CSS and JavaScript, and it has no build step.
- There is one process and one page. The main loop does not use a model.
- The belt only makes decisions. It does not call GitHub, Linear, git or a model itself. For this reason, the same belt can run with the real services, in the tests and in the demo.
- Pushboat checks everything that comes from outside at the point where it arrives. This includes the text of a ticket, a file name, the answer of a model and a request to the page.
- If something interrupts a step, Pushboat can do the step again and get the same result.

## One sweep

Every 30 seconds, Pushboat checks all the work and takes the next steps. We call this a sweep. Sweeps run in one thread, so two sweeps cannot run at the same time. A lock file makes sure that only one copy of Pushboat runs.

1. **Read.** Pushboat reads the tickets and the pull requests again if the last reading is 2 minutes old. After it writes to them, it reads them immediately. It reads the releases every 10 minutes. It also fetches the main branch and the `pushboat/` branches into its own copy of the repository. If the main branch moved, it reads the project's rules again.
2. **Move the tickets.** Each ticket in a lane moves to its next step if the current step is done. The steps are write, publish, check, review and merge. Pushboat saves the state of each ticket after every step.
3. **Save the work.** If a lane has work but no agent, Pushboat commits the work.
4. **Act on your answers.** Pushboat acts on the answers that you gave more than 20 seconds ago.
5. **Look at each ticket.** The belt finds the state of each ticket in the table below. It takes the step for that state when the waiting time is over and a lane is free. If more than 5 minutes passed between two sweeps, the Mac was asleep. That time does not count against any ticket.
6. **Look at the queue.** If tickets wait and nothing merged for three working hours, Pushboat runs one stopped ticket again. If a lane is free but no ticket can start, it tells you once. If fewer than 3 tickets can start, it can also plan new tickets from the backlog. You must turn this on in Settings.
7. **Update the page.** Pushboat makes a copy of the current state for the page. The page always shows the last complete copy, so it does not wait for a sweep.

Two other threads run at the same time. One reads the state of your Mac every 10 seconds and saves one row for every 5 minutes. The other reads new lines in Claude Code's logs.

The agents and the checks are separate processes, and they continue when Pushboat stops. Each one writes its exit code to a file. When Pushboat starts again, it reads that file to find out how the run ended.

## Every ticket state

The belt puts each open ticket in one of these states and does the step next to it. If more than one state is correct, the belt uses the one that is higher in the table.

| State | Step | Waiting time | Tries |
| --- | --- | --- | --- |
| The ticket is over its time limit | Stop it and investigate. The question is whether to split it | | |
| Someone merged it without the runner, or it ended as merged | Tell the tracker that it merged | | |
| It waits for you, another ticket blocks it, or it may not start | Do nothing | | |
| It is ready | Start it | | |
| You approved it | Start it | | 12 |
| You answered a question, or its fix is done | Start it | | 4 |
| It is running, the writer works, and it is silent | Start it again | 30 minutes | 1 |
| It is running, and it conflicts with its base | Tell the writer to correct the conflict | 5 minutes | 1 |
| It is running, and no check started | Start it again | 10 minutes | 1 |
| It is running, and its change is more than an hour old | Start it again | | 1 |
| It is running in another step, and it is silent | Start it again | 180 minutes | 1 |
| It conflicts with its base | Tell the writer to correct the conflict | | 1 |
| Someone closed the pull request | Ask you if it can drop the ticket | | |
| Pushboat refused to start it | Start it again | 10 minutes | 12 |
| It ended and waits for approval to merge | Ask you to approve the merge | | |
| It ended and waits for approval to push | Ask you to approve the push | | |
| It ended with a report | Ask you if the report is enough | | |
| It ended with nothing to change | Close the ticket | | |
| It stopped without a reason, or a new run can correct the problem | Start it again | | 1 |
| It ended because the fix rounds were used up, GitHub refused the merge, or there were too many handoffs | Investigate | | |
| There is no record of a run | Investigate | 240 minutes | |
| Any other state | Investigate, and write the new state in the record | | |

"Silent" means that nothing about the ticket changed: not its pull request, not its checks, and not the output of its agent. If the agent runs a build or a test, the ticket is not silent.

**Who tries first.** The code tries first, for the number of tries in the table. Then there is one investigation, and then Pushboat asks you. A try does not count if a service was down or the Mac was asleep. If Pushboat has no clear question for you, the code tries one more time after 30 minutes.

**What an investigation can decide.** An investigation is one call to a model that has no tools. The model gets the ticket, the reason why it stopped, the trusted comments, the agent's last report and the end of its log. It gives one of these four answers:

| Answer | What Pushboat does |
| --- | --- |
| restart | It starts a writer again, with a note that explains the problem |
| split | It asks you if it can split the ticket into the parts that the model named |
| fix | It creates a new ready ticket for a problem outside this ticket, such as a broken check. This ticket then waits for the new one. A ticket that came from an investigation cannot create another one |
| ask | It asks you one question and shows you the answer that the model recommends |

## How a run can end

Each run ends in one of these ways. The table above has a row for each of them.

- **It worked:** merged, merged but a part is not done, report posted, or nothing to change.
- **It waits for you:** waits for approval to merge, or waits for approval to push.
- **The change has a problem:** fix rounds used up, merge refused, conflicts with its base, or base not merged in.
- **The check or the review has a problem:** check not finished, check could not run, or review gave no verdict.
- **The agent has a problem:** writer stopped early, too many handoffs, or agent not signed in.
- **Something else happened:** GitHub lost, or stopped.

## Git

Pushboat keeps a bare copy of your repository in its settings folder. Each lane is a clone of that copy, and its push address is not a real address. All the work that needs a sign-in happens in the bare copy. Pushboat also looks there to find out what a change touches, because it does not trust what an agent says about that.

Pushboat does not use your own git settings. Before each git call in a lane, it writes the git settings of that lane again. It also turns off hooks, file watchers and signatures for that call.

## Where things are in the repository

The code is not public yet. After the release, you can find these things here:

| What | Where |
| --- | --- |
| The design | `docs/design.md` |
| The decisions, with a number and a reason for each | `docs/decisions/` |
| The format of the release file | `docs/release-file.md` |
| The tests | `tests/`. Run them with `python3 tests/run.py` |
| The progress of the work | `PROGRESS.md` |

## Credits and license

Pushboat is under the MIT license, copyright 2026 Patrick Raymond. It uses work and ideas from these projects:

- **pstack.** The default instructions for a writer are in `pushboat/prompts/method.md`. We wrote them for Pushboat, with ideas from pstack. pstack is under the MIT license, copyright 2026 Lauren Tan and Michael Denyer.
- **Arc UI.** The look of the page comes from Arc UI: its type sizes, spaces, corners, shadows, motion, grays and the shapes of its controls. Arc UI is under the MIT license, copyright 2026 Elia Kuratli.
- **Inter and Geist.** These are the two fonts of the page. We did not change them. They are under the SIL Open Font License 1.1, and each license file is next to its font.
- **minitart.** We read its documentation as an example of complete and honest pages. Pushboat does not use its code or its text.

The full text of each license is in `THIRD-PARTY.md`.

Pushboat does not install any other library. It uses programs that are already on your Mac or that you installed: git, GitHub's command-line tool, Claude Code and, if you want it, Tailscale. It also uses these programs from macOS: `launchctl`, `security`, `osascript`, `caffeinate`, `lsof`, `ps`, `sysctl`, `vm_stat`, `openssl` and `open`.
