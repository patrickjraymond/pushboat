# Security

Pushboat runs AI coding agents on your Mac. The agents read issues, web pages and other people's packages, and any of these can hold text that tries to steer an agent. This page says what Pushboat protects you from, what it does not, and how to report a problem.

An AI model reviewed Pushboat's security in December 2026. No human security engineer reviewed it. The MIT license gives no warranty.

## Report a problem

Do not open a public issue for a security problem. Everyone could read it before there is a fix.

Use **Security, Report a vulnerability** in this repository on GitHub. Only the maintainer sees the report.

Pushboat has one maintainer. You get an answer within 7 days. You get a fix, or a date for one, within 30 days. With the release of the fix, this repository gets a security advisory, with your name if you want it.

To hear about fixes, watch this repository with **Security alerts** on. Pushboat also looks one time each day for a newer version, and the page tells you. It installs nothing by itself.

## Supported versions

Only the newest release gets fixes.

## What agents can use

You choose one of three levels.

| | Files hidden | Light | Off |
|---|---|---|---|
| The project's working copy | Yes | Yes | Yes |
| Your other files | No | Yes | Yes |
| The Keychain, and the sign-ins of SSH and GitHub | No | Not directly | Yes |
| Sign-ins that other tools keep in files of their own | No, except in the folders where tools are, such as Homebrew's `etc`, and in folders that you open | Yes | Yes |
| Pushboat's own keys, settings and page | No | Not directly | Yes |
| Other programs on your Mac | No | Yes | Yes |
| The internet, and servers that run on your Mac | Yes | Yes | Yes |
| The Simulator | No | Yes | Yes |

While the phone link is on, an agent at Files hidden can possibly read Pushboat's page through that link. It cannot press the buttons.

**Files hidden** is the level for a new install and for each new project. macOS keeps each agent, and everything it starts, to its working copy, an empty home folder, the tools on your Mac and the network. Claude's own sign-in goes with the agent.

For a Swift or Xcode project, setup turns on **Apple apps**, which is experimental. Agents can then also read `/Library/Developer`, and each working copy keeps a temporary folder of its own. You can turn it off in Settings, Agents.

**Light** stops mistakes. It does not stop a misled agent. Such an agent can read and change your files and can start programs outside its rules. Do not use Light in a Mac account that holds signing keys, upload keys, or a sign-in that you cannot afford to lose.

**Off** is no protection.

If macOS cannot start the sandbox, Pushboat starts no agent and no test.

## What Pushboat does not protect you from, at any level

- **An agent that sends data out.** The network is open. A misled agent can send out everything in its working copy, and the Claude token that it uses.
- **A bad change that passes.** Tests and an AI review look at each change, unless the rules of your project leave them out. An agent can change the tests, and the reviewer reads what the writer wrote. Read what you merge, or keep the setting that asks you.
- **A change that nothing tested.** Sometimes GitHub starts no test for a change, or a test command runs no tests. The change can still merge. The pull request says that nothing tested it.
- **Merged code.** After a merge, the code runs wherever you build and run your project. No sandbox holds it there.
- **Your own tests and packages.** They run at the level you chose, like an agent.
- **Checks on GitHub.** They run the changed code with the secrets that your workflows give them. Keep secrets out of workflows that run on pull requests.
- **People who can write to your repository or your Linear team.** Pushboat trusts their marks and their comments.
- **Problems in macOS, Claude Code, git, `gh`, GitHub, Homebrew, Tailscale and Python.**

## If you work alone and agents ship your product

Keep the setting that asks you before each change until you trust your tests. "Do not ask me" is experimental. With it, Pushboat still asks you about these:

