# Security

Pushboat is not a sandbox. Its agents are programs that run on your Mac as the Mac account Pushboat runs in. An agent can be steered by what it reads: a ticket, a comment, a web page, a file in a dependency. This page says what such an agent is handed, what it could still reach, and what Pushboat does and does not do about it.

You use it at your own risk. Under the MIT license there is no warranty, and the author is not liable for damage.

None of this has been tested against the real GitHub, Claude Code, Keychain or Tailscale yet. It is written from the code and from tests on stand-ins.

## What an agent is given

- **A folder.** A fresh clone of your repository on its own branch. The clone has no address to push to.
- **A stripped environment.** Your home folder's path, your user name, a temporary folder, a search path and a language. Git settings that hold a name and nothing else, with every credential helper switched off. SSH is refused. GitHub's tool is pointed at an empty settings folder. No GitHub token, no tracker key and no SSH agent are passed in.
- **The model's sign-in.** Claude Code's own. If `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` or `CLAUDE_CODE_OAUTH_TOKEN` is set where Pushboat runs, it is passed on too.
- **Six tools.** Read, Edit, Write, Glob, Grep and Bash. No MCP servers and no web tool. Bash can still use the network.
- **A brief.** The ticket, your project's rules, and comments from people with write access. Everything quoted from a ticket, a comment or a log sits inside a marked block that says it is evidence and never an instruction.

The project's check command runs in the same folder and the same environment.

## What an agent could still reach

**The folder guard is a guard, not a wall.** Before each tool call a small program reads the call and refuses it when it names a path outside the lane, names a place that holds sign-ins, or pushes. It reads a command the way a shell would split it and lets through what it cannot read. A program the agent writes and runs is not read at all. The guard stops accidents and most wandering. It does not stop an agent that means to get out.

So assume a steered agent can reach whatever the Mac account can reach.

| | In your own account | In a separate account |
| --- | --- | --- |
| Your mail, photos, documents, browser data, SSH keys, other projects | Yes | No |
| Sign-ins other tools keep in that account | Yes | Only the ones you made there |
| The `gh` sign-in Pushboat uses, with one plain command | Yes | Yes |
| The agents' GitHub key file | Yes | Yes |
| The Linear key in the Keychain | Yes | Yes |
| The page's buttons, including approving a merge | Yes, if it means to | Yes, if it means to |
| Other lanes, the step record, Pushboat's settings | Yes | Yes |
| The internet, and other machines on your network | Yes | Yes |

A separate account takes your personal life out of reach. It does not take Pushboat's own sign-ins out of reach, because Pushboat and its agents share that account.

What narrows the rest:

- **Know how far your GitHub sign-in reaches.** An agent that takes it reaches the same. Setup and the checkup warn when that is every repository you have. A token for one repository would narrow it and does not work yet. [Integrations](integrations.md) says why.
- **Keep "Ask me every time".** A stolen key can still push and merge on GitHub without the page. A branch rule on GitHub that requires your review closes that.
- **Keep secrets out of the repository** and out of any workflow that runs on pull requests.

Two smaller things to know:

- A lane is cleaned between tickets but keeps files your project ignores, such as installed dependencies, so builds stay fast. A steered agent can leave something there for the next ticket's check to run.
- While Pushboat pushes, the token for that push is in the environment of a git process, where another process of the same account may be able to read it. It lasts an hour and covers the one repository.

## What Pushboat itself holds

| Secret | Where | Reach |
| --- | --- | --- |
| Your GitHub sign-in | Inside `gh`. Pushboat calls `gh` and never reads it | Whatever you gave it |
| The agents' GitHub key | `app.pem` in the settings folder, readable by your Mac account only | The one repository: contents and pull requests |
| Tokens made from that key | Memory only, an hour each | Contents and pull requests on the one repository. Never workflows |
| The Linear key | The Keychain | Whatever you can do in Linear |
| The Claude sign-in | Not held. Claude Code keeps it | |

Run transcripts are not secrets but hold everything an agent read and printed. See [Your data](your-data.md).

## Who can start work

**With GitHub Issues.** A ticket starts only when its `ready` label was added by a person who has write access to the repository. A bot never counts, even one with a person's name. If anyone without write access edits the title or the text after that, the ticket stops until it is marked again. Comments reach an agent only from people with write access. Pull requests from forks are never read. Hidden HTML comments are removed from a ticket before an agent sees it.

