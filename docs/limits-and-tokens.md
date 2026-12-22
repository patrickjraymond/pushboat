# Limits and tokens

## When it stops by itself

| What happens | What Pushboat does | When it goes on |
| --- | --- | --- |
| A run meets Claude's 5-hour or weekly limit | That lane holds, and each other lane holds as it meets the limit. Nothing new starts. A writer's work so far is committed, and each lane keeps its place | At the reset time the run reported. When none was reported, an hour later |
| The weekly share you set is used, 80% at first | New tickets stop. Tickets already begun go on | When the week resets |
| GitHub or the tracker does not answer, or asks to slow down | Every lane holds | It is asked again every 2 minutes |
| Less than 15 GB of disk is free | New tickets are refused | When there is room |
| A writer has no pull request after the time limit, 90 minutes at first | The writer is stopped, its work is committed and pushed, and an investigation runs. You may be asked whether to split the ticket | Your answer |
| A pull request is open and not merged an hour past the time limit | The same | Your answer |
| A check runs longer than 120 minutes | The check is stopped and run again | By itself |
| A writer's conversation passes 215,000 tokens | It is told to commit, write a handoff note and end. A fresh writer starts from the commits and the note. Three handoffs at most | By itself |
| A change still fails its check or review after two fix rounds | No third round. An investigation runs, then you are asked | Your answer grants one more round |
| A writer has written nothing for 30 minutes | It is started again | By itself |

Only time spent writing counts toward a ticket's time limit. Time asleep, on hold or waiting in line does not.

The weekly share exists so that agents do not use up the allowance you want for your own chats. Set it in **Settings**, **Lanes and merging**.

## Where the limit readings come from

Each agent run reports how much of Claude's limits is used and when they reset. Pushboat keeps those readings. It asks Claude nothing extra.

The Usage view draws one chart for each limit a run has reported since that limit last reset. Some plans report only the weekly limit. Then the 5-hour chart is left out, and nothing is drawn in its place. A 5-hour limit that is reached still holds the lanes, because the run that meets it says so.

## What is counted

Tokens are counted in three kinds:

| Kind | What it is |
| --- | --- |
| New input | What the model reads for the first time, including what is written to its cache |
| Re-read | What the model reads again from its cache on a later step |
| Written | What the model writes |

**Lanes.** Every run writes its stream to a transcript file. Pushboat counts each message once. The written count on a single message in that stream is a placeholder, so the written total is taken from the run's final result line, which also covers helper models the run used. A run that was cut off has no result line and keeps the smaller per-message count.

**Your own chats.** Pushboat reads Claude Code's logs under `~/.claude/projects`, new lines only, every minute while the page is open and every 10 minutes otherwise. It goes back 31 days. From a chat it keeps the sizes of its messages, when they were sent, which model answered, and the chat's title. It keeps no message text.

If Pushboat runs in a separate Mac account, it cannot see your chats, and the Usage view says so in one line.

**The investigation, lining up work and Ask Claude** are counted as their own runs.

## What the figures mean

| Figure | How it is worked out |
| --- | --- |
| Tokens, on Overview | Everything counted in the time range. The line under it is the share that was your own chats |
| By job | Writers, reviewers and chats. The smaller calls count with the writers |
| By kind | Re-read, new input, written |
| First try or again | Writer runs on a ticket's first try, on later tries, and on tickets that never merged |
| Long runs | Runs grouped by the most any one step read: under 50K, 50K to 100K, over 100K |
| What gets re-read | How much a conversation grew between two steps, credited to what was added there |
| Shares | Whole percents that add up to 100 |

Two things on the page are rules of thumb, not measurements: the number of lanes "this Mac is enough for", and the "by weight" share on the re-reading panel, which weighs a re-read token far below a new or written one.

The tips under "Worth changing" are rules in code, never a model. A tip shows only when it is worth at least 3% of all re-reading, three at most, and each says what it assumes.

## Ask Claude

On the Usage view, **Ask Claude** sends one request, only when you click it. It goes to the model set for Investigation, with no tools. What is sent is the list of counts shown above the button, as sentences of numbers, and nothing else: no chat text, no titles, no code. You can read it first, or copy it for another model.

## pushboat profile

```sh
pushboat profile --days 7
```

It reads the same Claude Code logs and prints totals by kind and model, your biggest chats by title, and where re-reading came from. It writes nothing and needs no setup. Its last line is a second, plain count of the same total, so you can see the two agree.

```sh
pushboat profile --json
```

The same numbers as JSON.

## The history file

Every finished ticket, every run with its tokens and model, and a reading of this Mac for every 5 minutes are rows in one file, `history.db`. **History** has a button that saves the finished tickets as a spreadsheet.

Next: [Security](security.md)
