# Linear

Use the Linear connector of your coding agent. If there is no connector, give the person the text of each issue to paste. The result of `--rules` shows the team and the status that means ready. It also shows the label, if there is one.

## Read

The command `check_issue.py --tracker` reads the issues. If it cannot do this, use the connector. Read the open issues of that team, with their descriptions, comments and relations.

## Save

Save the issues in the sequence of the work. An issue that waits must have the key of the issue before it. For each issue, do these steps:

1. Use the first line of the file as the title, without `# `.
2. Use the remaining text as the description. Remove the `Labels` line and the `Blocked by` lines.
3. Select the status **Backlog**.
4. Add the labels of the `Labels` line. If a label is a priority, set the priority field of Linear.
5. If the result of `--rules` shows a label, add that label also. Without that label, Pushboat does not show the issue.

To change an issue that is there already, change its title and its description. Linear keeps the old text in the history of the issue.

## What waits for what

Set the relation **Blocked by** in Linear. Pushboat does not read a `Blocked by` line in the description of a Linear issue.

Pushboat reads this each time it looks at the tracker. It starts the issue only after all issues before it are complete.

- The person must mark all issues of the sequence as ready. If one issue is not ready, the issues after it wait.
- If the person cancels an issue, Pushboat asks before it starts the issues that wait for it.

## Priority and release

- The priority is a field of Linear.
- The release is a field of Linear, if the workspace has releases. If the workspace has no releases, do not write a release.

## The mark that only the person sets

Pushboat starts an issue when a member moves it to the status that means ready. Do not move an issue to that status. Do not change an issue that has that status or is in progress. Linear can identify your connector as an app. Then Pushboat waits until a member marks the issue again.
