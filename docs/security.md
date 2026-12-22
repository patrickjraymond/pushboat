# Security

Pushboat is not a sandbox. Its agents are programs that run on your Mac, in the same Mac account as Pushboat. An agent reads tickets, comments, web pages and the files of other people's packages. Any of these can contain text that tries to control the agent. This page tells you what an agent gets, what it can still reach, and what Pushboat does about it.

You use Pushboat at your own risk. The MIT license gives no warranty, and the author is not liable for damage.

We wrote this page from the code and from tests with stand-ins. We did not test it with the real GitHub, Claude Code, Keychain or Tailscale yet.

## What an agent gets

- **A folder.** The agent works in a new clone of your repository, on its own branch. The clone has no address to push to.
- **A limited environment.** The agent gets the path of your home folder, your user name, a temporary folder, a search path and a language. Its git settings contain only a name, and they cannot use your saved passwords. Git cannot use SSH, and `gh` sees an empty settings folder. Pushboat does not give the agent a GitHub token, a Linear key or an SSH agent.
- **The Claude sign-in.** The agent uses the sign-in of Claude Code. If you set `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` or `CLAUDE_CODE_OAUTH_TOKEN` where Pushboat runs, the agent gets that too.
- **Six tools.** These are Read, Edit, Write, Glob, Grep and Bash. There are no MCP servers and there is no web tool, but commands in Bash can use the network.
- **Instructions.** The agent gets the ticket, your project's rules, and the comments from people with write access. Pushboat puts the text from tickets, comments and logs in a marked block. The block tells the agent that this text is information and not an instruction.

Your project's check command runs in the same folder, with the same environment.

## What an agent can still reach

Pushboat has a guard that watches the agent. Before each tool call, the guard reads the call. It refuses the call if it names a path outside the lane or a place where sign-ins are kept, or if it tries to push.

**The guard cannot stop everything.** It lets a command through if it cannot understand it, and it does not read the programs that an agent writes and then runs. The guard stops accidents. It does not stop an agent that tries to get out.

For this reason, you must assume that a hostile agent can reach everything that the Mac account can reach:

| | In your own account | In a separate account |
| --- | --- | --- |
| Your mail, photos, documents, browser data, SSH keys and other projects | Yes | No |
| The sign-ins that other tools keep in that account | Yes | Only the ones that you made there |
| The `gh` sign-in that Pushboat uses. One simple command is enough | Yes | Yes |
| The agents' GitHub key file | Yes | Yes |
| The Linear key in the Keychain | Yes | Yes |
| The buttons on the page, and this includes the one that approves a merge | Yes, if the agent tries to | Yes, if the agent tries to |
| Other lanes, the record of steps, and Pushboat's settings | Yes | Yes |
| The internet, and other computers on your network | Yes | Yes |

A separate Mac account protects your personal files. It does not protect Pushboat's own sign-ins, because Pushboat and its agents share that account.

You can lower the remaining risk in three ways:

- **Find out what your GitHub sign-in can reach.** An agent that takes the sign-in can reach the same things. Setup and the checkup warn you if the sign-in reaches all your repositories. A token for one repository is safer, but it does not work with Pushboat yet. [Integrations](integrations.md) tells you why.
- **Keep the setting "Ask me every time".** Also add a rule on GitHub that requires your review before a merge. You need both, because an agent with a stolen key can push and merge on GitHub without the page.
- **Keep secrets out of your repository.** Also keep them out of workflows that run on pull requests.

There are two smaller risks:

- Pushboat cleans a lane between tickets, but it keeps the files that your project ignores, such as installed packages. This makes builds faster. It also means that a hostile agent can leave a file that runs during the next ticket's check.
- When Pushboat pushes, the git process has the token for that push. Another process in the same account can possibly read it. The token stops working after one hour, and it is for one repository only.

## The secrets that Pushboat uses

| Secret | Where it is | What it can reach |
| --- | --- | --- |
| Your GitHub sign-in | In `gh`. Pushboat uses `gh`, but it does not read the sign-in | Everything that you gave it |
| The agents' GitHub key | In `app.pem` in the settings folder. Only your Mac account can read the file | The contents and the pull requests of one repository |
| The tokens that Pushboat makes from that key | In memory, for one hour each | The contents and the pull requests of one repository, but not its workflows |
| The Linear key | In the Keychain | Everything that you can do in Linear |
| The Claude sign-in | In Claude Code. Pushboat does not have it | |

The saved output of each run is not a secret, but it contains everything that the agent read and printed. [Your data](your-data.md) tells you where it is.

## Who can start work

**In GitHub Issues.** A ticket starts only if a person with write access added the `ready` label. A bot cannot start a ticket, even if it has a person's name. If a bot or a person without write access then edits the title or the text, the ticket stops. A person with write access must mark it again.

