# When something is stuck

If something does not move, look in two places first.

The first place is the checkup. It is in the **This Mac** view, and you can also run it in Terminal:

```sh
pushboat check
```

The second place is the record of steps. This command shows the last 20 things that Pushboat did, with the newest at the bottom:

```sh
tail -n 20 ~/Library/Application\ Support/Pushboat/record.tsv
```

If you need more detail, open `job.log` in the same folder. It is Pushboat's own log.

## The page says that work is on hold

| You see | Why | What to do |
| --- | --- | --- |
| "GitHub is not answering." | GitHub or Linear does not answer, or it asked Pushboat to slow down | Usually, you do not have to do anything. Pushboat tries again every 2 minutes and then continues |
| "Sign in again on this Mac." | A sign-in does not work any more. The card tells you which one: `gh`, the agents' GitHub App, Linear or Claude Code | Sign in again with that tool. Pushboat then continues |
| "Claude's 5-hour limit is reached." | An agent reached the limit | Wait. The lanes continue when the limit resets |
| "New work has stopped for this week." | You used the weekly share that you set | Wait until the week resets, or increase the share in Settings |
| "The disk is nearly full." | Less than 15 GB is free | Open **This Mac** and press **Clean up**, or make space yourself |

## A ready ticket does not start

Look in the Queue, under Waiting. You see one reason next to each ticket.

| Reason | What to do |
| --- | --- |
| "Marked ready by someone without write access" | A person with write access must read the ticket, remove the `ready` label and add it again |
| "Changed after it was marked ready by someone without write access" | Do the same |
| "Not moved to ready by a member of the Linear workspace" | A member who is not a guest must read the ticket, move it out of the ready state, and move it back |
| "Has no goal line, so nobody could tell when it is done" | Add a Goal part to the ticket |
| "Has no Done-when line" | Strict mode is on. Add a Done when part |
| "Planned at … lines, so it needs to be split first" | Split the ticket, or write a smaller number in the size line |
| "Waits for #… to merge" | Wait for the other ticket, or remove the block |
| "Carries the needs-you label" | Press **Start it**, or remove the label |
| "Could not start: The project has no check: add one to .pushboat/check.md or on GitHub" | Add a check. [Your project's rules](project-rules.md) shows you how |
| "Could not start: The agents have no GitHub identity" | Open setup and press **Create it** or **Install it** |
| "Could not start: Less than 15 GB is free on the disk" | Make more space |

If you have a free lane but all ready tickets wait, you see the card "Every waiting ticket needs something first."

## A ticket stopped

When a ticket stops, Pushboat tries the usual fix for that problem. If the ticket is still stuck, Pushboat starts one investigation. After that, it asks you. The text in the Queue and in the panel of the ticket starts with "Stopped:".

| You see | Why | What happens next |
| --- | --- | --- |
| "fix rounds used up" | The change still fails its check or its review after two fix rounds | Pushboat investigates and then asks you. Your answer allows one more round |
| "merge refused" and a message from GitHub | GitHub did not allow the merge. The cause can be a branch rule, a required review or a required check | Pushboat investigates and then asks you. Change the rule on GitHub, or merge the pull request yourself |
| "check not finished after 120 minutes" | Your check took too long | Pushboat runs it again |
| "check could not run" | Pushboat did not find the command, or something interrupted the check three times | Pushboat runs it again. If more than one ticket has the same problem, you get one question for all of them |
| "review gave no verdict" | The reviewer stopped before it gave its result | Pushboat runs the review again |
| "conflicts with its base" | The change and the main branch edit the same lines | A writer merges the main branch and corrects the conflict |
| "writer stopped early" | The writer crashed three times | Pushboat runs it again |
| "too many handoffs" | The ticket needed more than three new writers | Pushboat investigates. The ticket is probably too big |
| "over its time" | There was no pull request after the time limit | Pushboat investigates. It usually asks "Split … into smaller tickets?" |
| "agent not signed in" | Claude Code asked for a sign-in | Run `claude` in Terminal and sign in |
| "Its pull request was closed" | Someone closed the pull request without a merge | Pushboat asks "Drop …?" |
| "Its last run was cut off" | The Mac restarted, or something stopped the run | Pushboat runs it again. It keeps all the work in the lane |

If a change edits a GitHub workflow, Pushboat pushes it with your own sign-in after you say yes. If GitHub refuses that push, the ticket tells you to push the branch yourself from Pushboat's copy of the repository. The usual cause is that your `gh` sign-in does not have permission to write workflow files.

## A button does not work

| You see | Why |
| --- | --- |
| "Pushboat is not answering" | Pushboat does not run. See the next section |
| "The page could not tell who sent that, so nothing was changed." | Your browser runs in a different Mac account than Pushboat, or macOS did not tell Pushboat who sent the request |
| "An agent may not press the owner's buttons, so nothing was changed." | An agent or a check sent the request |
| "This page opens only for its owner." | A different person opened the page through Tailscale |
| "This works only on the Mac that runs it." | You cannot do setup from your phone |
| "That was already done." | You pressed **Undo** after Pushboat acted on your answer |
| "Stop the running tickets first." | You cannot change the repository, the source of the tickets or the Linear team while a ticket is in work |

## Pushboat does not run

```sh
pushboat status
```

| It prints | What to do |
| --- | --- |
| "Pushboat is not set up to run. Run pushboat setup." | Run `pushboat setup` |
| "Pushboat is stopped. Run pushboat start." | Run `pushboat start` |
| "Pushboat keeps failing to start." and the end of its log | Read the log. The usual cause is another program that uses port 4870 |
| "Pushboat is running and does not answer." | Stop Pushboat and start it again |

If Pushboat did not run for more than 15 minutes, you see the notification "Pushboat was not running" when it starts again. You do not see it if the Mac was asleep or if you stopped Pushboat yourself.

Your agents and checks continue while Pushboat is down. When it starts again, it finds them and continues.

## The checkup shows a warning

| Warning | When you see it | What to do |
| --- | --- | --- |
| "Memory has been nearly full for … minutes" | More than seven eighths of the memory was full for 30 minutes while a lane was running | Press the button that lowers the number of lanes |
| "The processor has been pinned for … minutes" | The processor was at 90% or more for 30 minutes while a lane was running | Press the button that lowers the number of lanes |
| "… GB sits in old lane folders" | Free lanes contain more than 5 GB | Press **Clean up** |
| "This Mac can fall asleep during a run" | The Mac slept in the last day while a lane was running | Press **Keep it awake** |
| "Some tickets are too big" | In the last 7 days, three tickets had too many handoffs or reached the time limit | Write smaller tickets, or split them |
| "Changes need more fix rounds than the week before" | Pushboat compares two weeks that have five tickets or more each | Write a clearer Done when part in your tickets |
| "Lane folders sit under Desktop" (or Documents, Downloads) | macOS can block a background job from these folders | Move the lane folders. [Commands](commands.md) shows you how |
