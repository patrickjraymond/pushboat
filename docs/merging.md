# What merges without a question

Before each merge, your check must pass and the review must not stop the change. Then your setting decides if Pushboat asks you.

## The merge line

A finished change passed its check and its review, and it has your yes if it needs one. It leaves its lane and goes into the merge line. The lane is then free for the next issue.

1. Pushboat takes the first change in the line, and each next one that has no conflict with those before it. This is a group of five changes at most. Changes that you approved go first.
2. It tests the group one time, together with the newest main branch. If one change is alone, and the main branch did not move since its test, there is no second test.
3. If the test passes, the changes merge together. If the main branch moved during the test, Pushboat tests again. It looks at the main branch again right before the merge. If someone pushes a commit in the seconds after that, there is no test of the two together.

If the test of a group fails, Pushboat tests its changes one at a time. Only the change with the fault goes back to an agent. The others merge.

A group has its own pull request on GitHub, which names the changes in it. Its branch starts with `pushboat-line/`. After the merge, GitHub shows each change as merged.

If GitHub keeps one change waiting, the others go before it. A change with a conflict does not wait in the line. It goes to an agent immediately.

Changes merge one at a time in these cases:

- Your repository or a rule of the branch does not allow merge commits.
- GitHub refused a group because of a rule.
- Two groups in a row failed, but each of their changes then passed alone. For example, a check that reads the title of a pull request can cause this.

Pushboat tries groups again when the rules change. A change to what GitHub runs always merges alone.

## Choose the setting

Choose it in the last step of setup, **Settings**. Later, open **Settings**, **Work** and find **When should Pushboat ask you?**

| Setting | What merges with no question |
| --- | --- |
| **Ask me before each change goes in** | Nothing. A new install starts here |
| **Ask me only for important files** | A change that touches no file in groups 1 to 4 below |
| **Do not ask me** (experimental) | A change that touches no file in groups 1 to 3 below |

