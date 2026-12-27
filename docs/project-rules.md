# Your project's rules

You tell Pushboat how to check a change and how its agents must work. You do this with plain files in a folder called `.pushboat`, at the top of your project. Each file is optional. If a file is missing, Pushboat uses its own default. A [coordinator chat](coordinator.md) can write the first ones with you.

Pushboat reads these files only from the branch that your changes start from. So a change cannot make the rule weaker that must judge it. A new rule applies after you merge it.

To see the rules in use, open **Settings**, **Project**, and find **This project’s rules**. The page does not edit these files. The one exception is the check: a test command that passes in setup writes `check.md`.

| File | Its name in Settings | What happens without it |
| --- | --- | --- |
| `never.txt` | What no agent may run | Only the commands that Pushboat refuses in every project |
| `check.md` | The check | Pushboat uses the checks on GitHub. If the project has none, no issue starts |
| `rules.md` | What agents must and must not do | The agents get no extra rules |
| `method.md` | How a writer works | The writer gets four short instructions: find the cause, prove it, make the smallest change and test the behavior |
| `review.md` | What gets reviewed | The reviewer reads each change and stops a serious fault |
| `protected.txt` | Always ask before merging | Pushboat uses the list in [What merges without a question](merging.md) |

If Pushboat cannot read one of your lines, the checkup on **This Mac** names it. A line can be in a list or in bold. A command can also be in a block below its line.

## check.md

Pushboat reads the lines in this section. You can use the rest of the file for notes to people.

```markdown
# The check

Before a merge: `npm test`
While working: `npm run test:quick`
```

If GitHub runs checks on your pull requests, those checks decide. Pushboat then runs `Before a merge` only if no check starts in 10 minutes. If GitHub runs no checks, this command decides.

The command must exit with 0. It runs in the lane with `/bin/sh -c`, at the same sandbox level as an agent. Pushboat stops it after 120 minutes.

`While working` is optional. It is a faster command for the writer and the reviewer. The writer always tests what it changed, and does not run the full command.

Make the check print only the failures. The next writer gets that output, so a short output saves tokens.

You can add these lines. Each one is optional.

| Line | What it does |
| --- | --- |
| `Every night: <command>` | Pushboat runs the command on the main branch after 3 AM. You can add more than one line |
| `Broken when: <words>, <words>` | If a failed check on this Mac printed one of these, Pushboat runs the check one more time. It sends no agent |
| `No check: *.md, docs` | A change that touches only these files needs no check |
| `Before a lane: <command>` | Pushboat runs the command in the lane before each agent and each check |
| `After a lane: <command>` | Pushboat runs the command in the lane after each agent and each check |

**The night's tests.** If the command fails, Pushboat runs it again. If it fails again, Pushboat looks for the merge that broke it. Then it creates one urgent issue, which starts without a question. If the Mac was asleep at 3 AM, the tests run when it wakes. One command can take 8 hours.

**Words that mean trouble with the Mac.** Pushboat already knows the usual ones, such as "no space left on device". Add the words that only your tools print.

**Files that need no check.** If GitHub starts a check for the change, Pushboat waits for it, also with this line. If GitHub starts none in 10 minutes, or skips every check, the change goes on without a check. Your command does not run.

If a branch rule on GitHub requires the check, GitHub does not merge a change without it. Do not use a path filter in a workflow that a branch rule requires.

**Commands around each run.** They run at the same sandbox level as the agent, and they do not get the Claude token. If `Before a lane` fails, no agent starts. Pushboat tries again, and asks you if that does not help.

## rules.md

Write what each agent must know about your project. Each writer and each reviewer gets the full text.

```markdown
Do not change files under vendor/.
Each new screen needs a test in tests/screens/.
Use the helpers in src/db/ and write no SQL outside that folder.
```

## method.md

Use this file if you want the writer to work in a different way. Only writers get this text.

```markdown
1. Read the test that fails before any other file.
2. Make the change in the smallest file that can hold it.
3. Run the quick check after each edit.
```

## review.md

Pushboat reads three lines of this file. The reviewer gets all of it.

```markdown
Reviews: every change
Blocks: S1, S2
No review: *.md
```

`Reviews: none` turns off the reviewer. It also turns off [the reviewer's list](merging.md).

`No review` is optional. A change that touches only these files gets no review, so it has no reviewer's list. If you marked three of the last 20 merges with **This broke something**, Pushboat reviews these files too.

`Blocks` lists the grades of fault that stop a change:

| Grade | What it means |
| --- | --- |
| S1 | A person's data is lost, or other people can see it |
| S2 | Something crashes, or a main function does not work |
| S3 | The output or the words are wrong, or the setup has a small problem |
| S4 | Any smaller problem |

The reviewer must prove each fault with a file, a line, a command and its output. If an S1 or S2 fault has no proof, the review does not count and runs again. An S3 or S4 fault without proof does not stop the change. A fault that was there before the change does not stop it, if the reviewer shows that.

If the change goes back to an agent for another reason, that agent also repairs the smaller faults that the review proved. If a proven fault is still open at the merge, Pushboat makes an issue for it. One change makes five of these issues at most, and the pull request names the other faults. If the same fault has an open issue already, it gets no second one.

The issue goes to your backlog. On a public repository, everyone can read it. [Security](security.md#who-can-start-work) shows how to stop these issues. It starts only if you mark it as ready, or if you turned on **Line up new work by itself**.

If the writer did not check something, the reviewer looks at that first. The reviewer does not repeat a check that passed. It runs the tests that the change adds or edits, if no run shows that they passed. If one of these tests fails, the change goes back to the writer. This is true for each `Blocks` line.

## protected.txt

Add the paths that you want to approve yourself. Write one path or pattern on each line.

```text
# anything about money
src/billing/**
**/*.sql
# we change this file often
!**/pom.xml
```

Use `**` to match folders. Upper case and lower case are the same. Pushboat ignores lines that start with `#`.

Your lines add to the default list. A line that starts with `!` takes a file off the list. You cannot take off `.pushboat/**` or `.github/**`.

Your added lines ask at each setting, also with **Do not ask me**.

## CODEOWNERS

`CODEOWNERS` is a file of GitHub. It says who owns which files. If your project has one, Pushboat reads it as your own list of important files:

- A file that has an owner asks at each setting.
- A build script without an owner is not on the list. Without `CODEOWNERS`, each build script is on it.
- A line for all files, such as `*`, does not count. If the file has only such lines, Pushboat works as if it is not there.

Pushboat looks in `.github/`, then at the top of the project, then in `docs/`. It uses the first file that it finds.

## never.txt

Write what no agent may run. Write one command or word on each line.

```text
make seed-production
scripts/reset-db.sh
```

Pushboat's guard refuses each command that contains one of your lines. An agent can still read such a file. The guard is not a wall. [Security](security.md) says why.

In every project, the guard also refuses these:

- the usual commands that publish or deploy, such as `npm publish` and `terraform apply`
- commands that stop programs by name, such as `killall`
- a command that deletes files at a place that the guard cannot read from the command

## Change the words that Pushboat uses

Pushboat has standard instructions for its agents and standard words for its questions. To change one, copy its file into `prompts/` in the settings folder. Keep the same file name, and edit the copy. If you copy `questions.toml`, a question about a merge shows your text and has no **Show details**. [Your data](your-data.md) tells you where the settings folder is.
