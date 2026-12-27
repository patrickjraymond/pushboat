# How Pushboat is built

For people who change the code. What it does for its owner is in the README.

## Rules

- Python 3.11 or later, standard library only. The page is plain HTML, CSS and JavaScript with no build step.
- One process, one page. No model runs in the loop.
- `belt.py` decides, a world acts. The belt never calls a tracker, git or a model.
- What comes from outside is checked where it comes in: an issue's text, a file name, a model's answer, a request to the page. Behind that line the shapes in `shapes.py` are trusted.
- A step that can be cut off halfway can be run again and ends the same way.
- The name appears in one place, `pushboat/__init__.py`.
- Comments say why, in one line, only where the code cannot. A test says what a person would notice.

## The parts

| Part | What it does |
| --- | --- |
| `cli.py` | The seven commands: setup, start, stop, status, check, demo, profile |
| `program.py` | The one process: the sweep's clock, the readers and the page's server |
| `settings.py` | Settings, file places, and the project's rules from `.pushboat` |
| `belt.py` | The sweep, the next-step table `ROWS`, and `proof`: what shows that an issue does not stand still |
| `world.py`, `real.py` | The interface the belt talks to, and the real one |
| `ticket.py` | The four parts of an issue and the readiness check, the same for every tracker |
| `tracker/` | `github_issues.py` and `linear.py`, the same calls each |
| `github.py`, `host.py` | How GitHub is reached, and pull requests, checks, merges and release workflows |
| `lanes.py` | Work folders and Pushboat's own copy of the repository |
| `runner.py` | One issue from its start to the merge line |
| `line.py` | The merge line: what is tested together, and the merge |
| `agent.py` | Starts an agent, follows it and counts what it used |
| `sandbox.py` | What a run may touch, as rules that macOS keeps, and which processes are inside |
| `guard.py`, `handoff.py` | The two hooks an agent runs under |
| `history.py`, `usage.py`, `mac.py`, `profile.py` | The history file, what Usage counts, this Mac's readings, the read-only report |
| `health.py`, `setup.py`, `job.py`, `notify.py` | The checkup, first-time setup, the background job, Mac notifications |
| `peer.py` | Whether a change sent to the page came from an agent |
| `release.py` | The steps of a release the project builds itself |
| `page/` | `server.py`, `state.py` (what the page is given) and `static/` |
| `prompts/` | The words for agents and for the owner |
| `fakes/` | A made-up project, for the tests and the demo |

## The clock

`program.py` sweeps on one thread, so two sweeps cannot meet: every 30 seconds, at once when an agent or a check ends, and a second after a sweep that took a step, twenty times in a row at most. In each sweep the runner moves every issue it holds one step if that step is done, then the merge line takes its step, then the belt looks at every issue. GitHub and the tracker are read again after 2 minutes, or at once after Pushboat wrote to them. An answer is due 20 seconds after it was pressed, and the clock wakes for it. This Mac is read every 10 seconds and kept as one row for every 5 minutes. Claude Code's logs are read every minute while the page is open, else every 10 minutes, new lines only.

## One issue

The runner keeps one record for each issue that it took, in `lanes.json`, written after every step, so a restart of the program carries on where it was. An agent and a check run as processes of their own that outlive the program; each leaves its exit code in a file, written by a shell outside its sandbox. When one ends, whatever it left running is stopped.

`write` → `publish` → `check` → `review` → `merge`. When GitHub checks the project, `check` and `review` run at the same time. A failed check or a block goes to `cause`, where an agent only looks for the reason, then to `write` with the failure and that reason in hand, then to `publish` again.

What one step finds out about an issue is a point on one list in that record (`points.py`): a part that is not built (`part`), something that nobody looked at (`look`), a fault (`wrong`), or something that needs the yes of the owner (`yes`). Each later agent is given every point that is open, with its proof and what was last said about it, and answers for its number. A point leaves the list in five ways and in no other. It is `fixed` or `not so` when a reviewer looked and says so, or when the check passed for what the check found. In a project or a change without a review the word of the writer counts, but never for a yes. It is settled by the `owner`, who merged without it or said yes to it, and then nobody asks again. Or the merge settles it: a proven fault that did not block is `filed` as an issue in the backlog, five for one merge at most, and the rest is `told` in the pull request. A fault that has an open issue from an earlier merge gets that one. It is the same fault when it is in the same file, at most 10 lines away and not more severe, and when at least half of the longer words of its title are the same. Nothing merges with an open fault that blocks, or with an open part or yes. What the owner settled stays settled, also when they send the change back. A comment that asks for it after all reaches the agents, who are told that it counts more. When a repair changed nothing because its writer calls the fault no fault, one more review looks at the same commit. That happens one time for each issue, until the owner says something new, and the brief of a writer offers it only then. When that review still says so, a writer goes at once, because the cause was looked for already. The words of the last review stand behind the first ones, also in a question to the owner, because they say what is true now.

