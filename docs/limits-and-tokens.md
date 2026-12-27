# Limits and tokens

Pushboat stops by itself when it reaches a limit of your Claude plan, your disk or your time. For a Claude limit, a full disk or a lost connection, the sentence at the top of **Overview** says so.

## When Pushboat stops by itself

| What happens | What Pushboat does | When it continues |
| --- | --- | --- |
| Claude says that its 5-hour or weekly limit is reached | The lanes hold | At the reset time. If Claude gives none, after one hour |
| GitHub or Linear does not answer | The lanes hold | Pushboat tries again every 2 minutes |
| GitHub starts no test for your changes in 10 minutes, and your project has no test command of its own | The changes wait, and no agent starts for them. You get one notification that says what to look at. Pushboat asks GitHub again after an hour | When GitHub starts a test |
| A status that your branch rules require does not come in 30 minutes after the tests | The change waits, the others merge before it, and you get one notification with the name of the status | When the status comes |
| The disk with the lanes is not connected | Nothing starts. A turn that stops because of this does not count | When the disk is back |
| Less than 15 GB of disk space is free | It removes the working copies that no issue uses. If that is not enough, no agent and no check starts. You get one notification | When there is enough space |
| Claude refuses the sign-in | Nothing new starts. One issue tries again every 10 minutes | When the sign-in works again |
| A writer has no pull request after the time limit, which is 90 minutes on a new install | It stops the writer, saves the work and looks for the cause. It can ask you to split the issue | By itself, or after you answer |
| A pull request is open, and the writer's time is one hour over the limit | The same | By itself, or after you answer |
| Your test command runs for more than 120 minutes on this Mac | It stops your command and runs it one more time. If it is late again, it looks for the cause | By itself, or after you answer |
| A writer's conversation is longer than 215,000 tokens | A new writer goes on from the saved work and a note. This can happen three times at most | By itself |
| A change fails its check or its review | One agent looks for the cause. Then a writer corrects it | By itself |
| A change still fails after two fix rounds | It does not start a third round. It starts an investigation | By itself, or after you answer |
| A review takes more than 90 minutes, and no build or test runs | It stops the review and starts a new one. With a build or a test, the limit is 180 minutes | By itself |
| A writer writes nothing for 30 minutes, and no build or test runs | It starts the writer again | By itself |

The time limit counts only the time that the writer works. To change it, open **Settings**, **Work**.

If many lanes build at the same time, each build is slower. So Pushboat tells the agents to start a long build through one line for all lanes. The number of tests at once, `checks`, sets how many run together.

## Your Claude limits

When an agent reaches a limit, Claude Code reports it and says when the limit resets. Pushboat then waits until that time. **Usage** shows the tokens of your project. It does not show how much of your plan is left.

## What Pushboat counts

Pushboat counts three kinds of tokens:

| Kind | What it is |
| --- | --- |
| New input | The text that the model reads for the first time. This includes the text that it writes to its cache |
| Re-read | The text that the model reads again from its cache in a later step |
| Written | The text that the model writes |

**In the lanes.** Pushboat saves the full output of each run and counts each message once. The number of written tokens in a single message is not correct, because Claude Code puts a placeholder there. Pushboat uses the total at the end of the run instead. That total also includes the helper models. If something interrupts a run, there is no total, so Pushboat keeps the smaller number from the messages.

**In your own chats.** Pushboat reads the logs of Claude Code in `~/.claude/projects`, for the last 31 days. It reads new lines each minute while the page is open. The rest of the time, it reads them each 10 minutes. Each message counts for the folder that the chat worked in at that moment. Work in a copy of your project's repository counts for the project. All other work in chats on this Mac is one separate number. So one chat can be in both numbers. [Your data](your-data.md) says what it keeps.

**In the smaller jobs.** Pushboat counts the investigation, the job that lines up work and Ask Claude as separate runs.

## What the numbers mean

| Number | What it shows |
| --- | --- |
| **Tokens**, on **Overview** | The tokens of this project in the time range: its agents, and the chats that worked in it. The line below shows the tokens of the other chats on this Mac. If there are none, it shows the share of the project's chats |
| **Other chats on this Mac**, on **Usage** | The tokens of all other chats. They are not in the numbers above, but they can use the same Claude limit |
| **By job** | **Writers**, **Reviewers** and **Chats**. The smaller jobs count with the writers. **Chats** are the ones that worked in this project, also a [coordinator chat](coordinator.md) |
| **By model**, **By kind** | The same tokens, split by model or by kind |
| **First try or again** | Writer tokens in three groups: **First try**, **Later tries** and **Stopped** |
| **Long runs** | Runs in three groups, by the longest conversation: **Under 50K**, **50K to 100K** and **Over 100K** |
| **Biggest chats**, **Biggest issues** | The five that used the most in this project |
| **By size of change** | Tokens and time of a typical issue, by the number of changed lines |

The "by weight" share on **What gets re-read** is an estimate. It counts a re-read token as much less than a new one.

**Worth changing** comes from fixed rules in the code. You see a tip only if it can save at least 3% of all re-read tokens, and three tips at most.

## Ask Claude about your usage

To get advice about your numbers, open **Usage**. Choose **By kind**, press **What gets re-read** and then press **Ask Claude**. Pushboat sends one request to the model for **Investigation**. It sends nothing until you press the button.

The request contains only counts of this project. It does not contain chat text, titles or code. To read the request first, press **See the question**. To use another model, press **Copy the question**.

## pushboat profile

To see your totals in Terminal, run this command. It works before setup.

```sh
pushboat profile --days 7
```

It shows your totals by kind and by model, and the titles of your biggest chats. It counts every chat on this Mac, so its numbers can be higher than on **Usage**. It writes no files. A line near the end counts the total a second time, so that you can compare.

For JSON, run this command:

```sh
pushboat profile --json
```
