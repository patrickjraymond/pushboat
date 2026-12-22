# Your project's rules

You can tell Pushboat how to check a change and how its agents must work. You do this with five plain files in a folder called `.pushboat`, at the top of your project. All five files are optional. If a file is missing, Pushboat uses its own default.

Pushboat reads these files only from your main branch. An agent cannot make a rule weaker in the same change that the rule must judge. When you merge a new rule, it applies to the next step of every ticket.

To see the rules that are in use, open **Settings**, then **Rules**. The page shows the file that each rule comes from, but you cannot change the rules there.

| File | Its name in Settings | What happens without it |
| --- | --- | --- |
| `check.md` | The check | Pushboat uses the checks on GitHub. If the project has none, no ticket starts |
| `rules.md` | What agents must and must not do | The agents get no extra rules |
| `method.md` | How a writer works | The writer gets four short instructions: find the cause, prove it on the real thing, make the smallest change, and test the behavior |
| `review.md` | What gets reviewed | The reviewer looks at every change. It stops a change that loses data, crashes, or breaks a main function |
| `protected.txt` | Always ask before merging | Pushboat uses the default list, which is in the section about this file |

## check.md

Pushboat reads two lines of this file. You can use the rest for notes to people.

```markdown
# The check

Before a merge: `npm test`
While working: `npm run test:quick`
```

`Before a merge` is the command that decides if a change can merge. It must exit with 0. Pushboat runs it in the lane with `/bin/sh -c`, and it gives the command the same limited environment that an agent gets. If the command runs for more than 120 minutes, Pushboat stops it.

`While working` is optional. It is a faster command that the writer can use during the work. Without it, the writer uses the full command.

If you can, make the check print only the failures. The next writer gets that output, so a short output saves tokens in a fix round.

## rules.md

Write anything here that every agent must know about your project. Pushboat gives the full text to each writer and each reviewer, with the title "The project's rules".

```markdown
Never change files under vendor/.
Every new screen needs a test in tests/screens/.
Use the helpers in src/db/ and write no SQL outside that folder.
```

## method.md

Use this file if you want the writer to work in a different way from the default. Only writers get this text, with the title "How you work".

```markdown
1. Read the failing test before any other file.
2. Make the change in the smallest file that can hold it.
3. Run the quick check after every edit.
```

## review.md

Pushboat reads two lines of this file.

```markdown
Reviews: every change
Blocks: S1, S2
```

If you write `Reviews: none`, there is no reviewer. A change then goes to the merge step as soon as its check passes.

`Blocks` lists the grades of problem that stop a change. The reviewer gives each problem one of these grades:

| Grade | What it means |
| --- | --- |
| S1 | A person's data is lost, or other people can see it |
| S2 | Something crashes, or a main function does not work |
| S3 | The output or the words are wrong, or the setup has a small problem |
| S4 | Any smaller problem |

The reviewer must prove each problem. It must give the file, the line, a command, and the output of that command. If the problem was there before the change, it does not stop the change.

## protected.txt

This file lists the paths that you want to approve yourself. Write one path or pattern on each line. If a change touches one of them, Pushboat asks you before it merges. The only exception is a private repository where you chose "Merge by itself".

```text
# anything about money
src/billing/**
**/*.sql
config/production.yml
```

Use `**` to match any number of folders. Pushboat treats upper case and lower case as the same. It ignores lines that start with `#`.

Your list replaces the default list. Only `.pushboat/**` and `.github/**` always stay protected. If you want to keep other lines from the default list, copy them into your file.

This is the default list:

- At the top of the project: `.pushboat/**`, `.github/**`, `.gitlab-ci.yml`, `.circleci/**`
- In any folder: `CODEOWNERS`, `.env*`, `*.pem`, `*.key`, and every path that contains `secret`
- Dependency lists and lock files in any folder: `package.json`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `bun.lock*`, `requirements*.txt`, `pyproject.toml`, `poetry.lock`, `uv.lock`, `Pipfile*`, `Cargo.toml`, `Cargo.lock`, `go.mod`, `go.sum`, `Gemfile*`, `Package.swift`, `Package.resolved`, `Podfile*`, `build.gradle*`, `pom.xml`
- Also in any folder: `migrations/**`, `Dockerfile*`, `Makefile`

## Changes to GitHub workflows

One rule is built in, and you cannot change it. If a change touches `.github/workflows` or `.github/actions`, Pushboat does not push it until you say yes. It asks you even if you chose "Merge by itself".

The reason is that GitHub runs these files as soon as they arrive, before anyone can review them. After you say yes, Pushboat pushes the change with your own GitHub sign-in, because the agents' identity cannot write workflow files.

## Change the words that Pushboat uses

Pushboat has standard instructions for the writer, the reviewer, the investigation and the lining up of work. It also has standard words for each question. To change one of these texts, copy its file into `prompts/` in the settings folder and edit the copy. Keep the same file name. [Your data](your-data.md) tells you where the settings folder is.
