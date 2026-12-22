# Using the page

The page is at `http://127.0.0.1:4870`. While you look at it, it updates every 5 seconds.

A control at the top of the page sets how far back the charts go. You can choose 3, 6, 12 or 24 hours. In History and Usage, you can also choose 7 or 30 days.

## The six views

| View | What it shows you | What you can do there |
| --- | --- | --- |
| Overview | One sentence that tells you how things are. Then five numbers: Lanes running, Merged, Start to merged, Checks passed first time, and Tokens. Below them, you see the questions for you, and then Lanes, This Mac, Disk space, Releases, Just happened, On deck, Parked, Tokens, Backlog, Release builds and Coming up | Answer a question, and undo your answer. Pause and resume. Start a parked ticket |
| Queue | The tickets that start next, in order. The tickets that wait, with one reason for each. The parked tickets and the backlog | Move a ticket to the front, park it, or start it |
| History | The finished tickets over time. For each ticket, you see the result, the steps, the time, the fixes, the lines and the tokens | Filter by result, search, and save the list as a spreadsheet |
| Usage | Your Claude allowance and where the tokens go: by job, model or kind, first try or again, long runs, biggest chats, biggest tickets, and size of change | Open "What gets re-read". Ask Claude about the numbers |
| This Mac | The processor, the memory and the heat. What each lane uses. The disk space and the checkup | Lower the number of lanes, clean up old files, or keep the Mac awake |
| Settings | General, Lanes and merging, Agents, Rules, and Connections | Change everything except the rules, which are files in your project |

You can click the name of a ticket anywhere on the page. A panel opens and shows what the ticket asks for, each step so far, its time, its fix rounds and its tokens. The panel also has buttons for the ticket, such as **Park** or **Stop it**.

To make the sidebar smaller, use the button at the bottom of it. The sidebar then shows only icons, and you see a name when you point at one. Your browser remembers your choice. On a phone, the views are in a bar at the bottom of the screen.

## The sentence at the top

The sentence at the top of Overview tells you what matters most at that moment. If more than one of these is true, you see the one that is higher in the table.

| You see | What it means |
| --- | --- |
| "2 questions for you." | Pushboat has two questions for you |
| "Paused." | You pressed **Pause**. The lanes finish their tickets, and then nothing new starts |
| "GitHub is not answering." | All lanes wait. Pushboat tries GitHub again every 2 minutes |
| "Claude's 5-hour limit is reached." or "Claude's weekly limit is reached." | All lanes wait until the limit resets. They keep their work |
| "New work has stopped for this week." | You used the weekly share that you set. Tickets that already started continue |
| "The disk is nearly full." | New tickets do not start. Tickets that already started continue |
| "… free and nothing can start." | You have free lanes and ready tickets, but each ticket waits for something. The Queue shows the reasons |
| "Nothing needs you." | The lanes are busy, and you do not have to do anything |
| "Nothing to do." | There are no ready tickets |

## Answer a question

Each question is on a card. The card has the question, one line that explains it, and the buttons. The first button is the answer that Pushboat recommends.

| Question | Why Pushboat asks | Buttons |
| --- | --- | --- |
| "Merge …?" | The change passed its check and its review | **Merge**, **Hold** |
| "Let … change what GitHub runs?" | The change edits `.github/workflows` or `.github/actions`. Pushboat did not push it yet | **Push it**, **Hold** |
| "Split … into smaller tickets?" | The ticket took longer than its time limit | **Split it**, **Run it again** |
| A question that comes from an investigation | Pushboat looked for the cause and needs your decision | **Do that**, **Run it again**, **Park** |
| "Drop …?" | Someone closed the pull request without a merge | **Drop it**, **Run it again** |
| "Is the report on … enough?" | The agent finished a report | **Close it**, **Run it again** |
| "Start … again?" | The ticket stopped two times for the same reason | **Run it again**, **Park** |

Sometimes one problem stops more than one ticket. For example, a sign-in can expire. You then get one card for all of those tickets, and you answer it once.

