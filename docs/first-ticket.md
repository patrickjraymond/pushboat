# Your first ticket

Pushboat works best with small tickets that say what the result must be. This page shows you how to write one, and what happens after you mark it as ready.

## Write the ticket

A ticket has up to four parts. They work the same way in GitHub Issues and in Linear, because Pushboat reads them from the text of the ticket.

| Part | What you write | Do you need it? |
| --- | --- | --- |
| Goal | What must be true when the work is done, in one or two sentences | Yes |
| Done when | What a person can see or run to know that the work is done | Only in strict mode |
| Where | The files, screens or pages that the ticket is about, if you know them | No |
| How to check | The command to run, or the steps to follow | No |

Each part can be a heading or a line of bold text. You can also start a line with a label, such as `Goal:`. On GitHub, setup adds a ticket form that has a box for each part.

If a ticket has no Goal part, Pushboat uses the first sentence of the ticket as the goal. In strict mode, a ticket must also have a Done when part. Strict mode is off in a new install. To turn it on, change `strict` in the settings file.

## A ticket that Pushboat starts

```markdown
### Goal

The sightings list shows the newest sighting first.

### Done when

Opening the list after adding a sighting shows it at the top. `npm test` passes, with one new test for the order.

### Where

src/list/sort.js
```

This is a good ticket because it says what changes for the user. It also tells the agent how to prove that the change works.

## A ticket that Pushboat does not start

```markdown
Blocked by #41

Expected size: 900 lines, 12 files
```

You can see this ticket in the Queue, under Waiting, with one reason next to it. This ticket has three problems, and Pushboat shows them one at a time, in this order:

1. The ticket waits for #41 to merge.
2. The ticket has no goal, so nobody can tell when the work is done.
3. The ticket plans 900 lines, which is too big. The limit is 600 lines or 25 files, so you must split it. You do not have to write a size line, but Pushboat reads it if you do.

A ready ticket also waits if it has the `needs-you` label, or if a person without write access marked it as ready or edited it later.

## Mark the ticket as ready

**In GitHub Issues,** add the `ready` label. Pushboat accepts the label only from a person who has write access to the repository. If a person without write access then changes the title or the text, the ticket stops. To start it again, a person with write access must remove the label and add it again.

**In Linear,** move the ticket to the state that you chose in setup. Linear tickets get fewer safety checks, and [Integrations](integrations.md) explains the difference.

Pushboat reads your tickets every 2 minutes. If a lane is free, the ticket starts soon after that.

## What happens next

1. **Write.** Pushboat makes a new lane for the ticket. The branch name is `pushboat/` and the number of the ticket. Pushboat adds the `in-progress` label and starts an agent, which this documentation calls the writer. The writer gets the ticket, your project's rules and the check command. It commits the change and writes a short report.
2. **Publish.** Pushboat looks at what changed, pushes the branch and opens a pull request. The pull request has a link to the ticket and the report from the writer. It comes from the agents' own GitHub identity, not from you.
3. **Check.** If GitHub runs checks on your pull requests, Pushboat waits for them. If there are none, or none starts in 8 minutes, Pushboat runs your check command in the lane.
4. **Review.** A second agent, the reviewer, reads the change. If it finds a problem, it must run something to prove it. Only a serious problem with proof can stop the change.
5. **Merge.** Pushboat merges one ticket at a time. If the main branch changed, Pushboat merges it into the ticket's branch and runs the check again. Then it merges the pull request, or it asks you first. You choose this in Settings.

If the check fails or the reviewer stops the change, a writer gets the failure and tries to correct it. This is called a fix round. A ticket gets two fix rounds at most.

After the merge, Pushboat closes the ticket and deletes the branch.

## Ask for a report instead of a change

Sometimes you want an answer and not new code. Add the `report` label to the ticket. The agent then writes its answer as a comment on the ticket and does not change any code. When it is done, the page asks "Is the report on … enough?"

## Which model does the work

In a new install, Sonnet writes the code and Opus reviews it. Opus also does the fix rounds. You can change the models in **Settings**, on the **Agents** tab.

To choose the writer for one ticket only, add the label `opus` or `sonnet` to it. The label also applies to the fix rounds of that ticket.
