# Using the page

Open `http://127.0.0.1:4870` on the Mac that runs Pushboat. When issues run and all is well, the sentence at the top of **Overview** ends with "Nothing needs you."

If the page does not open, run `pushboat status` in Terminal. It shows the address, or it says why Pushboat does not run. The page reads the latest numbers every 2 seconds.

Six views are in the sidebar: **Overview**, **Queue**, **History**, **Usage**, **This Mac** and **Settings**. On a phone, they are in a bar at the bottom of the screen.

## Choose issues and start them

On a new install, **Overview** shows your open issues first. Later, the same list is on **Queue**, under **Open issues**.

1. Tick the issues that you want.
2. Press **Start**. The button shows the number of issues, for example **Start 2 issues**.

You see that the issues started. An **Undo** button stays on **Overview** for 20 seconds.

- You cannot tick a gray issue. The text beside it says why.
- To see one milestone or release only, choose it in the list above the issues.
- You can start 50 issues at a time. Issues wait in the queue until a lane is free.

If a new install has no open issue, the page gives you a prompt to copy. See [Your first issue](first-issue.md).

## Change what is in line

| Button | Where you find it | What it does |
| --- | --- | --- |
| **Start next** | **Queue** | Puts a ready issue first in line |
| **Take back** | **Queue** | Takes an issue out of the line before an agent works on it. It does not start again until you mark it as ready. **Take all … back** does this for all of them |
| **Park** | **Queue** | Holds an issue that an agent already worked on |
| **Continue** or **Start it** | **Queue** says **Continue**, **Overview** says **Start it** | Puts a parked issue back in the line. For a change that you hold, it asks about the merge again or builds the rest |
| **Throw away** | **Queue**, on a parked issue | Removes the work of the agent |

**Throw away** asks once more. Press **Yes, throw it away**. Pushboat then closes the pull request, deletes its branch and moves the issue back to the backlog. You lose that work.

A parked issue has the label `needs-you`.

## Answer a question

Questions are cards on **Overview**. The first button is the answer that Pushboat recommends.

| Question | Buttons |
| --- | --- |
| "Merge …?" | **Merge**, **Send back**, **Hold** |
| "Build the rest of … first?" | **Build the rest**, **Merge as it is**, **Hold** |
| "Let … change what GitHub runs?" | **Push it**, **Hold** |
| "Split … into smaller issues?" | **Split it**, **Run it again** |
| A question about the cause of a problem | **Do that**, **Run it again**, **Park** |
| "Drop …?", after someone closed the pull request | **Drop it**, **Run it again** |
| "Is the report on … enough?" | **Close it**, **Run it again** |
| "Start … again?" | **Run it again**, **Park** |
| "Start … without what was in front of it?", after someone canceled an issue that it waited for | **Hold**, **Start it** |

After you press a button, you have 20 seconds to press **Undo**. You cannot undo a merge from the page after that.

**Hold** parks the issue. If there is a pull request, it stays open. Before you press **Send back**, write a comment on the issue that says what you want changed.

A question about a merge is short. Press **Show details** to read what the agents wrote. [Merging](merging.md) says when Pushboat asks and what each answer does.

Pushboat also writes the question on the issue, and on the pull request it writes a comment that names you.

A question can go away without an answer. If its cause was outside the issue and is gone, the issue continues. If you put the issue back in ready yourself, Pushboat also continues it.

If **Tell me when something needs me** is on, your Mac shows a notification. At 6 PM you can get one more. It says how many issues merged and stopped in the last 24 hours, and how many wait for you.

## Pause and stop

