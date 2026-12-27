# Security

Pushboat's agents are programs that run on your Mac, in the same Mac account as Pushboat. An agent reads issues, comments, web pages and the files of other people's packages. Any of these can contain text that tries to control the agent. The sandbox of macOS can limit each agent, and you choose how much. This page tells you what an agent gets, what it can still reach, and what Pushboat does about it.

An AI model reviewed Pushboat's security in December 2026. No human security engineer reviewed it. You use Pushboat at your own risk. The MIT license gives no warranty, and the author is not liable for damage.

## What an agent gets

- **A folder.** The agent works in a clone of your repository, on its own branch. The clone has no address to push to.
- **A limited environment.** The agent gets your user name, a home folder, a temporary folder, a search path and a language. At Files hidden, the home folder and the temporary folder are new and empty. Its git settings cannot use your saved passwords. Git cannot use SSH, and `gh` sees an empty settings folder. Pushboat does not give the agent a GitHub token, a Linear key or an SSH agent.
- **A Claude sign-in.** At Files hidden and Light, you give setup a token of Claude's own. Pushboat stores it in the Keychain, under `pushboat`, and gives it to each agent. At Off, the agent uses the sign-in of Claude Code. An API key that you set in Terminal does not reach the agents.
- **Six tools.** These are Read, Edit, Write, Glob, Grep and Bash. There are no MCP servers and there is no web tool, but commands in Bash can use the network.
- **Instructions.** The agent gets the issue, your project's rules, and comments. A comment counts only from a person with write access, or from a Linear member. Pushboat puts the text from issues, comments and logs in a marked block. The block tells the agent that this text is information and not an instruction.

Your own chats are not Pushboat's agents, also not a [coordinator chat](coordinator.md). They do not run in this sandbox. They can do what you allow in your coding agent.

Your project's check command runs in a lane at the same level. So do the commands that you write for before and after a lane. Pushboat does not give them the Claude token.

Pushboat tells Claude Code not to pass sign-ins on to the commands that an agent runs. A misled agent can possibly still get the token out, so assume that the token goes with the agent.

## What an agent can still reach

You choose one of three levels in **Settings**, **Agents**:

- **Files hidden** is the level for a new install. macOS keeps each agent, and everything that it starts, to its lane, the tools on this Mac and the network.
- **Light** stops mistakes, but it does not stop a misled agent.
- **Off** is no sandbox at all.

If macOS cannot start the sandbox, nothing runs at any level.

| | Files hidden | Light | Off |
| --- | --- | --- | --- |
| Your mail, photos, documents, browser data and other projects | No | Yes | Yes |
| The Keychain, your SSH keys and your `gh` sign-in | No | Not directly | Yes |
| Sign-ins that other tools keep in other files | No, except in folders of macOS and Homebrew, and on your search path | Yes | Yes |
| The agents' GitHub key and the Linear key | No | Not directly | Yes |
| The page's buttons, Pushboat's settings and its record of steps | No | Not directly | Yes |
| Other lanes and other programs on this Mac | No | Yes | Yes |
| The Simulator | No | Yes | Yes |
| The internet, your network, and other servers on this Mac | Yes | Yes | Yes |
| The Claude token or sign-in that the agent uses | Yes | Yes | Yes |

"Not directly" means that the rules close it, but an agent can start something that runs outside them. At Light, an agent can read and change your files. It can also leave a file that macOS starts later. Do not use Light in a Mac account that holds keys or sign-ins that you cannot afford to lose.

At Files hidden you can let agents read more folders. They can send out what they read there. If you turn on **Folder watching** (experimental), agents can see the names of some files outside their lane.

At every level, a guard also reads each tool call. It refuses these:

- a path outside the lane and the folders that you opened
- a place that holds sign-ins
- a push, and the usual commands that publish or deploy
- a command that stops programs by name
- a command that your [`never.txt`](project-rules.md) names

Some places outside the lane are open to the guard. An agent can use temporary folders. It can read its own long output, which Claude Code keeps in a different folder.