Pushboat also writes the question as a comment on the ticket and adds the `needs-you` label. If notifications are on, your Mac shows you a notification.

## Undo an answer

Pushboat waits 20 seconds before it acts on your answer. During that time, the card shows your choice and an **Undo** button. After a merge is done, you cannot undo it from the page.

## Pause the work

To pause, press **Pause** at the top of Overview or Queue. The lanes finish the tickets that they have, but no new tickets start until you press **Resume**.

To stop one agent, open its ticket and press **Stop it**. Pushboat waits 20 seconds, so that you can undo it, and then it stops the agent. To stop Pushboat and all its agents, run `pushboat stop --now` in Terminal. In both cases, Pushboat then commits the work of each writer, so you do not lose it.

## Park a ticket

If you do not want a ticket to start yet, press **Park**. Pushboat adds the `needs-you` label and moves the ticket to the Parked list, with the date. To put it back in the line, press **Start it**.

To move a ready ticket to the front of the line, press **Start next**.

If you press **Hold** on a merge question, Pushboat parks the ticket and leaves the pull request open.

## Settings

| Tab | Setting | In a new install |
| --- | --- | --- |
| General | Color: Green or Blue | Green |
| General | Look: System, Light or Dark. System uses the look of the device that you are on | System |
| General | Text size: Small, Standard, Large or Extra large. The rows, buttons and panels grow with the text | Small |
| General | Keep this Mac awake while a lane is running | Off |
| General | Tell me when something needs me | On |
| Lanes and merging | Tickets at once, from 1 to 8 | 2 |
| Lanes and merging | Checks at once, from 1 to 4 | 2 |
| Lanes and merging | Time limit for one ticket: 60 minutes, 90 minutes or 2 hours | 90 minutes |
| Lanes and merging | Goal from start to merged | 45 minutes |
| Lanes and merging | Weekly limit for new work: 70%, 80%, 90% or Use it all | 80% |
| Lanes and merging | Line up new work by itself | Off |
| Lanes and merging | Merging | Ask me every time |
| Agents | The agent and the model for the Writer, the Reviewer, Investigation and Lining up work | Claude Code for all four. Sonnet writes, and Opus does the other three jobs |

A few settings are not on the page. You change them in `settings.json`, in the settings folder. Stop Pushboat before you edit this file. It has these extra settings:

- strict tickets, and the labels that hold a ticket
- the number of fix rounds, and the size of a conversation before a new writer takes over
- the time limit for a check, and the minimum disk space
- the port, and the release workflow or file

## When Pushboat merges

| Choice | What Pushboat does |
| --- | --- |
| Ask me every time | It asks you before every merge |
| Ask me only when protected files change | It asks you if the change touches a protected file. It merges all other changes after they pass the check and the review |
| Merge by itself | It merges every change that passes, and this includes protected files. You cannot choose this for a public repository |

If your repository is public, Pushboat always asks you before it merges a change to a protected file. You can find the list of protected files in [Your project's rules](project-rules.md).

## Let Pushboat line up new work

If you turn this on, Pushboat can fill the queue from your backlog. When fewer than 3 tickets can start, it asks a model to read the backlog and to put related tickets into groups. Pushboat then creates up to 6 new ready tickets for those groups. It closes each old ticket that a new one covers, and it adds a comment that names the new ticket.

Pushboat does this at most every 30 minutes, and only if the backlog changed. It leaves out tickets that a person without write access wrote or edited. This setting is off in a new install.

## Watch a release build

Pushboat can show the steps of a release that your project builds. It can read a GitHub Actions workflow, which you name in the setting `release_workflow`. It can also read a JSON file that your own script writes, which you name in `release_file`. If you do not set either one, you do not see this section.

If a step of the workflow fails, a button lets you run the failed jobs again. GitHub shows that run in your name.

## Use it on your phone

All the views work on a phone, and you can do everything there except setup. [Integrations](integrations.md) tells you how to turn on phone access.