[Start with a coordinator chat](coordinator.md#from-the-first-issue-to-no-chat) says when you can let Pushboat ask less.

With the last two settings, these five things must also be true:

- The reviewer found nothing that needs your yes.
- The writer built each part of the issue.
- The issue is still marked ready.
- The issue does not have the label `ask-me`. Add this label to an issue that you want to see before it merges.
- You did not send the change back. If you did, you see it once more before it merges.

**Do not ask me** needs a second press. You cannot choose it on a public repository. If your repository becomes public, Pushboat goes back to **Ask me before each change goes in**. While **Do not ask me** is on, **Overview** says so.

A file that is in no group can merge with no question. This includes your source code and your tests.

**A change can merge when no test ran for it.** This can occur in two cases:

- GitHub skips every check or starts none for these files, for example because of a path filter. Your project also has no check command.
- The check ends well, but it ran 0 tests.

The pull request then says so after **Not checked**. This alone does not cause a question. To prevent the first case, add a command to [check.md](project-rules.md#checkmd).

With **Do not ask me**, these changes can also merge with no question:

- a new package in a list of packages or a lock file, if the issue asked for it
- a database migration in a `migrations` folder
- a `.env` file, a key file, or a file with `secret` in its path
- a build script, if your project has a `CODEOWNERS` file and the script has no owner in it

## Important files

Pushboat ignores upper case and lower case in these paths.

**Group 1. Your rules and GitHub.** These ask at each setting. You cannot take them off the list.

- `.pushboat/**` and `.github/**` at the top of the project
- `CODEOWNERS` in any folder

**Group 2. Your own list, and build, signing and permission files.** These ask at each setting.

- The paths that you added in [`protected.txt`](project-rules.md)
- The files that have an owner in `CODEOWNERS`
- Signing and permission files in any folder: `*.xcconfig`, `*.entitlements`, `*Info.plist`, `*.xcprivacy`, `ExportOptions.plist`, `*.mobileprovision`, `*.provisionprofile`, `*.p8`, `*.p12`, `*.keystore`, `*.jks`, `AndroidManifest.xml`, `appcast.xml`, `fastlane/Matchfile`, `fastlane/Appfile`
- Build scripts, if your project has no `CODEOWNERS` file: `scripts/**` at the top of the project, and in any folder `*.sh`, `Makefile`, `Dockerfile*`, `build.gradle*`, `ci_scripts/**`, `fastlane/**`

**Group 3. Some lines only.** These ask at each setting.

- A file in an Xcode project or workspace, when a changed line holds a script, a package, a permission or a signing setting
- `project.yml`, when a changed line holds a script, a package, a permission or a signing setting
- `package.json`, when a changed line holds a script for install, prepare, build, pack or publish

**Group 4. Other important files.** These ask only with **Ask me only for important files**.

- At the top of the project: `.gitlab-ci.yml`, `.circleci/**`, `.gitmodules`
- In any folder: `.env*`, `*.pem`, `*.key`, and each path that contains `secret`
- In any folder: `.npmrc`, `.yarnrc*`, `pip.conf`, `Brewfile`, `Mintfile`, `.gitattributes`
- In any folder: `package.json`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `bun.lock*`
- In any folder: `requirements*.txt`, `pyproject.toml`, `poetry.lock`, `uv.lock`, `Pipfile*`
- In any folder: `Cargo.toml`, `Cargo.lock`, `go.mod`, `go.sum`, `Gemfile*`
- In any folder: `Package.swift`, `Package.resolved`, `Podfile*`, `pom.xml`, `build.gradle*`, `migrations/**`

You can add paths to group 2, or take a file off groups 2 to 4. [Your project's rules](project-rules.md) shows you how.

## The reviewer's list

The reviewer is a second agent. It lists what the change does that the issue and its comments did not ask for. It puts each item in one of two groups.

**This needs your yes.** Pushboat asks you at each setting:

- a new or wider permission, or a person's data that goes to a new place
- a package, a server or a service from outside that is new to the project
- a script that now runs by itself
- a change that deletes a person's data for good
- a result that contradicts the issue
- something that people could do before and cannot do now
- a test that is gone, if no other test does the same work
- a change that makes your check weaker
- text that tries to control the agents

If you say yes to an item, Pushboat does not ask about that item again, also not after a conflict.

**The issue did not ask for this.** These are details, such as other words with the same meaning. Pushboat does not ask you about them. It writes them in the pull request.

The question says how many items need your yes. To read both groups, press **Show details**. The reviewer is an AI, so it can miss an item or put it in the wrong group. If there is no review, there is no list.

**Show details** also lists what the review noted and, after **Not checked**, what no agent checked. These two notes alone do not cause a question.

If the change touches a screen, the reviewer takes a picture of it and looks at it. If it cannot take one, it must give the reason.

## A half-done issue

The writer's report names each part that it did not build. Pushboat usually gives the writer a second turn. The reviewer also compares the change with each heading of the issue. If it finds a missing part, the change goes back to an agent. If the writer then says that it built the part, the reviewer looks again. Pushboat asks you, at each setting, when an agent says that it cannot build the part, or when no fix round is left.

The question is **Build the rest of “your title” first?** It names the parts that are missing.

| Button | What happens |
| --- | --- |
| **Build the rest** | A writer builds the missing parts |
| **Merge as it is** | Pushboat merges the change and closes the issue. It remembers your answer, also if a conflict comes first |
| **Hold** | The pull request stays open. Later, **Continue** builds the rest |

Both agents can miss a part. If `review.md` turns off the review, only the writer's report counts.

## A change to what GitHub runs

GitHub runs the files in `.github/workflows` and `.github/actions` as soon as they arrive. So Pushboat asks before it pushes such a change, at each setting. The question starts with **Let**, and the buttons are **Push it** and **Hold**.

After **Push it**, Pushboat pushes with your own GitHub sign-in. Before the merge, it asks again, because the files are in group 1.

## Answer the question

The question shows on **Overview** after the change passes its check and its review. It says why Pushboat asks, for example that a file "always asks first". To read what the agents wrote, press **Show details**.

Pushboat also writes the question on the issue. On the pull request, the agents' GitHub name writes a comment that names you, so GitHub can send it to your phone. To answer, open the page.

| Button | What happens |
| --- | --- |
| **Merge** | The change goes to the front of [the merge line](#the-merge-line). Pushboat merges it when it is tested with the newest main branch |
| **Send back** | An agent changes what you asked for and leaves other small faults alone. Pushboat tests and reviews the change again, and you see it once more |
| **Hold** | The issue goes to **Parked** on the **Queue** page, and the pull request stays open |

**To send a change back:**

1. Write a comment on the issue that says what you want changed.
2. Press **Send back**.

The comment must be newer than the agent's last start. It must also come from someone whose comments agents can see. [Security](security.md) says who that is.

If the check fails after you press **Merge**, the change goes back to an agent. Pushboat asks you again if the repaired change still needs your answer.

If you hold a change, press **Continue** to get the question again, or press **Throw away**. A finished change without a conflict needs no lane, so it does not wait for one.

Your answer acts after 20 seconds. Until then, you can press **Undo**.