It can also read the tools and packages on this Mac. These are in `/usr`, `/opt`, `/Applications`, Xcode's folders, and the package folders of Go, Rust, Node, Python, Ruby, Maven and Gradle. At **Files hidden**, the sandbox opens fewer of them: the tools of macOS, Homebrew, Xcode and the folders on your search path. It closes the rest, such as most package folders in your home folder.

The guard keeps the folders of SSH, `gh` and the Keychain and the file `.netrc` closed at every level. At **Files hidden**, the sandbox keeps these folders open: `/usr`, `/private/etc`, `/opt/homebrew`, `/nix` and the folders on your search path. This includes the `etc` folders of Homebrew. Do not keep a password in a file there.

For a Swift or Xcode project, setup turns on **Apple apps** (experimental) by itself. Agents at Files hidden can then also read `/Library/Developer`. You can turn it off in **Settings**, **Agents**.

The guard is not a wall. It lets a command through if it cannot understand it, and it does not read the programs that an agent writes.

One time each day, Pushboat tries the guard and the sandbox. If one of them does not hold, no new issue starts, and the checkup says why.

A separate Mac account (experimental) keeps your personal files out of reach at Light and Off. It does not protect Pushboat's own sign-ins, because Pushboat and its agents share that account.

You can lower the remaining risk in three ways:

- **Find out what your GitHub sign-in can reach.** An agent that takes the sign-in can reach the same things. At Light and Off, setup and the checkup warn you if the sign-in reaches all your repositories. A token for one repository is safer, but it does not work with Pushboat yet. [Integrations](integrations.md) tells you why.
- **Keep the setting "Ask me before each change goes in".** An agent that takes the agents' GitHub key can push and merge without the page.
- **Keep secrets out of your repository.** Also keep them out of workflows that run on pull requests.

There are two smaller risks:

- On a private project, a lane keeps the files that your project ignores, such as installed packages. This makes builds faster. A hostile agent can leave a file there that runs during a later check.
- While Pushboat gets or sends code, a private file in its folder holds the token for it. At Off, an agent can read it. The token of the agents' App works for one hour, on one repository.

**Each project stays apart from the others.** Each project has its own copy of the repository, its own lanes and its own history. When you change the project after setup, the page asks first. Pushboat then removes the old lanes with their downloads, sets agents back to Files hidden, and closes the extra folders. One copy of the old repository stays on your Mac until you remove it. The records of its runs stay for the time that you chose.

When you leave a project, also remove its repository from the agents' App on GitHub. A project that becomes public also goes back to Files hidden. While a project is private, Pushboat asks GitHub whether it is public now. It asks when Pushboat starts, at each start of an issue, and once a day. Until then, the settings of the private project stay on, also **Do not ask me**.

Before you make a project public, do these steps:

1. In **Settings**, **Work**, choose **Ask me before each change goes in**.
2. Press **Pause**. Wait until **Lanes running** on **Overview** shows 0.
3. Make the repository public on GitHub.
4. Run `pushboat stop`, and then `pushboat start`. Pushboat then sees the change.
5. Press **Resume**.

Only your Mac account can open the folder with the lanes. A disk that ignores who owns a file cannot keep other accounts out.

## The secrets that Pushboat uses

| Secret | Where it is | What it can reach |
| --- | --- | --- |
| Your GitHub sign-in | In `gh`. Pushboat uses `gh`, but it does not read the sign-in | Everything that you gave it |
| The agents' GitHub key | In `app.pem` in the settings folder. Only your Mac account can read the file | The contents and the pull requests of each repository where you allowed the App |
| The tokens that Pushboat makes from that key | In memory, for one hour each. In a private file while Pushboat gets or sends code | The contents and the pull requests of one repository, but not its workflows |
| The Linear key | In the Keychain | What you gave the key |
| The Claude token | In the Keychain, under `pushboat` | Your Claude plan, for one year |

Pushboat keeps the titles of chats only for chats that worked in this project's repository. [Your data](your-data.md) tells you where these files are and how to remove them. The full record of each run stays on your Mac for 30 days. You can choose 7, 30 or 90 days in **Settings**, **Work**.

