# Start with a coordinator chat

You can run Pushboat without a chat. At the start, run one beside it anyway. The chat learns your project with you, watches the first issues, and helps you correct what holds them up. You learn what Pushboat does by itself.

This costs tokens, and most of them go in the first days. That is the right time to spend them. Each problem that the chat finds becomes a rule, a better issue or a setting, so it does not come back. When your backlog moves without the chat, close it.

## What the chat does for you

| When | What it does |
| --- | --- |
| Before the first issue | It reads your project, its tests and its checks on GitHub. It writes the first [rules for your project](project-rules.md) with you |
| When you look at your backlog | It finds issues that say too little, that are too large, or that change the same files. It suggests which ones go first |
| During the first issues | It follows each one from **Start** to the merge. It tells you how long each step took, and what held it up |
| When something stops | It looks for the cause: the text of the issue, a test, a missing rule, this Mac, or Pushboat |
| After a merge | It compares the change with what the issue asked for. If there is something to see, it opens your app and looks |
| When you know your project better | It suggests settings: how many lanes, the time limit, the model for each job, and when Pushboat asks you |
| When Pushboat has a fault | It writes the report, and you send it |

The chat does not start issues, merge, or change your settings. You do that on the page. It also does not write code for an issue that is in work, because two agents in the same files hold each other up.

## Which model to use

| | The first days, and causes that nobody finds | Daily watching |
| --- | --- | --- |
| Claude Code | Opus | Sonnet |
| Claude Code with [pstack](https://github.com/cursor/plugins/tree/main/pstack) | Opus, with `/poteto-mode` on the first line of the prompt | Sonnet, without it |
| Another coding agent | Its strongest model | A smaller model |

You do not need pstack. If you have it, its mode gives the chat a method for finding causes, which helps in the first days. For watching, it is more than you need.

## The starter prompt

Open your coding agent in the folder of your project, and paste this:

```text
You are the coordinator for this project while I learn to trust Pushboat.
Pushboat is a Mac app that takes issues from ready to merged. It starts the
agents, runs the tests, gets a review and merges. Do not do its work. Watch,
find causes, and help me improve this project's rules and issues, until I do
not need you any more.

START
1. Read this project: the README, how it is tested, what GitHub checks on a
   pull request, and the folder .pushboat, if it exists.
2. Read https://pushboat.dev/project-rules.html and
   https://pushboat.dev/first-issue.html.
3. Run `pushboat status` and `pushboat check`. Tell me what is not ready.
4. Look at my issues. If you have the pushboat-issues skill, use it. Tell me
   which three to start with, the smallest and safest one first, and why.

FOR EACH ISSUE THAT I START
- Follow it on GitHub and with `pushboat status`. Tell me when it merged, when
  it needs me, or when it stands still.
- When something stops or a review sends it back, find the cause before you
  suggest anything. Say which it is: the text of the issue, a test, a missing
  rule, this Mac, or Pushboat.
- After a merge, compare the change with the issue. Tell me what is missing
  and what nobody asked for.
- When a problem can come back, suggest one change that prevents it: a line for
  a file in .pushboat, a better issue, or a setting. Show it to me first.

TO WAIT, run this in the background. It ends when something changes. Do not
look in any other way, because each look costs tokens.
  s=$(pushboat status)
  while [ "$s" = "$(pushboat status)" ]; do sleep 60; done
  pushboat status

RULES
- Do not start issues, merge, or change Pushboat's settings. I do that.
- Do not change files that an open issue changes.
- Ask me one question at a time, in plain words, with your recommendation.
- At the end of each day, tell me in five lines: what merged, what needed help
  and why, what we changed so that it does not come back, what is still open,
  and if I still need you.

Begin with step 1.
```

## From the first issue to no chat

1. **Start one small issue, alone.** Leave the setting at **Ask me before each change goes in**. Read what the chat says about it before you press **Merge**.
2. **Let more issues run.** The chat compares each change with its issue. With each problem, your rules and issues get better.
3. **Ask less.** When you press **Merge** several times in a row and the chat found nothing, open **Settings**, **Work**. Choose **Ask me only for important files**.
4. **Look at History.** **Merged with no help** counts the last 20 merges that had no question for you. When it is most of them, and the daily reports have nothing new, close the chat.

What the chat learned stays in your rules and issues. Open a new chat for a new project, or after a large change to your tests. Also open one when an issue stops and you do not know why.

## What the chat costs

If you open the chat in the folder of your project, its tokens show on **Usage** as **Chats**. Look at **By job** for some days. The share of the chats gets smaller, and the writers and reviewers take over.

Start a new chat each day. A long chat reads its own history again at each step, and that is where the tokens go.
