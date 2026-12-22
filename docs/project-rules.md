# Your project's rules

What Pushboat checks and how its agents work is not built into the app. It is five plain files in a folder named `.pushboat` at the top of your project. All five are optional. Where one is missing, a general rule that ships with Pushboat is used.

Pushboat reads these files from your main branch, never from a lane. So a change cannot loosen the rule it is judged by, and a new rule applies from the next ticket after it is merged.

**Settings**, **Rules** shows what is in force and the file each rule comes from. The page cannot change them.

| File | Its name in Settings | Without it |
| --- | --- | --- |
| `check.md` | The check | Checks on GitHub, if the project has them. With neither, no ticket starts |
| `rules.md` | What agents must and must not do | Nothing is added to the brief |
| `method.md` | How a writer works | A four-line default: find the cause, prove it on the real thing, smallest change, test behavior |
| `review.md` | What gets reviewed | Every change is reviewed. A fault that loses data, crashes or breaks a main flow blocks |
| `protected.txt` | Always ask before merging | The list below |

## check.md

Two lines are read. The rest of the file is for people.

```markdown
# The check

Before a merge: `npm test`
While working: `npm run test:quick`
```

`Before a merge` is the command that must exit with 0 before a change can merge. It runs in the lane with `/bin/sh -c`, in the same stripped environment as an agent, and is stopped after 120 minutes.

`While working` is optional. It is the faster command a writer is told to run as it goes. Without it the writer is told the full one.

A check that prints only what failed keeps fix rounds cheap, because its output is handed to the next writer.

## rules.md

Free text. All of it goes into every writer's and reviewer's brief under "The project's rules".

```markdown
Never change files under vendor/.
Every new screen needs a test in tests/screens/.
Use the helpers in src/db/ and write no SQL outside that folder.
```

## method.md

Free text, for writers only, under "How you work". Use it to point at your own way of working if the default does not fit.

```markdown
1. Read the failing test before any other file.
2. Make the change in the smallest file that can hold it.
3. Run the quick check after every edit.
```

## review.md

Two lines are read.

```markdown
Reviews: every change
Blocks: S1, S2
```

`Reviews: none` switches the reviewer off. Then a change merges, or asks you, once its check passes.

`Blocks` names the severities that send a change back. The reviewer grades each proven fault:

| Grade | Meaning |
| --- | --- |
| S1 | A person's data is lost or exposed |
| S2 | A crash, or a main flow that no longer works |
| S3 | Wrong output or wrong words, or a setup snag |
| S4 | Anything smaller |

A finding counts only with a file, a line, a command and what that command printed. A fault that was already there before the change does not block.

## protected.txt

One path or pattern on each line. A change that touches a match asks you before it merges, unless you chose "Merge by itself" on a private repository.

```text
# anything about money
src/billing/**
**/*.sql
config/production.yml
```

`**` crosses folders. Matching ignores upper and lower case. Lines that start with `#` are skipped.

When you have this file, your list replaces the default list. Only `.pushboat/**` and `.github/**` stay protected whatever you write, so copy over the default lines you still want.

The default list:

- At the top of the project: `.pushboat/**`, `.github/**`, `.gitlab-ci.yml`, `.circleci/**`
- At any depth: `CODEOWNERS`, `.env*`, `*.pem`, `*.key`, anything with `secret` in its path
- At any depth, dependency lists and lock files: `package.json`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `bun.lock*`, `requirements*.txt`, `pyproject.toml`, `poetry.lock`, `uv.lock`, `Pipfile*`, `Cargo.toml`, `Cargo.lock`, `go.mod`, `go.sum`, `Gemfile*`, `Package.swift`, `Package.resolved`, `Podfile*`, `build.gradle*`, `pom.xml`
- At any depth: `migrations/**`, `Dockerfile*`, `Makefile`

## One rule that is not a file

A change to `.github/workflows` or `.github/actions` is not pushed at all until you say yes, in every merging setting. GitHub runs those files the moment they arrive, before any review. After your yes, that one push goes out under your own sign-in, because the agents' identity is not allowed to write workflow files.

## The words Pushboat uses

The standing instructions for the writer, the reviewer, the investigation and lining up work, and the words of every question, ship with Pushboat. To change one, copy the file of the same name into `prompts/` in the settings folder and edit the copy. [Your data](your-data.md) says where that folder is.

Next: [Integrations](integrations.md)
