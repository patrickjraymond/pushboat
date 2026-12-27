# How it works

This page is for people who want to change Pushboat or check what it does. You do not need it to use Pushboat. The full design is in `docs/design.md`, in the code repository.

## The parts

<picture>
<source media="(prefers-color-scheme: dark)" srcset="assets/parts-dark.svg">
<img alt="The parts of Pushboat on your Mac, and the services that they connect to" src="assets/parts-light.svg">
</picture>

Pushboat is one app that runs in the background. It has three parts. The belt decides the next step of each issue. The page shows you the work and takes your answers. The history file stores what happened.

Each lane is a folder with one agent in it. The app connects to GitHub and to your issues, and the agents connect to Claude. At **Files hidden** and **Light**, macOS keeps each agent in a sandbox. [Security](security.md) says what it can reach.

## The path of an issue

<picture>
<source media="(prefers-color-scheme: dark)" srcset="assets/ticket-path-dark.svg">
<img alt="The path of an issue, from ready to merged, and what happens when it stops" src="assets/ticket-path-light.svg">
</picture>

The top row shows an issue without problems. The bottom row shows an issue that stops. Pushboat first tries to correct the problem with fixed rules in the code. If that does not work, it starts one investigation. It asks you last.

## The rules of the code

- Pushboat uses Python 3.11 or later and only the standard library. The page is plain HTML, CSS and JavaScript, and it has no build step.
- There is one process and one page. The main loop uses fixed rules. It calls a model only to investigate a stopped issue and to line up new work.
- The belt only makes decisions. It does not call GitHub, Linear, git or a model itself. For this reason, the same belt can run with the real services, in the tests and in the demo.
- Pushboat checks everything that comes from outside at the point where it arrives. This includes the text of an issue, a file name, the answer of a model and a request to the page.
- If something interrupts a step, Pushboat can do the step again and get the same result.

## One sweep

Every 30 seconds, Pushboat checks all the work and takes the next steps. It also does so when an agent or a check ends. We call this a sweep. Sweeps run in one thread, so two sweeps cannot run at the same time. A lock file makes sure that only one copy of Pushboat runs.

