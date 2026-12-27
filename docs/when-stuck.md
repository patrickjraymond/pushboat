# When something is stuck

Look in two places first. One is the checkup on the **This Mac** page. You can also run it in Terminal:

```sh
pushboat check
```

The other is the record of steps. This command shows the last 20 lines, with the newest at the bottom:

```sh
tail -n 20 ~/Library/Application\ Support/Pushboat/record.tsv
```

For more detail, open `job.log` in the same folder.

If you do not find the cause, open a [coordinator chat](coordinator.md). Its prompt tells it to look for the cause first, and then to suggest one change that prevents it.

## The page says that work is on hold

| You see | What to do |
| --- | --- |
| "GitHub is not answering." | Wait. Pushboat tries again every 2 minutes |
| "Sign in again on this Mac." | The card says which sign-in stopped. Sign in again |
| "Connect Linear with a key." | Open **Settings**, **Issues**. Beside **Linear’s key**, press **Use another** and paste a new key |
| "Claude’s 5-hour limit is reached." | Wait. The lanes continue when the limit resets |
| "Claude’s weekly limit is reached." | Wait until the limit resets |
| "The disk is nearly full." | Free space on your Mac. Pushboat already removed the working copies that no issue used. The issues continue when there is room |
| "The disk with the lanes is not connected." | Connect the disk. Pushboat then runs again what stopped |

## A ready issue does not start

Look on the **Queue** page. Each issue that waits shows its reason.

| Reason | What to do |
| --- | --- |
| "Marked ready by someone without write access" | A person with write access reads it, removes the `ready` label and adds it again |
| "Changed after it was marked ready by someone without write access" | Do the same |
| "Not moved to ready by a member of the Linear workspace" | A member who is not a guest moves it out of **Ready** and back |
| "Changed after it was marked ready, and not by a member of the Linear workspace" | Do the same |
| "Has no goal line, so nobody could tell when it is done" | Add a Goal part |
| "Has no Done-when line" | Strict mode is on. Add a Done when part |
| "Planned at … lines" or "… files, so it needs to be split first" | Split the issue |
| "Waits for #… to merge" | Wait for the other issue, or remove the block. If nobody marked the other issue as ready, you get a notification. Mark it as ready, or remove the block |
| The question "Start … without what was in front of it?" | Someone canceled the issue that it waited for. Press **Start it** if this one can work alone, or press **Hold** |
| "Carries the needs-you label" | Under **Parked**, press **Continue**, or remove the label |
| "Could not start: The project has no check" | [Add a check](project-rules.md) |
| "Could not start: The agents have no GitHub identity" | Run `pushboat setup` and press **Create it** or **Allow it** |
| "Could not start: Claude needs a token of its own" | Run `claude setup-token`. Give the token in **Settings**, **Agents** |
| "Waits for room on the disk" | Free more space. Less than 15 GB is free |
| "Could not start: macOS did not start a sandbox" | Read the rest of the message. Nothing runs without the sandbox |

An issue that did not start can also say "Waits for … , which changes the same files". You do nothing. It starts after the other one.

When lanes are free, **Overview** can say why and what would fill them. If issues in the queue need something from you, you also see "Waiting issues need something first."

## A finished change does not merge