An open part goes back to a writer while there are fix rounds left. It does not when the last writer that named it said `open`: that writer cannot build it, so the owner decides. After the owner sent a change back, each writer does only what the owner asked for, what stops the merge, and the open parts. This ends when the owner says yes, or at the merge.

`read_report` in `brief.py` reads the report of a writer. What stands below a line of the form belongs to that line, up to the next line of the form or a heading: text, a list or a table. After a "none", and at the end of the report, only words that say that something is not built count. The hook at the end of the turn (`answer.py`) asks for each line that is missing or empty.

- **write.** Take a lane, put the brief together, start the writer. When it ends: a handoff note starts a fresh writer with the note (3 at most); no commit and a clean folder ends as `nothing`; a report issue ends as `report`.
- **publish.** Copy the lane's commits into Pushboat's own repository, look at what changed there, merge in the branch worked from when it moved, so that the check is of what goes in, push the branch, open the pull request or bring its text up to date. A change to what GitHub runs (`.github/workflows`, `.github/actions`) is not pushed before the owner says yes: GitHub runs those files as soon as they arrive. The agents' App may not write them at all, so after that yes this one push goes out under the owner's own sign-in.
- **check.** When the project has GitHub checks for pull requests, wait for them. When GitHub starts none for this change within 10 minutes, or the project has none, run the check command in the lane; it takes a turn, so at most `checks` run at once, and one that also waits for a lane is not before one that has its lane. A change that only GitHub works on holds no lane. GitHub starts no test for a change with a conflict, so such a change goes to a writer at once. A project with neither is refused at the start.
- **review.** A fresh agent is shown what the check printed when it passed on this commit, and the writer's long commands that began after the last change to a file. So it builds and tests only what nobody did. Its brief begins with the open points, and it looks at those first. It reads the change in the same lane and answers with three lists: its findings, what the change does beside the issue that the owner has to decide (`needs_yes`), and what else it does beside the issue (`not_asked`). Without them there is no verdict. It also answers for each heading of the issue, for each test that is gone, and for each screen that changed, with a picture. Only a finding with proof can block. The small files that show a fault are kept with it. When a file is too long to keep, no agent is told to run the command that needs it. The last list and the open points stand under this step on the page and on the merge card. Whatever the reviewer left in the folder is dropped.
- **merge.** The owner is asked first when the merge is theirs to make: the run ends as `approve`, before the change comes into the merge line, so nobody waits there for an answer. A yes stays good while nothing but main is added. A change that is reviewed, tested and asked about is finished. It gives its lane away and stands in the merge line, which the next part describes. The owner merges it, holds it, or sends it back: then a writer gets the comments on the issue with a note, and the change is checked and reviewed again. It asks once more before that change merges. Sending back is refused while there is no comment that the last writer was not given. At every setting it asks when a part of the issue is still open after its writers and its fix rounds (`approve part`), when the review's `needs_yes` is not empty, when the issue has the label `ask-me`, for the files with an owner in `CODEOWNERS`, for the project's own lines in `protected.txt`, and for the files in `FIXED` and `RIGHTS` in `settings.py`: Pushboat's rules, what GitHub runs, signing and permissions. The build scripts in `SCRIPTS` ask only when the project has no `CODEOWNERS` file. An Xcode project and a `package.json` ask only when a changed line holds a script or a package. The files in `PROTECTED` ask unless the setting is "Do not ask me". A line there that starts with `!` takes a file off every list but `FIXED`.

What a run read, printed and said stays in `runs/` for `keep_days`, 30 unless the owner chose another number, and is then removed. The history keeps the counts. It also counts the tokens of the owner's own chats. Each message of a chat counts for the folder in which it worked. In a copy of this project's repository it is the project's, and only a chat with such a message has a title. Of all others one number is kept for each five minutes, `x`, beside how long each conversation was and how far each log was read.