1. **Read.** Pushboat reads the issues and the pull requests every 2 minutes. After it writes to them, it reads them immediately. It reads the releases every 10 minutes. It also fetches the main branch and Pushboat's own branches into its own copy of the repository. If the main branch moved, it reads the project's rules again.
2. **Move the issues.** Each issue in a lane moves to its next step if the current step is done. The steps are write, publish, check, review and merge. Before the check, Pushboat adds the main branch to the change, so the check tests what will merge. If GitHub runs the check, the review runs at the same time. If both find a fault, one repair corrects both. Before each repair, one agent looks only for the cause, and it gets all earlier failures of the change. If a merge needs your answer, Pushboat asks when the check and the review are done. It saves the state of each issue after every step.
3. **Move the merge line.** A finished change gives its lane away and goes into the merge line. Pushboat puts up to five of these changes together with the main branch and tests them one time. It merges exactly what it tested. If the main branch moved, it starts again with the new one. [The merge line](merging.md#the-merge-line) says what happens when the test fails.
4. **Save the work.** If a lane has work but no agent, Pushboat commits the work.
5. **Act on your answers.** Pushboat acts on the answers that you gave more than 20 seconds ago.
6. **Look at each issue.** The belt looks for a proof that the issue does not stand still. If there is none, it finds the state in the table below and takes that step. A step that starts an agent needs a free lane. A finished change needs no lane. If more than 5 minutes passed between two sweeps, the Mac was asleep. That time does not count against any issue.
7. **Look at the queue.** If issues wait and no merge happened in three hours of work, Pushboat runs one stopped issue again. If a lane is free but no issue can start, it tells you once. If fewer than 3 issues can start, it can also line up new issues from the backlog. You must turn this on in Settings.
8. **Look at the main branch.** If a change fails its check a second time, Pushboat tests the main branch too. It also runs the tests of the night there. These runs use a copy of their own and no lane.
9. **Keep a copy.** Pushboat copies the list of issues after each change and every 10 minutes. If it cannot use the list, it continues from the last good copy.
10. **Update the page.** Pushboat makes a copy of the current state for the page. The page always shows the last complete copy, so it does not wait for a sweep.

If Pushboat cannot read one thing, or if one step fails, only the work that needs it waits. If one sweep takes more than 30 minutes, Pushboat ends itself and macOS starts it again.

Other threads run at the same time. One serves the page. Investigations have their own threads, and so does the job that lines up work. They do not stop a sweep. One reads the state of your Mac every 10 seconds and saves one row for every 5 minutes. One reads new lines in Claude Code's logs. One time each day, it also reads the number of the newest version from the recipe that Homebrew installs from.

The agents and the checks are separate processes, and they continue when Pushboat stops. Each one writes its exit code to a file. When Pushboat starts again, it reads that file to find out how the run ended.

## No wait without a proof

An issue can wait only if something shows that the wait ends. In each sweep, Pushboat looks for one of these proofs. The page shows the same proof in the state of the issue.

| Proof | What shows it |
| --- | --- |
| An agent works | It wrote something in the last 30 minutes, or it waits for its own command that still runs |
| A test runs | It is a test of exactly this commit, on this Mac or on GitHub, and it is not older than 120 minutes |
| You have it | There is a question for you, or you hold the issue |
| Another issue is before it | It waits for that issue, for a lane, for a place to test, or in the merge line. Two issues that wait for each other are no proof |
| All work is on hold | For example, you pressed **Pause**, a limit is reached, or GitHub starts no tests |
| Something comes soon | Pushboat waits a maximum of 10 minutes for GitHub to start a test. For a required status, it waits a maximum of 30 minutes |

If a running issue has no proof in two sweeps in a row, Pushboat takes the next step immediately.

Pushboat does not send an agent when an agent cannot end the wait. If GitHub starts no tests, the changes wait and you get one notification. Pushboat asks GitHub again after an hour.

## What one agent finds, the next one knows

Pushboat keeps one list for each issue. The list has the missing parts, the things that nobody checked, the faults, and the things that need your yes. Each later agent gets everything that is still open, and it must answer for each point.

If a writer says that a fault is not real, the reviewer looks one more time. If the fault stays, an agent must repair it.

A point leaves the list in one of these ways:

- A reviewer or a check shows that the problem is gone, or a reviewer says why the point is wrong. If your project has no review, the word of the writer counts.
- You decide about it.
- After the merge, it becomes an issue in the backlog, or the pull request names it.

## Every issue state

The belt puts each open issue in one of these states and does the step next to it. If more than one state is correct, the belt uses the one that is higher in the table.

| State | Step | Rest before the step | Tries |
| --- | --- | --- | --- |
| The issue is over its time limit | Stop it and investigate. The question is whether to split it | | |
| Someone merged it without the runner, or it ended as merged | Tell the tracker that it merged | | |
| It waits for you, another issue blocks it, or it may not start | Do nothing | | |
| It did not start yet, and someone canceled an issue that it waited for | Ask you to hold it or to start it | | |
| It is ready | Start it | | |
| You approved it | Let it go on, for example into the merge line | | 12 |
| You answered a question, or its fix is done | Start it | | 4 |
| It is running, the writer works, and there is no proof | Start it again | | 1 |
| It is running, it conflicts with its base, and there is no proof | Tell the writer to correct the conflict | | 1 |
| It is running in another step, and there is no proof | Start it again | | 1 |
| It conflicts with its base | Tell the writer to correct the conflict | | 1 |
| Someone closed the pull request | Ask you if it can drop the issue | | |
| Pushboat refused to start it | Start it again | 10 minutes | 12 |
| It ended with a part not built, and waits for you | Ask you to build the rest or merge | | |
| It ended and waits for approval to merge | Ask you to merge it, send it back or hold it | | |
| It ended and waits for approval to push | Ask you to approve the push | | |
| It ended with a report | Ask you if the report is enough | | |
| It ended, and the writer says that the project already does what the issue asks | Close the issue as completed | | |
| It ended because the main branch fails the same check | Create one issue that repairs the main branch, and wait for it | | |
| It stopped without a reason, or a new run can correct the problem | Start it again | | 1 |
| GitHub refused the merge because the branch moved | Start it again | 2 minutes | 2 |
| It ended because no fix round was left, GitHub refused the merge for a different reason, the writer could not do it, or there were too many handoffs | Investigate | | |
| There is no record of a run | Investigate | 10 minutes | |
| Any other state | Investigate, and write the new state in the record | | |

**Who tries first.** The code tries first, for the number of tries in the table. Then there is one investigation, and then Pushboat asks you. A try does not count if a service was down or the Mac was asleep. If Pushboat has no clear question for you, the code tries one more time after 30 minutes.

**What an investigation can decide.** An investigation is one call to a model that has no tools. The model gets the issue, the trusted comments and the reason why the issue stopped. It also gets the agent's last report and the result of the failed check or review. It gives one of these four answers:

| Answer | What Pushboat does |
| --- | --- |
| restart | It starts a writer again, with a note that explains the problem |
| split | It asks you if it can split the issue into the parts that the model named |
| fix | It creates a new ready issue for a problem outside this one, such as a broken check. This issue then waits for the new one. An issue from an investigation cannot create another one |
| ask | It asks you one question and shows you the answer that the model recommends |

## How a run can end

Each run ends in one of these ways. The table above has a row for each of them.

- **It worked:** merged, report posted, or nothing to change.
- **It waits for you:** waits for approval to merge, to merge with a part missing, or to push.
- **The change has a problem:** fix rounds used up, merge refused, conflicts with its base, or base not merged in.
- **The check or the review has a problem:** check not finished, check could not run, the main branch fails the same check, or review gave no verdict.
- **Your project's own command has a problem:** the `Before a lane` command failed.
- **The agent has a problem:** writer could not do it, writer stopped early, too many handoffs, or agent not signed in.
- **Something else happened:** GitHub lost, or stopped.

## Git

Pushboat keeps a bare copy of your repository in `projects/<owner>__<name>`, in its settings folder. Each lane is a clone of that copy, and its push address is not a real address. All the work that needs a sign-in happens in the bare copy. Pushboat also looks there to find out what a change touches, because it does not trust what an agent says about that.

Pushboat does not use your own git settings. Before it uses git in a lane, it writes the git settings of that lane again. It also turns off hooks, file watchers and signatures.

## Where things are in the repository

You can find these things here:

| What | Where |
| --- | --- |
| The design | `docs/design.md` |
| The decisions, with a number and a reason for each | `docs/decisions/` |
| The format of the release file | `docs/release-file.md` |
| The tests | `tests/`. Run them with `python3 tests/run.py` |
| What is new in each version | `CHANGELOG.md` |
| How to change Pushboat | `CONTRIBUTING.md` |

## Credits and license

Pushboat is under the MIT license, copyright 2026 Patrick Raymond. It uses work and ideas from these projects:

- **pstack.** The default instructions for a writer are in `pushboat/prompts/method.md`. We wrote them for Pushboat, with ideas from pstack. pstack is under the MIT license, copyright 2026 Lauren Tan and Michael Denyer.
- **Arc UI.** The look of the page comes from Arc UI: its type sizes, spaces, corners, shadows, motion, grays and the shapes of its controls. Arc UI is under the MIT license, copyright 2026 Elia Kuratli.
- **Inter and Geist.** These are the two fonts of the page. We did not change them. They are under the SIL Open Font License 1.1, and each license file is next to its font.
- **minitart.** We read its documentation as an example of complete and honest pages. Pushboat does not use its code or its text.

The full text of each license is in `THIRD-PARTY.md`.

Pushboat does not install any other library. It uses programs that are already on your Mac or that you installed: git, GitHub's command-line tool, Claude Code and, if you want it, Tailscale. It also uses these programs from macOS: `sandbox-exec`, `launchctl`, `security`, `osascript`, `caffeinate`, `lsof`, `ps`, `sysctl`, `vm_stat`, `system_profiler`, `openssl`, `curl`, `sh`, `bash` and `open`.
