# Using the page

The page is at `http://127.0.0.1:4870`. It asks the program for fresh state every 5 seconds while it is in front.

One control at the top sets the time range for everything with a history: 3, 6, 12 or 24 hours. History and Usage add 7 and 30 days.

## The six views

| View | What it tells you | What you can do there |
| --- | --- | --- |
| Overview | One sentence on where things stand. Five figures: Lanes running, Merged, Start to merged, Checks passed first time, Tokens. Questions for you. Then Lanes, This Mac, Disk space, Releases, Just happened, On deck, Parked, Tokens, Backlog, Release builds and Coming up | Answer a question and undo it. Pause and resume. Start a parked ticket |
| Queue | Starts next, in order. Waiting, with the one reason for each ticket. Parked. Backlog | Start next, Park, Start it |
| History | Finished tickets over time. Each ticket with its result, steps, time, fixes, lines and tokens | Filter by result, search, save as a spreadsheet |
| Usage | Claude allowance. Tokens by job, model or kind. First try or again. Long runs. Biggest chats. Biggest tickets. By model and job. By size of change | Open "What gets re-read". Ask Claude |
| This Mac | Processor, memory and heat. What each lane uses. Disk space. The checkup | Use fewer lanes, Clean up, Keep it awake |
| Settings | General. Lanes and merging. Agents. Rules. Connections | Change all of it except the rules, which are files in your project |

Click a ticket's name anywhere to open its panel: its state, what it asks for, every step so far, its time, fix rounds and tokens, and the buttons that fit its state.

The sidebar closes to icons with the button at its bottom. An icon then shows its name when you point at it. Each browser remembers that for itself. On a phone the views are in a bar at the bottom.

## The sentence at the top

The first case that fits wins.

| You see | It means |
| --- | --- |
| "2 questions for you." | Tickets are waiting for your answer |
| "Paused." | You pressed Pause. Lanes finish their tickets, then nothing new starts |
| "GitHub is not answering." | Every lane holds until it answers. It is asked again every 2 minutes |
| "Claude's 5-hour limit is reached." or "Claude's weekly limit is reached." | Every lane holds its place and its work until the reset |
| "New work has stopped for this week." | The weekly share you set is used. Tickets already begun go on |
| "The disk is nearly full." | New tickets are refused. Tickets already begun go on |
| "… free and nothing can start." | Ready tickets wait, each for a reason the Queue shows |
| "Nothing needs you." | Lanes are running |
| "Nothing to do." | No ticket is ready |

## Answering

A question is a card with one sentence, one line of why, and its buttons. The first button is the recommended answer.

| Question | Buttons |
| --- | --- |
| "Merge …?" The ticket passed its check and review | **Merge**, **Hold** |
| "Let … change what GitHub runs?" The change touches `.github/workflows` or `.github/actions` and has not been pushed | **Push it**, **Hold** |
| "Split … into smaller tickets?" It ran past its time limit | **Split it**, **Run it again** |
| A question the investigation wrote, with its recommended answer | **Do that**, **Run it again**, **Park** |
| "Drop …?" Its pull request was closed without merging | **Drop it**, **Run it again** |
| "Is the report on … enough?" | **Close it**, **Run it again** |
| "Start … again?" It stopped the same way twice | **Run it again**, **Park** |

When several tickets stopped for one cause outside themselves, such as a sign-in that ran out, they share one card and one answer.

The same question is written as a comment on the ticket, and the ticket gets the `needs-you` label. If notifications are on, your Mac shows one.

## Undoing

An answer is acted on 20 seconds after you press it. Until then the card shows what you chose and an **Undo** button. A merge that has happened cannot be undone from the page.

## Pausing

**Pause** is at the top of Overview and Queue. Running lanes finish their tickets. Nothing new starts until you press **Resume**.

To stop the agents themselves, use the ticket's **Stop it** button, or `pushboat stop --now` for all of them. Their work is saved as a commit first.

## Parking

**Park** on a ticket puts the `needs-you` label on it and takes it out of the line. It stays under Parked with the day you parked it. **Start it** puts it back.

**Start next** moves a ready ticket to the front of the line.

**Hold** on a merge question keeps the pull request open and parks the ticket.

## Settings, with the value a new install starts with

| Tab | Setting | At first |
| --- | --- | --- |
| General | Color: Green or Blue | Green |
| General | Look: System, Light or Dark. System follows the device you are on | System |
| General | Text size: Small, Standard, Large or Extra large. Rows, buttons and panels grow with it | Small |
| General | Keep this Mac awake, only while a lane is running | Off |
| General | Tell me when something needs me | On |
| Lanes and merging | Tickets at once, 1 to 8 | 2 |
| Lanes and merging | Checks at once, 1 to 4 | 2 |
| Lanes and merging | Time limit for one ticket: 60 minutes, 90 minutes or 2 hours | 90 minutes |
| Lanes and merging | Goal from start to merged | 45 minutes |
| Lanes and merging | Weekly limit for new work: 70%, 80%, 90% or Use it all | 80% |
| Lanes and merging | Line up new work by itself | Off |
| Lanes and merging | Merging | Ask me every time |
| Agents | An agent and a model for the Writer, the Reviewer, Investigation and Lining up work | Claude Code. Sonnet writes, Opus does the rest |

Some settings have no control on the page and live in `settings.json` in the settings folder: strict tickets, the labels that hold a ticket, fix rounds, the handoff size, the check's time limit, the disk floor, the port, and the release workflow or file. Stop Pushboat before you edit that file.

## The three merging choices

| Choice | What it does |
| --- | --- |
| Ask me every time | Every merge is a question |
| Ask me only when protected files change | A change to a protected file is a question. Everything else merges once its check and review pass |
| Merge by itself | Every change that passes merges, protected files included. Not offered on a public repository |

On a public repository a change to a protected file always asks, whichever you pick. [Your project's rules](project-rules.md) lists the protected files.

## Line up new work by itself

Off at first. When it is on and fewer than 3 tickets can start, one model call with no tools reads your backlog, groups tickets that belong together and files up to 6 new ready tickets that cover them. The tickets it covered are closed with a comment that names the new one. It asks again at most every 30 minutes, and only when the backlog changed. Tickets written or edited by someone without write access are left out.

## Release builds

Pushboat can show the steps of a release your project builds itself: a GitHub Actions workflow named in the setting `release_workflow`, or a JSON file your own script writes, named in `release_file`. With neither, the section is not shown. A failed step of a workflow has a button that runs the failed jobs again, as you.

## On a phone

Every view has a phone layout. [Integrations](integrations.md) says how to turn on phone access. From the phone you can do everything except setup.

Next: [Your project's rules](project-rules.md)
