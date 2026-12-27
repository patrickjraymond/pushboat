# Your first issue

An agent reads your issue and your code. It cannot ask you a question while it works, so write what you want to see.

## Write the issue

An issue has up to four parts. GitHub Issues and Linear use the same parts.

| Part | What you write | Do you need it? |
| --- | --- | --- |
| Goal | What must be true when the work is done | Recommended. Without it, the first sentence is the goal |
| Done when | What a person can see or run to know that the work is done | Only in strict mode |
| Where | The files, screens or pages that the issue is about, if you know them | No |
| How to check | The command to run, or the steps to follow | No |

Each part can be a heading or a line of bold text. You can also start a line with a label, such as `Goal:`. On GitHub, setup can add an issue form with a box for each part.

If an issue has no Goal part, Pushboat uses the first sentence as the goal. Strict mode is off in a new install. To turn it on, set `strict` to `true` in the settings file. [Your data](your-data.md) tells you where that file is.

Keep one issue to one change that you can read in a few minutes.

If two issues name the same file under Where, Pushboat runs one after the other. This prevents a conflict. Files that most changes touch, such as `package.json` and `README.md`, do not count.

## A good issue

```markdown
### Goal

The sightings list shows the newest sighting first.

### Done when

A new sighting shows at the top of the list. `npm test` passes, with one new test for the order.

### Where

src/list/sort.js
```

It says what changes for the person who uses the project. It also says how to prove that the change works.

## A weak issue

```markdown
The list is wrong. Please fix it.
```

Pushboat can start this issue, because the first sentence counts as the goal. But the agent must guess which list and what is wrong.

## An issue that Pushboat does not start

```markdown
Blocked by #41

Expected size: 900 lines, 12 files
```

This issue has three problems:

- In GitHub Issues, it waits for issue #41 to merge. In Linear, set a **Blocked by** relation.
- It has no goal.
- It plans more than 600 lines or 25 files, so you must split it. A size line is optional.

If someone cancels the issue in front, Pushboat asks you before it starts the one that waits. On GitHub, this works only with a "Blocked by" link in the sidebar of the issue. A line of text is not enough.

The list of issues and the **Queue** page show one reason at a time. [When something is stuck](when-stuck.md) lists each reason and what to do.

## Start it

Is this your first one? [Start with a coordinator chat](coordinator.md) beside Pushboat.

Choose the issue on the page and press **Start**. [Using the page](using-the-page.md) shows the list and how to take an issue back.

You can also mark the issue in your tracker:

- **In GitHub Issues,** add the `ready` label. You need write access to the repository.
- **In Linear,** move the issue to the **Ready** status. [Integrations](integrations.md) shows the steps.

If someone without that right changes the text later, the issue waits for a new mark.

No issues yet? The page shows **Copy the prompt**. Paste that prompt into your coding agent, and it helps you write them.

## Get help with your issues

[The issue skill](issue-skill.md) writes issues with you and examines the ones that you have. It is optional, and it works in Claude Code, Codex and other coding agents.

## What happens next

1. **Write.** An agent works in its lane, which is its own copy of your project. It commits the change and writes a short report.
2. **Publish.** Pushboat adds the newest main branch to the change. It pushes the branch and opens a pull request from the agents' own GitHub name.
3. **Check.** Pushboat waits for your checks on GitHub, or it runs your check command.
4. **Review.** A second agent reads the change and compares it with each heading of your issue. If GitHub runs your checks, the review runs at the same time.
5. **Merge.** Pushboat asks you first, if your setting says so. Then the finished change goes into [the merge line](merging.md#the-merge-line). There, Pushboat tests it with the newest main branch and merges it.

If the check fails or the review stops the change, one agent looks for the cause. Then another agent corrects it. That agent also gets each smaller fault that the review proved, and each missing part. An issue gets two fix rounds by itself. Your answer to a question can allow one more. After the merge, Pushboat closes the issue and deletes the branch.

If the project already does what the issue asks, Pushboat closes the issue as completed and merges nothing.

## Ask for a report instead of a change

Add the `report` label to the issue. The agent writes its answer as a comment and changes no code. Then the page asks if the report is enough.

## See one issue before it merges

Add the label `ask-me` to the issue. Pushboat then asks you before that merge, also with **Do not ask me**.

## Choose the model for one issue

In a new install, Sonnet writes the code and Opus reviews it. Opus also does the fix rounds. In Linear, Opus also writes each issue with an estimate of 3 points or more. To choose the writer for one issue, add the label `opus` or `sonnet`. You can change the other models in **Settings**, **Agents**.

To choose the reviewer's model by issue, add rows to `reviewers` in `settings.json`. A row has the same form as the rows in `writers`:

```json
"reviewers": [{"when": "label:sonnet", "model": "sonnet"}]
```

The first row that matches decides. If Pushboat cannot read a row, the checkup says so.
