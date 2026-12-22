# Pushboat

Pushboat runs coding agents on your Mac and takes tickets from Ready to merged.

It is one background program and one page. It is open source under the MIT license. It has no server of ours behind it and no account with us.

Pushboat is free and comes as is, with no warranty. It runs agents that change your code, so try it first on a project you can afford to break.

## What it does

You mark a ticket Ready. Pushboat gives it to a Claude Code agent in a work folder of its own, called a lane. The agent writes the change and commits it. Pushboat then pushes the branch, opens the pull request, waits for the project's check, has a second agent review the change, and merges it or asks you first.

When a ticket stops, code decides what happens next from a table. If that does not settle it, one model call with no tools looks for the cause. Only after that are you asked, with one question and a recommended answer.

The page shows what is running and what needs you. No chat session watches the agents, so none uses tokens to watch.

[How it works](how-it-works.md) has the two drawings of this.

## Who it suits

- You have a project in a git repository on GitHub.
- The project has a command that checks a change, such as its tests.
- Your tickets are in GitHub Issues or in Linear.
- You use Claude Code and have a Mac that can stay on.
- Your tickets are small and say what done looks like.

## Who it does not suit

- A project with no check. Pushboat refuses to start a ticket when the project has neither a check command nor checks on GitHub.
- Code that is not on GitHub. GitHub is the only host it knows.
- Windows or Linux. It uses macOS's own tools for its background job, its Keychain and its notifications.
- More than one repository in one install, or lanes on more than one Mac.
- Anyone who needs each agent sealed in a box. Pushboat does not do that. [Security](security.md) says what an agent can reach.

## What it will not do

- It does not make releases. It can show the steps of a release your project builds itself, and it holds no release key.
- It does not let an agent push or merge. Pushboat does both.
- The page cannot run a command you type and cannot change your project's rules.
- It sends nothing to its authors. It talks to GitHub, to Linear if you use it, to Claude through Claude Code, and to Tailscale if you turn on phone access.

## Try it

**The hosted demo.** The real page, running on a made-up project, with nothing behind it. [Open the demo](demo/index.html).

The menu called Situation switches between six moments: Questions waiting, All running, Nothing can start, Claude limit reached, GitHub offline and Nothing to do. It is at the lower left, or at the top on a phone. Every control works. A reload starts the project over and keeps your color, look and text size. The project is made up, so its links to GitHub lead nowhere.

**The demo on your own Mac.** After the install in [Set it up](setup.md), this needs no account and no setup:

```sh
pushboat demo
```

```
The demo is at http://127.0.0.1:4871/. Press Ctrl-C to close it.
```

It opens in your browser. If port 4871 is taken it uses the next free one and prints that address.

**Where your tokens went.** This reads Claude Code's own logs on your Mac and writes nothing:

```sh
pushboat profile
```

It prints the tokens of the last 14 days by kind and by model, your biggest chats, and where re-reading came from.

## The pages

| Page | What it answers |
| --- | --- |
| [What you need first](what-you-need.md) | The Mac, the tools, the accounts, and what costs money |
| [Set it up](setup.md) | Every step, and everything it changes on your Mac and on GitHub |
| [Your first ticket](first-ticket.md) | What a ticket needs, and what happens from Ready to merged |
| [Using the page](using-the-page.md) | Each view, and answering, undoing, pausing and parking |
| [Your project's rules](project-rules.md) | The files in `.pushboat` |
| [Integrations](integrations.md) | GitHub, Linear, Claude Code and Tailscale |
| [Limits and tokens](limits-and-tokens.md) | When it stops by itself and what it counts |
| [Security](security.md) | What an agent can reach, and what Pushboat does not protect against |
| [Your data](your-data.md) | Every file it writes, and how to update, stop and remove it |
| [When something is stuck](when-stuck.md) | What you see, why, and what to do |
| [Commands](commands.md) | All seven |
| [How it works](how-it-works.md) | Every ticket state and one sweep, for contributors |