A finished change waits in [the merge line](merging.md#the-merge-line). Its state says what it waits for.

| You see | What it means and what to do |
| --- | --- |
| "In the merge line, 2 are before it" | Wait. The changes before it merge first |
| "Being tested with #12 and #14, then merged" | Wait. The three changes are in one test |
| "Waits for a place to test" | Wait. Other tests use this Mac now |
| "Its last step failed, and is tried again" | Wait. After three failures in a row, Pushboat tests the changes of a group one at a time. For one change alone, it tries again or looks for the cause |
| "GitHub has started no test yet" | Look at GitHub. Actions can be off in the repository, you can have no minutes left, or GitHub can have an outage. The change goes on by itself when a test starts. Pushboat asks GitHub again after an hour |
| "GitHub waits for “…”" | Your branch rules require this status, and nothing reported it. Find out why the status does not come. If nothing reports it now, remove it from the rules |
| "GitHub keeps it waiting, so the others go first" | Do the same as in the two rows above. The other changes do not wait for this one |

Pushboat asks GitHub again after one hour, then after longer times, five times at most. To ask immediately, open the change, press **Stop it** and then **Continue**.

If you get the notification "Your main branch moves faster than your tests", other commits go into the main branch during each test. Pushboat merges when no commit comes in for the time of one test.

## A test fails only in the sandbox

Setup and **Settings** show "It did not pass" when your command fails. To learn if the sandbox is the cause, press **Try it once**. Your code then runs once with all your rights.

The program `ps` does not start in the sandbox, at **Files hidden** or at **Light**. If a script uses `ps` to find out if a program runs, the script gets no answer.

If the command passes at a lower level, the page offers that level. Read [Security](security.md) before you choose it. If the page shows "This command needs a small change", press **Use this command**.

## An issue stopped

Pushboat first tries the usual fix. If that fails, it starts one investigation. Then it asks you. If the cause was outside the issue, such as a lost sign-in, and it goes away, Pushboat removes the question and continues the issue.

If three issues stop in the same way within two hours, you get one notification. The cause is probably not in the issues.

| You see | Why | What happens next |
| --- | --- | --- |
| "fix rounds used up" | The change still fails after two fix rounds | An investigation. If that does not solve it, a question |
| "merge refused" | GitHub did not allow the merge, for example because of a branch rule | An investigation. If that does not solve it, a question. Change the rule, or merge on GitHub |
| "writer could not do it" | The writer made no change and did not finish | An investigation |
| "too many handoffs" | The issue needed more than three new writers | An investigation. The issue is probably too big |
| "over its time" | The time limit passed | An investigation. Pushboat usually asks to split the issue |
| "check not finished" | Your check took more than 120 minutes | Pushboat runs it again |
| "check could not run" | The command is missing, or something cut it off three times. On GitHub, the check ran out of time or someone canceled it, two times. GitHub can also have started no test for this change, two times | Pushboat runs it again |
| "the main branch fails the same check" | The main branch is broken, not this change | Pushboat makes one issue with the name "Repair" and your branch. The other issues wait for it |
| "the project's `Before a lane` command failed" | Your own command in `check.md` did not work | Pushboat tries it again. Then it asks you |
| "review gave no verdict" | The reviewer stopped before its result, or left out a part of it | Pushboat runs the review again |
| "conflicts with its base" | The change and the main branch edit the same lines | A writer corrects the conflict |
| "writer stopped early" | The writer crashed three times | Pushboat runs it again |
| "agent not signed in" | Claude refused the sign-in | Give a new token in **Settings**, **Agents**. At **Off**, run `claude` and sign in. Until then, nothing new starts. Pushboat tries one issue every 10 minutes |
| "Its pull request was closed" | Someone closed it without a merge | Pushboat asks if it can drop the issue |
| "Its last run was cut off" | The Mac restarted, or something stopped the run | Pushboat runs it again and keeps the work |

GitHub can refuse a push of a workflow file. The usual cause is that your `gh` sign-in cannot write workflow files. **History** then tells you to push the branch yourself.

## A button does not work

| You see | Why |
| --- | --- |
| "Pushboat is not answering" | Pushboat does not run. See the next section |
| "The page could not tell who sent that, so nothing was changed." | macOS did not say who sent the request, or your browser runs in a different Mac account |
| "An agent may not press the owner’s buttons, so nothing was changed." | An agent or a check sent the request |
| "This page opens only for its owner." | A different person opened the page through Tailscale |
| "This works only on the Mac that runs it." | You cannot do setup from your phone |
| "Write a comment on the issue that says what to change. Then press Send back." | Pushboat found no new comment that an agent can see |
| "That was already done." | You pressed **Undo** after Pushboat acted |
| "Connect the disk with the working copies first, or choose another place for them in Settings, Work." | You cannot change the project while that disk is not connected |
| "Stop the running issues first." | You cannot change the project, the tracker or the disk while an issue runs |

## Pushboat does not run

```sh
pushboat status
```

| It prints | What to do |
| --- | --- |
| "Pushboat is not set up to run. Run pushboat setup." | Run `pushboat setup` |
| "Pushboat is stopped. Run pushboat start." | Run `pushboat start` |
| "Pushboat keeps failing to start." | Read the last lines of its log. Make sure that no other program uses port 4870 |
| "Pushboat is running and does not answer." | Run `pushboat stop`, then `pushboat start` |

If `pushboat start` does not help, macOS can have the background job turned off. [Set it up](setup.md#leave-the-background-job-on) shows how to turn it on again.

Your agents and checks continue while Pushboat is down. When it starts again, it finds them.

## The checkup shows a warning

| Warning | What to do |
| --- | --- |
| "Memory has been nearly full" or "The processor has been pinned" | Press the button that lowers the number of lanes |
| "GB sits in old lane folders" | Press **Clean up** |
| "This Mac can fall asleep during a run" | Press **Keep it awake** |
| "Some issues are too big" | Write smaller issues |
| "Changes need more fix rounds than the week before" | Write a clearer Done when part |
| "The 5-hour limit" | Use fewer lanes, or a cheaper writer model |
| "A protection does not hold" | The guard or the sandbox did not refuse what it must refuse. No new issue starts. Run `pushboat stop` and `pushboat start`. If the line comes back, [report it](security.md#report-a-security-problem) |
| "A rule of the project says nothing" | Correct the line that it names in `.pushboat`. See [Your project's rules](project-rules.md) |
| "A row for models has a mistake" | Correct the row in `settings.json` |
| "GitHub's rules for … stop every merge" | The branch needs a person's approval, signed commits or a merge queue. Change the rule on GitHub. If it asks only for an approval, you can also approve each pull request there |
| "The last night's tests failed" | Look at the issue that Pushboat made for it |
| "The last night's tests did not finish" or "The night's tests did not run" | Run the command of `Every night:` yourself. Look at how long it takes and if it ends |
| "… could not be read 3 times" | The line says what went wrong. The rest of Pushboat continues |
| "Your GitHub sign-in reaches every repository you can" | Read [Integrations](integrations.md) |
| "Lane folders sit under Desktop", Documents or Downloads | Wait until no issue runs. Then set `PUSHBOAT_LANES` and run `pushboat start`. See [Commands](commands.md) |