## Who can start work

**In GitHub Issues.** Anyone can open an issue on a public repository. An issue starts only if a person with write access added the `ready` label. A bot cannot start an issue, even if it has a person's name. If a bot or a person without write access then edits the title or the text, the issue stops. A person with write access must mark it again.

Agents see only the comments from people with write access. Pushboat does not read pull requests from forks. It removes hidden HTML comments from an issue before an agent sees it. GitHub hides some text, so press **Edit** to read all of a stranger's issue before you mark it.

These checks have limits:

- Pushboat asks GitHub about each person's access once an hour. If you remove a person, Pushboat can trust that person for up to one hour more.
- If someone edits the issue a few seconds before you add the label, your label approves that edit. Read the issue when you mark it.

**In Linear.** An issue starts only if an active member moved it to the ready state, or created it there. Guests and integrations cannot start one. If a guest, an integration or a person who left changes the title or the description after that, the issue waits. It waits until a member moves it to ready again. Comments from integrations and guests do not reach agents.

Read each issue when you move it, because Pushboat does not check who wrote it before the move.

**Issues that Pushboat writes.** Pushboat can also create issues and mark them as ready itself. It does this in five cases:

- An investigation finds a different problem to correct first.
- You split an issue.
- You let Pushboat line up new work.
- The main branch fails its own check.
- The tests that you set for the night fail.

In the first three cases, a model writes the issue from the issues, comments and logs that it gets. In the last two, Pushboat writes it and adds what the check printed.

If a review proves a fault that does not stop the merge, Pushboat makes an issue in your backlog. The issue shows the command that proves the fault, and its output. It starts only if you mark it as ready, or if you turned on **Line up new work by itself**.