A run ends with one of `ENDINGS` in `shapes.py`, and the belt's table has a row for each. Every start, step and end is one line in `record.tsv`: time, who, issue, what.

## The merge line

A finished change is no work in a lane. `line.py` is the one place that tests and merges it. The line is no list of its own: it is the records in the phase `merge`, what the owner approved first and then as they came. `line.json` holds only the group under way. When that file is lost, a group is formed anew, and the pull request and the branch that nobody knows are taken away. Main is here the branch worked from (`main` in the settings): the repository's default one unless the owner chose another.

- **A look in each sweep.** A new commit sends a change back to its check and review. A conflict with main sends it to a writer in the same sweep (`git merge-tree`, which needs no folder). Something new that needs the owner ends its run with the question. A change that merged on GitHub ends as merged.
- **The group.** When the line is free it takes the first change, and then each next one that goes together with those before it, five at most. One that does not fit waits for the next group. One change alone is a group of one.
- **The test.** For one change, main goes into its own branch, and the test runs there. When main did not move since its last test, there is no second one. For two or more, Pushboat makes one commit of main and the changes, as the branch `pushboat-line/<number>` with a pull request of its own that names them. Their own branches are not touched, and nothing is forced. In a project that tests on this Mac the test runs in a folder that is kept for the line, beside the lanes. It takes the next free place, before the tests of the lanes.
- **The merge.** Only the tree that was tested goes in. When main moved, the group is given up and formed anew with the new main. A group merges with a merge commit, so its changes are then in main, and GitHub marks the pull request of each as merged. The issue ends then, and its branch goes away. An issue whose commit is in main ends as merged also when GitHub closed the issue first, as with "Closes #12" in a commit. One change alone merges in a way that the settings of the repository and the rules of the branch both allow.
- **A group that fails** says nothing of whose fault it is. Its changes are tested one at a time. The one that fails alone goes back to a writer with the log, and the others merge.
- **A step that fails** is tried three times in a row: the update with main, the push, the test and the merge each have a count of their own. Another step that works in between does not set it back. Then the issue ends with its question, or the group goes apart and its changes go one at a time.
- **No groups** in a project that allows no merge commits, nor after GitHub refused one for a rule of the branch, nor after two in a row that failed for nothing: each of their changes then passed and merged alone, as with a check that reads the title of the pull request. When the rules change, groups are tried again. A change to what GitHub runs goes alone, because the App may not push it. So does a change that GitHub would not merge by itself, as when a person asked for a change in it or closed its pull request: a group would carry it past that. GitHub is asked for that once more right before the merge.

A stop, a commit by somebody else or a mark that is taken off breaks the group up, and the others form a new one. Pause lets the line go on. Stop all stops everything in it but what the owner approved.

## No wait without a proof

`Belt.proof` answers for each issue what shows at this moment that it does not stand still. The belt acts on the answer, the page says its sentence, and the random days compare it with what really happens. There are six kinds:

| Kind | What shows it |
| --- | --- |
| `agent` | An agent that wrote something in the last 30 minutes, or waits for a command of its own that runs |
| `test` | A test for exactly this commit that is queued or runs, not older than `check_minutes`. On this Mac its process is there |
| `owner` | The owner has a question, or holds the issue |
| `other` | Another issue is before it, for a link, a lane, a place to test or the merge line. The belt knows that issue, or a person works on it as the tracker says. A circle is no proof |
| `hold` | Pause, a limit, no network, no room, or something that only GitHub or the owner can end |
| `moment` | Something that comes in a while, with the time at which that ends: 10 minutes for GitHub to start a test, 30 minutes for a status after the last test, 1 and 5 minutes of rest after a crash |

It is never read from a note. Each step of the runner and of the line returns what it found to wait for, and a step that finds nothing and changes nothing proves nothing. An error is no sign of life. When a run shows none at two looks in a row, its next step in `ROWS` comes at once.

**The belt acts on the front of a queue, and only on it.** An issue behind another one keeps its proof while that one has none, because the belt acts on that one. In the merge line only the first change can be without a proof.

