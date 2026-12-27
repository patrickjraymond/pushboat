# What you need first

Pushboat is free. You need a Claude plan that costs money.

## Your Mac

| | What Pushboat needs |
| --- | --- |
| macOS | Version 15 or later. Homebrew does not install Pushboat on an older one |
| Your Mac account | An administrator account, because the Homebrew installer asks for its password. For a standard account, Homebrew needs [more steps](https://docs.brew.sh/Installation#running-without-sudo) |
| Processor | An Apple chip. The Homebrew installer does not accept a Mac with an Intel chip. If such a Mac has Homebrew already, Pushboat is experimental on it, and the install takes much longer |
| Memory | About 8 GB for each lane |
| Disk | About 10 GB of free space for each lane. New issues do not start if less than 15 GB is free |
| Power | The Mac must be awake |

A lane is the agent's own copy of your project, with everything that your project builds. Large builds need more disk space.

A new install starts with 2 lanes. You can choose 1 to 8.

## The accounts

| Account | What you need |
| --- | --- |
| GitHub | A free account is enough. You need a public or private repository that you can change. If another person owns it, they must allow the agents to use it |
| Claude | A plan that includes Claude Code |
| Linear | Only if you keep your issues in Linear |

Pushboat runs Claude Code today. Grok Build, Codex and other agents are in the backlog: [tell us which one you want first](https://github.com/patrickjraymond/pushboat/issues/new/choose).

## The tools

| Tool | How you get it |
| --- | --- |
| [Homebrew](https://brew.sh) | Install it first |
| Python and GitHub's tool, `gh` | Homebrew installs them with Pushboat |
| Claude Code | Setup has a button that installs it |
| The tools for your tests, for example Node or Xcode | Install them yourself |
| Node.js, for the practice project only | `brew install node` |

Agents also need a Claude token of their own. [Set it up](setup.md) shows how to make one.

## What your project needs

- A branch on GitHub that changes can go into.
- A way to test a change: a command that fails when the change is bad, or checks that GitHub runs on pull requests.
- Issues that say what must be true when the work is done. [Your first issue](first-issue.md) shows an example.

Pushboat works on one project at a time, on one Mac. Start with a repository that you can afford to break. Setup can also make a practice project for you.

## Optional

- **Your phone.** Tailscale lets you open the page on it. [Integrations](integrations.md#tailscale) gives the steps.
- **A coordinator chat.** It helps you in the first days. [Start with a coordinator chat](coordinator.md) has the prompt.
- **The issue skill.** It writes issues with you. [The issue skill](issue-skill.md) has the install command.