- **Pause** lets the issues in the lanes finish and merge. Nothing new starts until you press **Resume**.
- **Stop all** stops all agents. In the card, press **Stop all** again, or press **Let them run**. Pushboat saves their work. Finished changes in [the merge line](merging.md#the-merge-line) stop too, but a change that you approved still merges. Press **Resume** to let the work go on.
- To stop one agent, click its issue and press **Stop it**. You have 20 seconds to **Undo**. The issue then waits under **Parked**.

To stop Pushboat itself, see [Commands](commands.md).

## The bell

The bell is beside the name in the sidebar. A red number shows the merges since you last opened it, on every device.

The list goes back 30 days. **Clear all** empties it, and **History** keeps every merge. Both show only the project that Pushboat works on now.

## Look at one issue

Click the name of an issue. A panel shows its state and buttons, for example "Being tested with #12 and #14, then merged". [When something is stuck](when-stuck.md#a-finished-change-does-not-merge) explains each state of a finished change. The panel also shows **What it asks for** and **What happened**, with the time, the fix rounds and the tokens.

If a merge caused a problem, open its issue and press **This broke something**. History counts it. If you change your mind, press **It broke nothing**.

## The views

Use **Time range** to set how far back the charts go. **History** and **Usage** also have 7 days and 30 days. **Refresh** reads GitHub and your issues again. If this takes more than 15 seconds, the page tells you so.

| View | What you see |
| --- | --- |
| **Overview** | The figures **Lanes running**, **Merged**, **Start to merged**, **Tests passed first time** and **Tokens**. Then your questions, the lanes, this Mac, the disks, the latest events and what is next |
| **Queue** | **Starts next**, **Open issues**, **Waiting** with the reason for each, **Parked** and **Backlog** |
| **History** | Finished issues, with filters and a search. **Merged with no help**, **Questions to you** and **Broke something** are about the last 20 merges. **Every step** shows up to 26 events from the last 24 hours. **Save as spreadsheet** saves a CSV file |
| **Usage** | Where the tokens of your project go. See [Limits and tokens](limits-and-tokens.md) |
| **This Mac** | **Processor, memory and heat**, **What uses it**, **Disk space** and **Checkup** |

A finished change holds no lane. **Lanes running** shows how many of them are on their way, for example "2 merging". Their tests are in rows under the lanes. The row **GitHub** has the tests that GitHub runs, and the row **Merge line** has the ones on this Mac.

When lanes are free, **Overview** can say why and what would fill them. For example: "3 lanes are free. Answer 2 questions, and 3 issues can start."

**Start to merged** does not include the time that an issue waited for you.

**Overview** also shows one line above the figures when **Do not ask me**, **Light** or **Off** is on. Press **Change this** to go to the setting.

If a newer version is ready, **Overview** shows a card with the command that installs it. **What is new** opens the changelog. **Not now** hides the card until the next version. See [Update and remove](update-and-remove.md).

The **Checkup** can show a button, for example **Clean up** or **Keep it awake**. **Clean up** removes the working copies that no issue uses.

## Settings

| Tab | What you set there | On a new install |
| --- | --- | --- |
| **General** | **Color**: Green or Blue | Green |
| **General** | **Look**: System, Light or Dark | System |
| **General** | **Text size**: Small, Standard, Large or Extra large | Small |
| **General** | **Keep this Mac awake**, while a lane is running | Off |
| **General** | **Tell me when something needs me** | On |
| **General** | **Tell me about a new version** | On |
| **Project** | **Repository** and **Branch** | The ones from setup |
| **Project** | The agents' name on GitHub, and how Pushboat tests a change | From setup |
| **Issues** | GitHub Issues or Linear. See [Integrations](integrations.md) | From setup |
| **Issues** | **Line up new work by itself** | Off |
| **Work** | **When should Pushboat ask you?** See [Merging](merging.md) | **Ask me before each change goes in** |
| **Work** | **Issues at the same time**, from 1 to 8 | 2 |
| **Work** | **Where should the working copies go?** You see it when your Mac has an external drive | The startup disk |
| **Work** | **Time limit for one issue**: 60 minutes, 90 minutes or 2 hours | 90 minutes |
| **Work** | **Goal from start to merged**: 30, 45, 60 or 90 minutes, or none | 45 minutes |
| **Work** | **Full record of each run**: 7, 30 or 90 days | 30 days |
| **Agents** | **Who does what**: the model for **Writer**, **Reviewer**, **Investigation** and **Lining up work** | Sonnet writes. Opus does the other three |
| **Agents** | **What agents can use**: **Files hidden**, **Light** or **Off**. See [Security](security.md) | **Files hidden** |
| **Connections** | **GitHub**, **Your phone** and **Mac account**. If your GitHub sign-in ended, press **Open setup** | **Your phone** is off |

At **Files hidden**, **What agents can use** has three more lines: folders that agents may read, **Apple apps** (experimental) for Swift and Xcode without the Simulator, and **Folder watching** (experimental) for tools that watch files. For a Swift or Xcode project, setup turns on **Apple apps** by itself.

**General** also shows **Version**, with the button **Look now**, which looks for a newer version immediately. It has links to the docs, to report a problem and to star Pushboat on GitHub. **Project** shows the rules of your project. You change them in files. See [Your project's rules](project-rules.md).

On a new install, Opus writes the next try after a failed test or review.

**Line up new work by itself** works when fewer than 3 issues can start. One model call groups issues from your backlog into at most 6 new ready issues. Pushboat closes the old ones with a comment. Agents start the new ones without a question to you. It does not read issues that a guest or an integration wrote.

## More settings in a file

Run `pushboat stop` before you edit `settings.json`. [Your data](your-data.md) says where it is. These settings are only in the file:

- `checks`: tests at once
- `fix_rounds`, `check_minutes`, `disk_floor_gb` and `port`
- `night_hour`: the hour from which the tests of `Every night:` run. It is 3 on a new install
- `day_hour`: the hour of the daily notification. It is 18 on a new install, and -1 turns it off
- `mention`: `false` stops the comment on the pull request that names you
- `file_faults`: `false` stops the new issues for faults that did not stop a merge
- `ask_labels`: the labels that make one issue ask before it merges. It is `["ask-me"]` on a new install
- `writers` and `reviewers`: which model takes which issue. See [Your first issue](first-issue.md)
- `release_workflow` or `release_file`: Pushboat then shows **Release builds** on **Overview**

Run `pushboat start` after the edit.

## Use it on your phone

Turn on **Your phone** in **Settings**, **Connections**. See [Integrations](integrations.md).

On a phone, you can answer questions and start issues. These things work only on the Mac: setup, the repository, the tests, the issue source and what agents can use.