**No agent is sent for a wait that no agent can end.** When GitHub started no test within 10 minutes, no later commit has one either, and there is no conflict, the change holds: "GitHub has started no test yet". When a later commit has a test, or the change touches what GitHub runs, or its commit says `[skip ci]`, the reason is in this change, or GitHub lost it. Then GitHub gets one empty commit to test. When that does not help, the table goes on.

**A hold for GitHub ends by itself, keeps no place, and is told each time.** GitHub can lose what it was sent, and nobody may be there. So a change that holds gets one empty commit an hour after its commit went out, then after two hours, four and so on, five at most in one run. It gets one at once when somebody stopped it and continued it. In the merge line, a change that GitHub keeps waiting goes behind all others (`aside` in `line.json`): one that GitHub does not keep waiting goes at once, and those that it does have turns of ten minutes. It is in no group then, and no second half hour is given to its status. After two hours without such a wait, the next one is a new one, with a new notice.

A status that the rules ask for and that nobody reported has not passed. Alone it counts as no test started. After the other tests the change waits for it, and after 30 minutes it holds, with the name of the status. A merge that GitHub refuses because a status "is expected", "is pending" or "is in progress" is tried again later. The owner gets one notice of each such hold for the whole project.

An issue that waits for one that nobody marked ready, or for one that waits for it, has no proof, and the owner is told one time. An issue that was taken back is no work until it is marked again, whatever is left of it on GitHub.

## Git and sign-ins

Whatever belongs to one repository is in a folder named for it, `projects/<owner>__<name>` in the settings folder: Pushboat's own bare copy, `repo.git`, where each issue stands (`lanes.json`, `held.json`, `belt.json`, `line.json`), the answers not yet acted on and what Pushboat filed. So nothing of one project is found while another is worked on, and who comes back finds the work of every issue. Its lanes are folders in `~/pushboat-lanes/<owner>__<name>.noindex`, or in `pushboat-lanes` at the top of another disk the owner chose (`lanes_folder`). macOS leaves a folder that ends in `.noindex` out of search. Only this Mac account can open that folder, unless the disk ignores who owns a file. A change of project waits for the sweep under way and removes the lanes of the last one, after the page asked. While that disk is not connected nothing starts, no step is taken and no folder is made: a folder of the same name would sit on the startup disk. A lane is a clone made from that copy, with no way to push: its push address is not an address. Everything that needs a sign-in (fetch from GitHub, push) happens in `repo.git` with hooks off and without the owner's own git settings, so nothing an agent writes into its own `.git` runs beside a sign-in. What changed is read there too, never from the lane's own word. What Pushboat does in a lane (git, reading a note, cleaning) runs in a sandbox with the lane and no network, at every level, and the lane's commits come to `repo.git` as one file.

A lane is given a clean environment: its home, a path, its language, and git settings that hold a name and nothing else. No GitHub token, no tracker key, no SSH agent. `GH_CONFIG_DIR` is an empty folder and `GIT_SSH_COMMAND` refuses. The check command runs in the same environment. An agent also gets the model's own sign-in; a check, which runs what an agent wrote, does not.

The setting `sandbox` says what an agent and a check are kept from: `off`, `light` or `hidden`. At `hidden` a run sees its lane, a new home in `.env` beside the lanes that is removed after it, the tools of the Mac, the folders in `also_read`, and the network without the page. `kits` opens named extras: `apple` for Swift and Xcode, `watch` for folder watching. At `light` it sees everything but the page, the settings folder and the sign-ins. In both the Keychain is closed, so Claude's token comes from Pushboat's own item there, `claude-token`, and no agent starts without one. Decision 6 has the reasons and what still gets through.

A new install starts at `hidden`. So does each other project, and one that becomes public: the extra folders are closed too, and the page says so when that closed anything. A settings file from before the sandbox has no such line: it stays `off`, and the page offers the choice until `sandbox_chosen` is true. Setup asks for Claude's own token when agents cannot use the Keychain and no API key is set. It tries the project's test command at the chosen level, in a new copy. When it fails there, the page asks before anything runs with less around it. After a yes it is tried without a sandbox, and then at `light`, so the page can offer the level where it passes. It never changes the level by itself. Settings, Agents has the levels, the folders and the kit, through the same `{"setup": {...}}` calls, so only the Mac itself may change them. A lower level is taken after the page said what it opens. `swift test`, `swift build` and `xcodebuild` start a sandbox of their own, which macOS refuses inside another, so setup offers the command with the options that turn it off. The kit for Apple apps goes on when a project with a `Package.swift`, an `.xcodeproj` or an `.xcworkspace` is chosen.