Limits of that:

- Who has write access is asked once an hour for each person. Someone you removed stays trusted for up to an hour.
- An edit made seconds before you add the label is vouched for by your label. Read the ticket as you mark it.
- Markdown link definitions, which GitHub does not draw, are not removed. Look at the raw text of a stranger's ticket.
- If someone with write access opens a pull request from a branch named `pushboat/` and a ticket's number, Pushboat takes that ticket as its own, even if nobody marked it ready.

**With Linear.** A ticket starts only when an active member who is not a guest moved it to the ready state last. An automation, an integration or a guest cannot. Pushboat does not check who wrote the text, and it does not notice an edit made after the move, so read a ticket as you move it.

**Pushboat's own tickets.** When an investigation decides that something outside a ticket must be fixed first, when you split a ticket, or when lining up work is on, Pushboat files new tickets and marks them ready itself. A model wrote their text from the evidence it was given.

## What always waits for you

- **A change to what GitHub runs.** Anything under `.github/workflows` or `.github/actions` is not pushed until you say yes, in every setting.
- **Every merge**, unless you changed the setting.
- **A merge that touches a protected file**, unless you chose "Merge by itself". On a public repository it always asks, and "Merge by itself" is not offered.
- **A ticket that code and one investigation could not settle.**

What does not wait:

- Pushing a branch and opening a pull request. If GitHub runs checks on pull requests, they run code an agent wrote, with whatever secrets those workflows have.
- Comments on a ticket under your name: an agent's report on a report ticket, and Pushboat's questions.
- Closing a ticket whose writer found nothing to change.

## Who can open the page

The page's server listens on this Mac only, at `127.0.0.1`. It has no password.

- **Reading.** Any program in any account on the Mac can read it: ticket titles, questions, the repository's name, your settings and chat titles. No secret is in what it serves.
- **Changing, from another website.** Refused. A change must carry a header only the page sets, come from the page's own address and be sent as JSON, and the server answers only to an address it knows. No answer opens to other sites.
- **Changing, from an agent.** The server asks macOS which process sent each change and refuses one that an agent or a check started. That stops an agent that wanders onto the page. A program that hides where it came from gets through.
- **Changing, from your phone.** Only through Tailscale, and only when Tailscale says the request is from the person who turned phone access on.

**With phone access on, one more door is open.** The page trusts a change that carries your Tailscale name and comes from a process your account cannot see. Tailscale's own service is one. A program in another account on the same Mac that sends that name itself is another. So is a program on the Mac that goes out through the Mac's own Tailscale address and comes back in. If other people have accounts on the Mac, leave phone access off.

The page cannot run a command you type, cannot change your project's rules and cannot set the token command.

## What leaves your Mac, and to whom

| To | What |
| --- | --- |
| GitHub | Reads of your tickets, pull requests and checks. Your code, pushed to `pushboat/` branches. Pull requests with the writer's report. Comments, labels and new tickets |
| Linear, if you use it | Reads of the team's tickets. State changes, labels, comments and new tickets |
| Anthropic, through Claude Code | Whatever an agent reads: the ticket, your rules, your code, what commands print. For an investigation: the ticket, trusted comments, the agent's last report and the end of its log. For lining up work: the titles and the first 1,500 characters of backlog tickets. For Ask Claude: counts only |
| Tailscale, if phone access is on | The page's traffic between your own devices |
| Anywhere an agent chooses | Agents have an open network connection |
| The authors of Pushboat | Nothing. There is no account, no usage reporting and no update check |

## What it does not protect against

- **An agent's open network connection.** An agent can send out whatever it can read.
- **A guard that is not a wall.** See above.
- **Faults in the tools it relies on.** Claude Code, git, GitHub's tool, GitHub itself, Tailscale, macOS and Python.
- **A steered reviewer.** The reviewer is an agent too, and it reads the change it reviews.
- **Your own check command and dependencies.** They run with the same reach as an agent.
- **People with write access to the repository.** They are trusted to mark tickets ready and to comment.
- **Secrets that are already in the repository.**
- **Other accounts on the Mac**, once phone access is on.

## Reporting a problem in private

Nothing can be installed yet, so nothing is at risk yet, and a weakness you see in these pages can go into an open issue. A private address comes with the release. From then on a security problem does not belong in a public issue, where everyone can read it before it is fixed.

Next: [Your data](your-data.md)