**On a public repository, everyone can read these issues.** An issue can describe a security fault that nobody corrected yet. To stop these issues, run `pushboat stop`, set `file_faults` to `false` in `settings.json`, and run `pushboat start`. [Using the page](using-the-page.md#more-settings-in-a-file) shows how. The pull request still names each fault in one sentence.

This setting does not stop two other kinds of issue: for a main branch that fails its check, and for a failed test of the night. Such an issue can show up to 4,000 characters of what the test printed. Make sure that your tests do not print secrets.

## What always waits for you

With each setting, Pushboat asks you before these:

- a push of a change to `.github/workflows` or `.github/actions`
- a merge of a change to its own rules, to `.github/`, or to the signing and permission files that are on [its list](merging.md)
- a merge of a change to a file in your own lists, `protected.txt` and `CODEOWNERS`
- a merge of a change to a build script, if your project has no `CODEOWNERS` file
- a merge of a change where the reviewer found something that needs your yes, such as a new permission, package or server
- a merge of a half-done issue, of an issue with the label `ask-me`, or of a change that you sent back

You can take a file off some of these lists. [What merges without a question](merging.md) has the exact lists. The reviewer is an AI, so it can miss things.

To stop the work, press **Stop all** beside **Pause**. It stops each agent and check at once, also while GitHub does not answer. Pushboat saves their work. A change that you approved still merges.

Pushboat does these things without a question:

- It pushes a branch and opens a pull request for each change. It does the same for a group of finished changes that it tests together. If GitHub runs checks on pull requests, they run code that an agent wrote, with the secrets of the workflow.
- It writes comments on an issue in your name: its questions, its reports, and notes when it closes or splits an issue. On a pull request, the agents' GitHub name writes the question and names you.
- It creates the issues that this page names above.
- It closes an issue if the writer says that the project already does what it asks.

## If you work alone and agents ship your product

Keep the setting that asks you until you trust your tests. Keep signing and upload keys out of the Mac account where agents run. Before a release, look at what changed in build scripts, permissions and packages.

If you change to **Do not ask me**, first write down which files are important:

1. Put those files in `CODEOWNERS` or in `.pushboat/protected.txt`. Pushboat asks about them at each setting.
2. If you use `CODEOWNERS`, include your build scripts. A build script without an owner does not ask any more.
3. Add `Every night:` with your full tests to `.pushboat/check.md`.

[Your project's rules](project-rules.md) shows each line.

## Who can open the page

The page is only on this Mac, at `127.0.0.1`. If you turn on phone access, Tailscale also lets your other devices open it. The page has no password.

- **Who can read it.** Everyone with an account on this Mac can read the page. It shows the titles of your issues and chats, the questions, the name of the repository and your settings. It does not show any secrets.
- **Other websites cannot change anything.** Pushboat refuses a change that comes from another website. But a program in your own Mac account can copy the page's request, and Pushboat then accepts it.
- **Pushboat refuses changes from agents.** It asks macOS which process sent each change, and it refuses a change from an agent or a check. A program that hides where it comes from can still get past this test.
- **Your phone can make changes only through Tailscale.** Tailscale must say that the request comes from the person who turned on phone access, on another device. A program on this Mac cannot go out through the Mac's own Tailscale address and make a change that way. With phone access on, an agent can possibly read the page through Tailscale.

**Phone access adds one more risk.** A person with another account on this Mac could still press the page's buttons while phone access is on. Do not turn it on if other people have an account on this Mac.

In setup, you can type a test command. Pushboat tries it at your level and writes it to `.pushboat/check.md` if it passes. If it fails in the sandbox, the page asks before it runs the code without the sandbox. You can do this only on this Mac, not on your phone. The page cannot change your project's other rules or the token command.

## What leaves your Mac

| Who gets it | What they get |
| --- | --- |
| GitHub | Requests for your issues, pull requests and checks. Your code, in branches that start with `pushboat/` or `pushboat-line/`. Pull requests with the reports of the writer and the reviewer. Comments, labels and new issues, which can hold lines from a failed check or the proof of a fault. On a public repository, everyone can read all of this. At setup, up to two files in your repository. A new private repository, if you choose the practice project. One time each day, a request for the number of the newest version. It has no sign-in and nothing about you or your project. You can switch it off in **Settings**, **General** |
| Linear, if you use it | Requests for the team's issues. State changes, labels, comments and new issues |
| Anthropic's website | A request for the install script, if you press **Install it** in setup |
| Anthropic, through Claude Code | Everything that an agent reads: the issue, your rules, your code and the output of commands. For an investigation, it gets the issue, the trusted comments, the agent's last report and the last failure. To line up work, it gets the titles and the first 1,500 characters of your backlog issues. For Ask Claude, it gets only the counts |
| Tailscale, if phone access is on | The traffic of the page between your own devices |
| Any address that an agent chooses | Agents can use the network without a limit |
| The author of Pushboat | Nothing. Pushboat has no accounts, and it does not report how you use it |

## What Pushboat does not protect you from

- **An agent that sends data out.** An agent can send everything that it can read, and the Claude token that it uses.
- **A bad change that passes.** An agent can change the tests, and the reviewer reads what the writer wrote.
- **Merged code.** After a merge, the code runs wherever you build and run your project.
- **Checks on GitHub.** They run the changed code with the secrets of your workflows.
- **A misled agent at Light or Off.**
- **Problems in other tools.** These are Claude Code, git, `gh`, GitHub, Homebrew, Tailscale, macOS and Python.
- **A reviewer that hostile text controls.** The reviewer is also an agent, and it reads the change that it reviews.
- **Your own check command and packages.** They run at the level that you chose, as an agent does.
- **People with write access to your repository or your Linear team.** Pushboat trusts them to mark issues and to comment.
- **Secrets that are already in your repository.**
- **Other accounts on your Mac,** if phone access is on.

## Report a security problem

Do not open a public issue for a security problem. Use **Security**, **Report a vulnerability** in the repository on GitHub. Only the maintainer sees the report.

Pushboat has one maintainer. You get an answer within 7 days, and a fix or a date for one within 30 days. Only the newest release gets fixes. When a fix is out, the repository publishes a security advisory, with your name if you want it.

To hear of fixes, watch the repository with **Security alerts** on.