GitHub is reached in two ways. As the owner, through `gh api`, for reading, for issues and for labels; `gh` keeps the sign-in. As the agents' App, with a token made fresh for each push, pull request and merge. For the one call of git that needs it, the token is in a file in the settings folder that no other account can read, and that is closed to agents at `light` and `hidden`. It is not in git's environment, which a run at `light` can read. The App's key is a file only this Mac account can read.

## Who is trusted

An issue starts only when its ready mark was put there by someone with write access, and only with the text it had then: when someone without write access edited it afterwards, it waits until it is marked again. In Linear the mark is the move to the ready state, by an active member who is not a guest and not an integration. A state that is not named Ready takes that meaning only after the owner says so in setup. When a title or a description is changed after that by anyone else, the issue waits until a member moves it to ready again. With `linear_label` set, the Linear tracker gives only issues that carry that label, in any case, so the rest are never shown or written to; an issue a run was started on stays when it loses the label, as one moved out of the ready state does. GitHub is asked at each start of an issue, and once a day, whether the repository is public. One that became public asks before each merge again, and the page says so until the owner has read it. A branch named for an issue does not make the issue Pushboat's: without a ready mark or a run it is left alone. Comments reach a brief only from people with write access. What GitHub does not draw of an issue or a comment is left out of it: hidden comments, link definitions, footnotes that nothing names, words after a code block's language and invisible letters. The words that describe a picture or stand in an HTML tag still get through, so the raw text of a stranger's issue is worth a look. Everything a brief quotes is labeled as evidence.

The page's server listens on 127.0.0.1. It answers only when the request's `Host` is one it knows (so no other website can reach it under a name of its own), takes a change only with the header `X-Pushboat` and an `Origin` of its own, and answers a request that came through Tailscale only when Tailscale names the owner. A change through Tailscale is taken only when Tailscale says it came from another device: not from one of this Mac's own Tailscale addresses, which a program here can go out through, nor from a loopback address. When Tailscale does not say its addresses, it is refused. Reading is not. It has no call that runs a command or writes a rule. A refusal is one sentence of plain text.

An agent runs on the same Mac, so with the sandbox off it could press the page's buttons itself. The server looks up which process sent each change and refuses one that an agent or a check started. That stops an agent that wanders; a program that means to get round it can. The same is then true of the App's key file, the owner's `gh` sign-in and the Linear key, in either Mac account: a separate one keeps the owner's personal files out of reach, not what Pushboat itself holds.

## What the page is given

All times are seconds since 1970; `tz` is this Mac's offset in minutes, and the page writes every time with it. Tokens are plain numbers. Every issue key the page mentions is in `tickets`.

`GET /api/state`, every 2 seconds:

