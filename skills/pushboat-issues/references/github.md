# GitHub Issues

Use `gh`, the command line tool of GitHub. Run it in the folder of the project. If `gh` has no sign-in, tell the person to run `gh auth login`. If the person cannot do this, give them the text of each issue to paste.

## Read

The command `check_issue.py --tracker` reads the issues. If it cannot do this, use these commands:

```bash
gh issue list --limit 200 --json number,title,labels,milestone,body
gh issue view 12 --comments
```

## Save

1. Save the issues in the sequence of the work. An issue that waits must have the number of the issue before it.
2. Use this command. It removes the title and the labels from the text.

   ```bash
   sed -e 1d -e '/^Labels:/d' 01-newest-first.md | gh issue create --title "The list shows the newest entry first" --label high --body-file -
   ```

3. If the file has no `Labels` line, do not use `--label`.
4. To change an issue that is there already, use `gh issue edit 12` in place of `gh issue create`. Use `--add-label` for a label.

GitHub keeps the old text in the history of the issue.

## What waits for what

Pushboat reads a line that starts with `Blocked by` and has the number of an open issue. Before you save an issue, replace the file name in that line with the number, for example `Blocked by #12`.

Pushboat reads this each time it looks at the tracker. It starts the issue only after all issues before it are complete.

- The person must mark all issues of the sequence as ready. If one issue is not ready, the issues after it wait.
- Also set the relation **Blocked by** in the sidebar of the issue. If the person then closes an issue as not planned, Pushboat asks before it starts the issues that wait for it. For a line in the text, Pushboat does not ask.

## Priority and release

- The priority is a label: `urgent`, `high`, `medium` or `low`. During setup, Pushboat makes these labels and the label `report`. If GitHub does not know a label, use `gh label create`.
- The release is a milestone, for example `--milestone "1.2"`.

## The mark that only the person sets

Pushboat starts an issue that has the label `ready`. Do not add the labels `ready`, `in-progress` and `needs-you`. Do not change an issue that has the label `ready` or `in-progress`.
