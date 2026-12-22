# Your first ticket

## The four parts

Pushboat reads these from the ticket's own text, so they work the same in GitHub Issues and in Linear.

| Part | What it says | Needed |
| --- | --- | --- |
| Goal | What should be true when this is done, in a sentence or two | Yes |
| Done when | What someone can see or run to tell that it is done | Only in strict mode |
| Where | The files, screens or pages it is about, if you know | No |
| How to check | The command to run or the steps to take | No |

Write each part as a heading, as a bold line, or as `Goal:` at the start of a line. The ticket form that setup adds to GitHub has the four boxes.

A ticket with no Goal part still starts: the first sentence of its text is taken as the goal. Strict mode, which also asks for Done when, is the setting `strict` in the settings file and is off at first.

## One that starts

```markdown
### Goal

The sightings list shows the newest sighting first.

### Done when

Opening the list after adding a sighting shows it at the top. `npm test` passes, with one new test for the order.

### Where

src/list/sort.js
```

It says what changes for someone using the project, and how anyone can tell.

## One that is sent back

```markdown
Blocked by #41

Expected size: 900 lines, 12 files
```

Pushboat does not start this one. The Queue lists it under Waiting with one reason. Here the reasons would be, in the order Pushboat checks them:

1. It waits for #41 to merge.
2. It has no goal line, so nobody could tell when it is done.
3. It is planned at 900 lines, so it needs to be split first. The ceiling is 600 lines or 25 files, and the size line is optional.

Other reasons a ready ticket waits: it carries the `needs-you` label, or its ready mark or a later edit came from someone without write access.

## Mark it ready

**GitHub Issues.** Add the `ready` label. The label counts only when a person with write access to the repository added it. If anyone without write access edits the title or the text afterwards, the ticket stops until someone with write access removes the label and adds it again.

**Linear.** Move the ticket to the state setup named as ready. See [Integrations](integrations.md) for what Linear does not check.

Pushboat reads the tickets every 2 minutes. When a lane is free, it takes the ticket at the sweep after that.

## From Ready to merged

1. **Write.** Pushboat makes a lane: a fresh clone of your repository on a branch named `pushboat/` and the ticket's number. It labels the ticket `in-progress` and starts the writer with the ticket, your project's rules and the check command. The writer commits and ends with a short report.
2. **Publish.** Pushboat copies the commits out of the lane, looks at what changed, pushes the branch and opens the pull request under the agents' own GitHub identity. The pull request's text is the ticket's link and the writer's report.
3. **Check.** If GitHub runs checks on your pull requests, Pushboat waits for them. If none starts within 8 minutes, or the project has none, it runs your check command in the lane.
4. **Review.** A fresh agent reads the change in the same lane and must prove each fault by running something. Only a proven, serious fault blocks.
5. **Merge.** One ticket at a time. If the main branch moved, it is merged in first and the check runs again. Then Pushboat merges, or asks you, by the setting you chose.

A failed check or a blocking review sends the change back to a writer with the failure in hand. That is a fix round, and there are two at most. After a merge Pushboat closes the ticket and deletes the branch.

## The two kinds of ticket

A change ends in a pull request. A ticket with the label `report` ends in a written answer posted on the ticket, with no code changed. The page then asks "Is the report on … enough?"

## What decides which model writes

The writer is Sonnet and the reviewer is Opus unless you change them in **Settings**, **Agents**. Two labels override the writer for one ticket: `opus` and `sonnet`. A fix round is written by Opus, unless one of those labels is on the ticket.

Next: [Using the page](using-the-page.md)