Agents see only the comments from people with write access. Pushboat does not read pull requests from forks. It removes hidden HTML comments from a ticket before an agent sees it.

These checks have limits:

- Pushboat asks GitHub about each person's access once an hour. If you remove a person, Pushboat can trust that person for up to one hour more.
- If someone edits the ticket a few seconds before you add the label, your label approves that edit. Read the ticket when you mark it.
- Pushboat does not remove Markdown link definitions, and GitHub does not show them. If you do not know the author, look at the raw text of the ticket.
- A person with write access can open a pull request from a branch called `pushboat/` and the number of a ticket. Pushboat then takes that ticket, even if nobody marked it as ready.

**In Linear.** A ticket starts only if an active member moved it to the ready state. Guests, automations and integrations cannot start one. Read each ticket when you move it, because Pushboat does not check who wrote it. If someone edits the ticket after the move, Pushboat does not notice.

**Tickets that Pushboat writes.** Pushboat can also create tickets and mark them as ready itself. It does this in three cases: when an investigation finds a different problem to correct first, when you split a ticket, and when you let it line up new work. A model writes these tickets from the tickets, comments and logs that it gets.

## What always waits for you

- **A change to what GitHub runs.** Pushboat does not push a change to `.github/workflows` or `.github/actions` until you say yes. No setting turns this off.
- **Every merge,** unless you change the setting.
- **A merge that touches a protected file,** unless you chose "Merge by itself". For a public repository, Pushboat always asks.
- **A ticket that is still stuck** after the usual fix and one investigation.

Pushboat does these things without asking you:

- It pushes a branch and opens a pull request. If GitHub runs checks on pull requests, those checks run code that an agent wrote, with the secrets that the workflow has.
- It writes comments on a ticket in your name. These are its questions, its reports, and notes when it closes or splits a ticket.
- It closes a ticket if the writer found nothing to change.

## Who can open the page

The page is only on this Mac, at `127.0.0.1`. If you turn on phone access, Tailscale also lets your other devices open it. The page has no password.

- **Who can read it.** Every program in every account on this Mac can read the page. It shows the titles of your tickets and chats, the questions, the name of the repository and your settings. It does not show any secrets.
- **Other websites cannot change anything.** Pushboat refuses a change that comes from another website. But a program in your own Mac account can copy the page's request, and Pushboat then accepts it.
- **Pushboat refuses changes from agents.** It asks macOS which process sent each change, and it refuses a change from an agent or a check. A program that hides where it comes from can still get past this test.
- **Your phone can make changes only through Tailscale.** Tailscale must say that the request comes from the person who turned on phone access.

**Phone access adds one more risk.** If phone access is on, any program on this Mac can pretend to be you, and this includes an agent. To do this, the program goes out through the Mac's own Tailscale address and comes back in. A program in another Mac account can also send your Tailscale name itself. If this risk is too big for you, or if other people have accounts on your Mac, do not turn on phone access.

The page cannot run a command that you type. It also cannot change your project's rules or the token command.

## What leaves your Mac

| Who gets it | What they get |
| --- | --- |
| GitHub | Requests for your tickets, pull requests and checks. Your code, in branches that start with `pushboat/`. Pull requests with the writer's report. Comments, labels and new tickets |
| Linear, if you use it | Requests for the team's tickets. State changes, labels, comments and new tickets |
| Anthropic, through Claude Code | Everything that an agent reads: the ticket, your rules, your code and the output of commands. For an investigation, it gets the ticket, the trusted comments, the agent's last report and the end of its log. To line up work, it gets the titles and the first 1,500 characters of your backlog tickets. For Ask Claude, it gets only the counts |
| Tailscale, if phone access is on | The traffic of the page between your own devices |
| Any address that an agent chooses | Agents can use the network without a limit |
| The author of Pushboat | Nothing. Pushboat has no accounts, it does not report how you use it, and it does not look for updates |

## What Pushboat does not protect you from

- **An agent that sends data out.** An agent can send everything that it can read.
- **An agent that gets past the guard.** The guard stops accidents only.
- **Problems in other tools.** These are Claude Code, git, `gh`, GitHub, Tailscale, macOS and Python.
- **A reviewer that hostile text controls.** The reviewer is also an agent, and it reads the change that it reviews.
- **Your own check command and packages.** They can reach the same things as an agent.
- **People with write access to your repository.** Pushboat trusts them to mark tickets and to comment.
- **Secrets that are already in your repository.**
- **Agents and other accounts on your Mac** that pretend to be you, if phone access is on.

## Report a security problem

Nobody can install Pushboat yet, so for now you can report a problem in a public issue. After the release, there will be a private address. Use it from that day, because everyone can read a public issue before the problem is corrected.
