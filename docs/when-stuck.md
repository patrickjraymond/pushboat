# When something is stuck

Start with the two places that say what happened.

The checkup, on **This Mac** or from Terminal. It exits with 1 when a line says something is broken:

```sh
pushboat check
```

The step record. One line for every step Pushboat took, newest last:

```sh
tail -n 20 ~/Library/Application\ Support/Pushboat/record.tsv
```

The program's own log is `job.log` in the same folder.

## The page says something is holding

| You see | Why | What to do |
| --- | --- | --- |
| "GitHub is not answering." | No answer from GitHub or the tracker, or GitHub asked Pushboat to slow down | Usually nothing. It is asked again every 2 minutes and work carries on by itself |
| "Sign in again on this Mac." | A sign-in was refused. The card names which: `gh`, the agents' GitHub App, Linear or Claude Code | Sign in again with that tool. Work carries on by itself |
| "Claude's 5-hour limit is reached." | A run met the limit | Nothing. Lanes go on at the reset |
| "New work has stopped for this week." | The weekly share you set is used | Wait for the reset, or raise the share in Settings |
| "The disk is nearly full." | Less than 15 GB is free | **This Mac**, **Clean up**, or free space yourself |

## A ready ticket does not start

Its one reason is in the Queue, under Waiting.

| Reason | What to do |
| --- | --- |
| "Marked ready by someone without write access" | Someone with write access removes the `ready` label and adds it again, after reading the ticket |
| "Changed after it was marked ready by someone without write access" | The same |
| "Not moved to ready by a member of the Linear workspace" | A member who is not a guest moves it out of the ready state and back, after reading it |
| "Has no goal line, so nobody could tell when it is done" | Add a Goal part |
| "Has no Done-when line" | Strict mode is on. Add a Done when part |
| "Planned at … lines, so it needs to be split first" | Split it, or lower the size line |
| "Waits for #… to merge" | Nothing, or remove the block |
| "Carries the needs-you label" | Press **Start it**, or remove the label |
| "Could not start: The project has no check: add one to .pushboat/check.md or on GitHub" | Add the check. See [Your project's rules](project-rules.md) |
| "Could not start: The agents have no GitHub identity" | Open setup and press **Create it** or **Install it** |
| "Could not start: Less than 15 GB is free on the disk" | Free space |

A lane that is free while every ready ticket waits shows the card "Every waiting ticket needs something first."

## A ticket stopped

Pushboat first takes the next step from its table, then runs one investigation, and only then asks you. What you see in the Queue or on the ticket's panel starts with "Stopped:".

| You see | Why | What happens next |
| --- | --- | --- |
| "fix rounds used up" | The change failed its check or review after two fix rounds | An investigation, then a question. Your answer grants one more round |
| "merge refused" and GitHub's words | GitHub would not merge: a branch rule, a required review, a failed required check | An investigation, then a question. Fix the rule on GitHub or merge by hand |
| "check not finished after 120 minutes" | Your check ran too long | It runs again |
| "check could not run" | The command was not found, the project lost its check command, or the check was cut off three times | It runs again. If the cause is the same for several tickets, they share one question |
| "review gave no verdict" | The reviewer ended without its list of findings | It runs again |
| "conflicts with its base" | The change and the main branch touch the same lines | A writer is told to merge the main branch in and settle it |
| "writer stopped early" | The writer crashed three times | It runs again |
| "too many handoffs" | The ticket needed more than three fresh writers | An investigation. The ticket is probably too big |
| "over its time" | No pull request after the time limit | An investigation, then usually "Split … into smaller tickets?" |
| "agent not signed in" | Claude Code asked to sign in | Run `claude` in Terminal and sign in |
| "Its pull request was closed" | Someone closed it without merging | "Drop …?" |
| "Its last run was cut off" | The Mac restarted or the run was killed | It runs again. Committed and uncommitted work in the lane is kept |

A change that touches what GitHub runs is pushed under your own sign-in after your yes. If that push is refused, the ticket says to push the branch by hand from Pushboat's copy of the repository. The usual cause is that your `gh` sign-in may not write workflow files.

## The page will not take a click

| You see | Why |
| --- | --- |
| "Pushboat is not answering" | The program is not running. See the next section |
| "The page could not tell who sent that, so nothing was changed." | The browser runs in a different Mac account than Pushboat, or macOS did not say which process sent it |
| "An agent may not press the owner's buttons, so nothing was changed." | The click came from a process an agent or a check started. |
| "This page opens only for its owner." | Through Tailscale, as someone other than the owner |
| "This works only on the Mac that runs it." | Setup cannot be done from the phone |
| "That was already done." | Undo came after the answer was acted on |
| "Stop the running tickets first." | The repository, the tracker or the Linear team cannot change while a ticket is in work |

## Pushboat itself

```sh
pushboat status
```

| It prints | What to do |
| --- | --- |
| "Pushboat is not set up to run. Run pushboat setup." | Do that |
| "Pushboat is stopped. Run pushboat start." | Do that |
| "Pushboat keeps failing to start." and the end of its log | Read those lines. Another program on port 4870 is the usual cause |
| "Pushboat is running and does not answer." | Stop and start it |

If Pushboat was down for more than 15 minutes while the Mac was awake, and you had not stopped it, your Mac shows "Pushboat was not running" when it comes back.

Agents and checks are separate processes. They carry on while Pushboat is down, and it picks them up when it returns.

## The Mac

The checkup warns, each with what it has to see first.

| Line | It needs to see | Button |
| --- | --- | --- |
| "Memory has been nearly full for … minutes" | 30 minutes above seven eighths of the memory, with a lane running | Use fewer lanes |
| "The processor has been pinned for … minutes" | 30 minutes at 90% or more, with a lane running | Use fewer lanes |
| "… GB sits in old lane folders" | Over 5 GB in lanes nobody holds | Clean up |
| "This Mac can fall asleep during a run" | It slept in the last day while a lane was running | Keep it awake |
| "Some tickets are too big" | Three tickets in 7 days that needed handoffs or ran out of time | Split tickets like these |
| "Changes need more fix rounds than the week before" | Two weeks of five tickets or more | Make the done-when lines stricter |
| "Lane folders sit under Desktop" (or Documents, Downloads) | macOS can keep a background job out of those folders | Move them |

Next: [Commands](commands.md)