```
{ "now", "tz", "name", "repo", "demo": false, "situation": "", "situations": [],
  "paused": false,
  "hold": null | {"kind": "offline" | "limit" | "weekly" | "disk" | "lanes", "since", "until": null | time,
                    "after": "at 5:10 PM", "words": "GitHub is not answering.", "holds": true when running lanes hold too},
  "headline": {"case", "lead": "5 lanes running.", "rest": "2 questions for you."},
  "ages": [["Lanes", time], ["GitHub", time], ["Issues", time], ["Tokens", time]],
  "limit": 6, "running": the lanes that work, "merging": what is on its way to the merge without a lane, "checks": 2, "checking": 1,
  "questions": [{"id", "key": "926" | "", "head", "text", "buttons": [{"t": "Merge", "do": {...}, "main": true}],
                 "said": "" | "Merged", "undo": null | {...}}],
  "tickets": {"926": {"show": "#926", "title", "goal", "release", "url", "kind", "state": "Waiting for you to merge it",
                      "lane": null | 1.., "start", "end": null | time, "result": "" | "merged" | "stopped", "first": true,
                      "path": [{"k": "w" | "f" | "c" | "r" | "h", "a", "b": null | time, "slot": 1, "note": "By Sonnet"}],
                      "fixes", "lines", "tokens", "acts": [{"t": "Merge", "do": {...}, "main": true}]}},
  "queue": {"ready": [["935", since]], "waiting": [["937", why]], "parked": [["896", why]]},
  "tokens": [[at, writers, reviewers, chats of this project, other chats], ...],            five-minute rows, 24 hours
  "mac": {"cores": 10, "memory": 32, "fan": false, "each": [load of each core], "load": 1.9, "pressure": "high" | "fine",
          "now": row, "rows": [[at, cpuLanes, cpuChecks, cpuOther, memLanes, memChecks, memOther, heat 1..3, {"Lane 1": [cpu, mem]}], ...]},
  "disks": [{"name", "free", "total", "parts": [lanes, builds, other], "floor": 15}],       GB
  "releases": [{"name", "tokens", "cells": [["926", "m" | "w" | "q" | "s" | "o"], ...]}],
  "builds": [{"name", "when", "words", "steps": [{"t", "k": "yes" | "no" | "off" | "run", "took", "note", "do": null | {...}}]}],
  "backlog": [{"name", "n": [started, ready, backlog, not sorted]}],
  "soon": [["Urgent", "951"]],
  "open": [{"key", "show", "title", "release", "url", "priority", "stop": why an agent cannot do it yet or "", "after": what it waits for}],
           the issues nobody marked ready, 300 at most
  "fresh": true until something was marked ready or started,
  "events": [[time, "926", "passed its review and waits for you"], ...],        newest first, 24 hours
  "version": "0.2.0", "build": the commit it was packed from, or "",        a page whose program became another one loads itself again
  "merged": {"seen": when the list of merges was opened last, "cleared": when it was emptied last, "new": how many since},        for the bell
  "health": [{"k": "yes" | "warn" | "no" | "mu", "w": "Good", "head", "text", "fix": "" | "Clean up", "do": null | {...}}],
  "settings": {every field the Settings view shows, "enough": {"lanes": 4, "checks": 2},
               "lane_disk": {"value": "" | a disk's name, "choices": [[value, words]]}},
  "roles": {"agents": ["Claude Code", "Codex"], "models": {"Claude Code": ["Opus", "Sonnet", "Haiku"], "Codex": ["Default"]}},
  "agents": [{"k", "w", "head", "text"}], "rules": [{"head", "text", "file"}], "connections": [{"k", "w", "head", "text", "phone": true | false on the one line with a switch}],
  "newest": {"version": the newest one that can be installed, or "", "at": when it was read, "newer" than this one, "hidden": the owner put it off, "command"} }
```

A button may carry `{"go": "queue"}` instead, which only changes the view, or `{"go": "settings", "tab": "agents"}` for one part of Settings. Every share in the usage answer is a whole percent.

A `do` is sent back as it is: `POST /api/do` with that object. The page never builds one for an issue or a fix itself. Every `POST` answers with the new state.

| `do` | What it does |
| --- | --- |
| `{"answer": word, "key"}` | One of `ANSWERS` for an issue. Taken back by `{"undo": key}` until it is due |
| `{"ready": [keys]}` | Marks these open issues ready, 50 at most, at once. Refused when an agent cannot do one of them yet |
| `{"take": [keys]}` | Takes the ready mark off. Refused for an issue with an agent's work in it, except to undo a start |
| `{"throw": key}` | Takes the mark off, closes the pull request and forgets the work. The page asks first |
| `{"refresh": true}` | GitHub and the issues are read again now. The answer comes when they are, after 15 seconds at most |
| `{"newest": "look"}` | The number of the newest version is read now. The program does it once a day by itself, unless `updates` is off |
| `{"later": version}` | No card for this version any more. The next one has its own |
| `{"pause": true}` | Nothing new starts. `false` resumes |
| `{"stop_all": true}` | Pauses, and the next sweep stops every issue, also in the merge line, before it asks GitHub anything. Only what the owner approved still merges. Their work is saved, and they go on after a resume. The page asks first |
| `{"seen": "merged"}` | The owner opened the list of what merged, so the bell counts from now, on every device |
| `{"clear": "merged"}` | Empties that list, on every device. History keeps every merge |
| `{"set": {name: value}}` | One or more settings. `lanes_disk` takes a disk's name from `lane_disk.choices`, never a folder |
| `{"fix": name}` | A checkup's button: `clean`, `awake`, `lanes` |
| `{"broke": key, "is": true}` | The owner says that this merge broke something, or with `false` that it did not |
| `{"rerun": id}` | A failed release step again |
| `{"setup": {...}}` | One answer or action on the setup page |

