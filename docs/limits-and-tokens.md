# Limits and tokens

Pushboat stops by itself when it reaches a limit of your Claude plan, your disk or your time. This page tells you when it stops and how it counts tokens.

## When Pushboat stops by itself

| What happens | What Pushboat does | When it continues |
| --- | --- | --- |
| A run reaches Claude's 5-hour or weekly limit | The lane waits. The other lanes also wait when they reach the limit, and no new tickets start. Pushboat commits the work that each writer did, and each lane keeps its ticket | At the reset time that the run reported. If it reported none, after one hour |
| You use the weekly share that you set, which is 80% in a new install | No new tickets start. Tickets that already started continue | When the week resets |
| GitHub or Linear does not answer, or asks Pushboat to slow down | All lanes wait | Pushboat tries again every 2 minutes |
| Less than 15 GB of disk space is free | No new tickets start | When there is enough space |
| A writer has no pull request after the time limit, which is 90 minutes in a new install | Pushboat stops the writer, commits and pushes its work, and starts an investigation. It can ask you to split the ticket | After you answer |
| A pull request is still open one hour after the time limit | The same | After you answer |
| A check runs for more than 120 minutes | Pushboat stops the check and runs it again | By itself |
| A writer's conversation is longer than 215,000 tokens | The writer commits its work, writes a note and stops. A new writer continues from the commits and the note. This can happen three times at most | By itself |
| A change still fails after two fix rounds | Pushboat does not start a third round. It starts an investigation, and then it asks you | Your answer allows one more round |
| A writer writes nothing for 30 minutes | Pushboat starts the writer again | By itself |

The time limit counts only the time that the writer works. It does not count the time when the Mac sleeps or the ticket waits.

The weekly share keeps part of your Claude plan free for your own chats. You can change it in **Settings**, on the **Lanes and merging** tab.

## How Pushboat knows your limits

When an agent runs, Claude Code reports how much of your limits you used and when they reset. Pushboat saves those numbers. It does not send extra requests to Claude to get them.

The Usage view has one chart for each limit that a run reported since the last reset. Some plans report only the weekly limit, and then you do not see a 5-hour chart. Your lanes still stop at the 5-hour limit, because the run that reaches it tells Pushboat.

## What Pushboat counts

Pushboat counts three kinds of tokens:

| Kind | What it is |
| --- | --- |
| New input | The text that the model reads for the first time. This includes the text that it writes to its cache |
| Re-read | The text that the model reads again from its cache in a later step |
| Written | The text that the model writes |

**In the lanes.** Pushboat saves the full output of each run and counts each message once. The number of written tokens in a single message is not correct, because Claude Code puts a placeholder there. Pushboat uses the total at the end of the run instead. That total also includes the helper models. If something interrupts a run, there is no total, so Pushboat keeps the smaller number from the messages.

**In your own chats.** Pushboat reads the logs of Claude Code in `~/.claude/projects`. It reads the new lines every minute while the page is open, and every 10 minutes when it is closed. It goes back 31 days. For each chat, it saves the title, the models, the size of each step, and the number of tokens for every 5 minutes. It does not save the text of your messages.

If Pushboat runs in a separate Mac account, it cannot see your chats. The Usage view tells you this.

**In the smaller jobs.** Pushboat counts the investigation, the lining up of work and Ask Claude as separate runs.

## What the numbers mean

| Number | How Pushboat calculates it |
| --- | --- |
| Tokens, in Overview | All the tokens in the time range. The line below it shows how much came from your own chats |
| By job | Writers, reviewers and chats. The smaller jobs are part of the writers' number |
| By kind | Re-read, new input and written |
| First try or again | The writer's runs in three groups: the first try, later tries, and tickets that did not merge |
| Long runs | The runs in three groups, by the most tokens that one step read: under 50K, 50K to 100K, and over 100K |
| What gets re-read | How much a conversation grew between two steps, and what made it grow |
| Shares | Whole percentages that add up to 100 |

Two numbers on the page are estimates. One is the number of lanes that "this Mac is enough for". The other is the "by weight" share on the re-read panel. It counts a re-read token as much cheaper than a new token or a written token.

The tips below "Worth changing" come from fixed rules in the code, not from a model. You see a tip only if it can save at least 3% of all re-read tokens. You see three tips at most, and each tip tells you what it assumes.

## Ask Claude about your usage

Ask Claude gives you advice about your numbers. Open **Usage**, choose **By kind** and press **What gets re-read**. Then press **Ask Claude**. Pushboat sends one request to the model that you chose for Investigation. It sends nothing until you press the button.

The request contains only counts. It does not contain chat text, titles or code. To read the request before you send it, press **See the question**. You can also copy it and give it to another model.

## pushboat profile

```sh
pushboat profile --days 7
```

This command reads the same Claude Code logs and prints your totals by kind and by model. It also prints the titles of your biggest chats and what Claude had to read again. It does not write any files, and you do not need to set up Pushboat first. The last line counts the total a second time in a simpler way, so you can see that the two numbers agree.

If you want the numbers as JSON, use this command:

```sh
pushboat profile --json
```

## The history file

Pushboat saves your history in one file, `history.db`. It contains every finished ticket and every run, with the tokens and the model. It also contains one reading of your Mac for every 5 minutes. To save the finished tickets as a spreadsheet, use the button in **History**.