- a change to its own rules, to what GitHub runs, or to the signing and permission files [on its list](https://pushboat.dev/merging.html)
- a change to a file that is in `.pushboat/protected.txt`, or that has an owner in your `CODEOWNERS` file. A line for all files, such as `*`, does not count
- a change to a build script. If your `CODEOWNERS` file names owners for certain files, a script asks only when it has an owner or is in `protected.txt`
- an issue that is only partly built, if the writer or the reviewer says so
- an issue that you took out of ready, or that has the label `ask-me`
- a change that you sent back
- a new permission, a new package or server, a script that now runs by itself, or deleted data, if the issue does not name it
- a result that contradicts the issue, or a feature or test that is gone and that the issue did not ask to remove
- text in the change that tries to steer the agents

The reviewer finds the last three, so they depend on what an AI model sees. If your project's rules leave out the review, Pushboat does not ask about them. With a line that starts with `!`, `.pushboat/protected.txt` can take a file off the lists for signing, permissions, build scripts and `CODEOWNERS`.

It does not ask about a list of packages, a lock file, a database migration, or a file such as `.env` or `*.key`. The setting for important files asks about them. It also does not ask about smaller things that the issue did not name. They are in the pull request.

Keep signing and upload keys out of the Mac account where agents run. Before a release, look at what changed in build scripts, permissions and packages.

## If the project is private

- Everything an agent reads goes to Anthropic through your Claude plan.
- A full record of each run, with your code in it, stays in `~/Library/Application Support/Pushboat/runs` for 30 days. You can choose 7, 30 or 90 days in Settings.
- Every account on your Mac can read Pushboat's page: the titles of issues and of this project's Claude chats, questions, the repository's name. It shows no key and no saved sign-in. No other account can open the working copies, unless they are on a disk that ignores who owns a file.
- Do not turn on the phone link if other people have an account on your Mac. They could then press the page's buttons.
- A working copy keeps its build output and its downloaded packages from one issue to the next. A misled agent can leave a file there that a later issue uses.
- Each project has a copy of its own. When you change the project, Pushboat removes the working copies of the last one, and what its tests downloaded and built. Temporary files can stay in `/private/tmp` and, for Swift, in the temporary folders of macOS. One full copy of its repository, with the work on its issues, stays in Pushboat's settings folder until you remove it. The records of its runs stay for as long as you chose. Tell the people whose code it is.
- With Linear, an issue starts only after a member put it in Ready. If someone who is not a member changes its text after that, it waits for a new move.

## If the project is public

- Anyone can open an issue. An issue starts only when a person with write access adds the `ready` label. If someone without write access changes it after that, it waits for a new mark.
- Pushboat also files issues and marks them itself. It does this in five cases:
  - The main branch fails its own check.
  - A test that you set for the night fails.
  - You let Pushboat split an issue.
  - Another problem stops an issue and needs its own repair first.
  - You turned on **Line up new work by itself**. For this it uses only the text of people with write access.
- In the first two cases, everyone can read what the test printed. Keep secrets out of the output of your tests.
- GitHub hides some text in an issue. Press Edit to see all of it before you mark a stranger's issue.
- Agents see comments only from people with write access. Pushboat does not read pull requests from forks.
- Pushboat asks you before each merge that changes important files. You cannot choose "Do not ask me" there.
- Everyone can read what Pushboat writes on GitHub: the writer's report, what the review found, and its questions. A proven fault that did not stop the merge becomes an issue, with the command and its output. Such an issue can name a security fault that nobody repaired yet. To stop these issues, run `pushboat stop`, set `file_faults` to `false` in `settings.json`, and run `pushboat start`. The pull request still names each fault in one sentence.
- If a private project becomes public, Pushboat sees this when it starts, at the start of the next issue, or within a day. The project then goes back to Files hidden, "Do not ask me" goes off, and Pushboat says so. Until then, the settings of the private project stay on.
- Before you make a project public, choose "Ask me before each change goes in". Press Pause, and wait until Lanes running shows 0. Make the repository public. Run `pushboat stop`, then `pushboat start`, and press Resume.

## The secrets that Pushboat keeps

| Secret | Where | What it reaches | To cancel it |
|---|---|---|---|
| Your GitHub sign-in | In `gh`. Pushboat uses `gh` and never reads the sign-in | What you gave it | `gh auth logout`, or GitHub Settings, Applications |
| The agents' GitHub key | `app.pem` in Pushboat's settings folder | The code and pull requests of each repository where you allowed the App. Pushboat uses it for branches that begin with `pushboat/` or `pushboat-line/`, for their pull requests and for the merges. It never forces a push, and the rules of your main branch hold for it too. When you leave a project, remove its repository from the App | Delete the App on GitHub |
| A Claude token | The Keychain, under `pushboat` | Your Claude plan, for one year | See Anthropic's help |
| A Linear key, if you use Linear | The Keychain, under `pushboat` | What the key was given | Linear Settings, Security & access |

Homebrew does not remove these. [Update and remove](https://pushboat.dev/update-and-remove.html) lists each step.