`GET /api/history?days=7` gives `{"days": [{"at", "merged", "stopped", "typical"}], "tickets": [ticket rows, newest first, 500 at most]}`; the page asks only for 7 or 30 days, 24 hours are in the state. `GET /api/history.csv` is the spreadsheet. `GET /api/setup` is the setup page's state.

`GET /api/usage?hours=12`:

```
{ "hours", "total": of this project, its agents and its chats. All below is too, "others": tokens of the other chats on this Mac,
  "limits": [{"name": "5-hour limit", "from", "resets", "used": 43, "points": [[time, percent]], "reached": null | time}],
  "bins": [{"a", "b", "job": [chats, reviewers, writers], "model": {"Opus": n, ...}, "kind": [reread, new input, written]}],
  "models": [{"model", "job", "who": "w" | "r" | "c", "runs", "tokens"}],
  "tries": [{"tokens", "runs"} x 3]         first try, later tries, stopped
  "long": [{"runs", "tokens", "typical"} x 3]       under 50K, 50K to 100K, over 100K; typical in minutes
  "chats": [{"id", "title", "tokens", "peak", "resets", "reread": share, "all": tokens in its whole life}],
  "chatTokens", "chatNote": "" | "Pushboat runs in its own Mac account, so your chats are not counted here.",
  "big": [{"key", "title", "times", "tokens"}],
  "sizes": [{"label", "merged", "tokens", "minutes"}],
  "reread": {"tokens", "share", "weight", "chats": tokens, "lanes": tokens, "sources": [{"name", "note", "chats", "lanes"}],
             "tips": [{"share", "head", "text", "link": "" | "rules"}], "question": [lines]},
  "grow": {chat id: {"sizes": [thousands at each step], "cuts": [steps after a summary], "saved": tokens, "cut": share, "starts": n}} }
```

`POST /api/ask {"hours": 12}` sends the question's counts to the agent set for investigation, with no tools, and answers `{"answers": [{"head", "text"}]}`.

## The page's code

Classic scripts under one name, `PB`, so the exported demo also opens from a folder. `h` builds HTML from a template and escapes everything it is given; `PB.raw` marks what `h` already built. A view is a function from the state to HTML. `PB.paint` writes that HTML over the old by changing only what differs, so a bar that grows is the same bar and its transition runs. Events are caught once, on the page's root, by `data-` names. No inline handler, no outside address, no `innerHTML` with text from the state.

The look is Arc UI's, written out as plain CSS in `style.css`. Colors stand once, light and dark side by side in `light-dark()`, so System needs no script. Text size is the root font size: whatever holds words is in `rem`, only hairlines, rings and shadows are in `px`. The page folds in container conditions, where `rem` is the page's own, so larger text folds sooner; in `@media` it would not. The stylesheet alone decides when it is a phone and says so in `--fold`, which `PB.narrow` reads. A number that does not fit its block wraps to a second line that is out of sight, so no width is guessed. What cannot be known before drawing is measured right after, in `PB.settle`: where the highlight stands under a chosen button, and which time labels would crowd each other.

The choices of color, look and text size are written into the page's first tag as it is served, so it never starts in one and jumps to another. Whether the sidebar is open belongs to the screen, so the browser keeps that and the program does not know it.

Every press answers in its own place, as in Arc UI's action button and form field. The button shows a ring while it waits, then a check and one word for 2.4 seconds, at the same width: a word that has no room is left out. A reason takes the line that already explains the control, in red, until the next press, and what was typed stays. A switch, a list and a choice show their new value and nothing more. `PB.send` does this for all of them, so a new button needs nothing. A key's field shows dots but is no password field, because a browser offers to keep what goes into one.

`tests/ask_linear.py` asks Linear itself, with no key, whether it understands each question that Pushboat sends. Run it before a release and after a change to a question: the made-up Linear in the tests cannot know.

## The demo

`fakes/birdlist.py` makes the project `larkspur/birdlist`: its day, its month, its chats and its Mac, from fixed numbers, so it is the same every time. `fakes/situations.py` puts the six situations into real belt, history and settings files and asks `page/state.py` and `usage.py` for what the page would be given. `pushboat demo --export <folder>` writes that beside the page's own files; `demo.js` answers the page's calls from it. `pushboat demo` serves the same export on this Mac.
