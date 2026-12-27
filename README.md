<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo/pushboat-logo-light.svg">
    <img src="docs/assets/logo/pushboat-logo-dark.svg" alt="Pushboat" width="284">
  </picture>
</h1>

**Pushboat runs coding agents on your Mac so you don’t burn tokens on a chat that manages them.**

Pushboat is a free, open source Mac app that takes your issues from ready to merged with your coding agents, without a model coordinating the work.

[**Try the demo**](https://pushboat.dev/demo/) (nothing to install) · [Install](#install) · [Documentation](https://pushboat.dev/start.html) · [Security](SECURITY.md) · [What is new](CHANGELOG.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/pic/wide-dark.png">
  <img src="docs/assets/pic/wide-light.png" alt="The Pushboat page: five lanes at work and three questions for you">
</picture>

## Why not run the agents from a chat?

Agents can already work for hours without you. When a chat manages them, every result goes into that chat, and the model reads it all again at each step. The longer the list of work, the more it costs to manage.

Most of that coordination does not need a model. Did the tests pass? Is a lane free? Does this issue wait for another one? A fixed rule can answer each question. Pushboat uses rules for these. It uses models to write the code, to review it, and to find out why something failed.

**In a run of 14 real changes, 98.5% of the agents’ tokens went to writing and reviewing.** That was an iPhone app, on December 26, 2026: 15.5 million tokens in under four hours.

## Install

```bash
brew install patrickjraymond/tap/pushboat && pushboat setup
```

Homebrew can ask you two times: if you trust this one app, and if it can install it. Press `y`. You need a Mac with an Apple chip and macOS 15 or later, [Homebrew](https://brew.sh), a GitHub account, and a Claude plan that includes Claude Code. Pushboat runs Claude Code today. Grok Build, Codex and other agents are in the backlog: [tell us which one you want first](https://github.com/patrickjraymond/pushboat/issues/new/choose).

Setup opens in your browser. It signs you in, tries your tests and shows your issues. Start with a repository that you can afford to break, or press **Use a practice project**, which needs Node.js.

At the start, run a [coordinator chat](https://pushboat.dev/coordinator.html) beside it. The chat learns your project, watches the first issues and helps you set the rules. You spend those tokens once. Then your backlog moves without the chat, and you close it. The page has a starter prompt.

## From ready to merged

Pushboat pulls from your backlog in GitHub or Linear, so you can automate development from ready issue to merge without a model coordinating for you.

- Each issue gets its own agent and its own copy of your project.
- Your tests run, and a second agent reviews the change.
- Finished changes are tested together, then merged.
- If an issue stops, Pushboat tries to correct it. If that does not work, it asks you one question and suggests an answer.
- If you reach the limit of your plan, Pushboat waits and then continues.
- You decide what to build. Pushboat asks you when a change needs your decision.
- The same page opens on your phone, through [Tailscale](https://pushboat.dev/integrations.html#tailscale), so you can answer a question when you are not at your desk.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/assets/flow-phone-dark.svg">
  <source media="(max-width: 600px)" srcset="docs/assets/flow-phone-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/flow-dark.svg">
  <img src="docs/assets/flow-light.svg" alt="Issues move from the backlog to a coordinator that uses no AI model. It gives each one a free lane, where a coding agent writes the change, your tests run and a second agent reviews it. Then the issue merges on GitHub.">
</picture>

## Do you use goals, skills or pstack?

Keep using them. Skills from people such as [Matt Pocock](https://github.com/mattpocock/skills) and [Addy Osmani](https://github.com/addyosmani/agent-skills) are good for planning and design. A [goal](https://code.claude.com/docs/en/goal) or [pstack](https://github.com/cursor/plugins/tree/main/pstack) can also work through a backlog. The difference is who manages the list. There, a model does it. With Pushboat, the app does it, through tests, review, repair and merge.

## Turn a plan into issues

The optional [issue skill](https://pushboat.dev/issue-skill.html) takes your idea or your plan, asks you a few questions, and turns it into small issues in the right order. It also examines the issues that you have. It works in Claude Code, Grok Build, Codex and other coding agents, also without Pushboat.

```bash
gh skill install patrickjraymond/pushboat pushboat-issues
```

Or with Node.js: `npx skills add patrickjraymond/pushboat`

## Is it for you?

| A good fit | Not a good fit |
| --- | --- |
| Your code is on GitHub, and a command tests it. Setup helps you write the first test | You do not want tests in your project |
| Your issues are small and say what the result must be | You need several projects or several Macs at the same time |
| You use Claude Code, and your Mac can stay on | You use Windows or Linux |

## What agents can reach

Agents work in a sandbox. You choose how closed it is:

- **Files hidden** is where each project starts. An agent sees its copy of the project and the tools on this Mac. Your other files and your sign-ins are hidden. Claude's own sign-in goes with the agent, and the internet is open.
- **Light** stops mistakes. Text in a package, a web page or an issue can mislead an agent, and Light does not stop that agent. The iPhone Simulator needs Light.
- **Off** is no protection. Agents can use this Mac as you can.

An AI model reviewed Pushboat's security. No human security engineer reviewed it. Pushboat comes as is, with no warranty. [SECURITY.md](SECURITY.md) says what it does not protect you from, and how to report a problem in private.

## Update and remove

Press **Pause** on the page and wait until no lane runs. Run this, then press **Resume**:

```bash
brew upgrade patrickjraymond/tap/pushboat
```

`brew uninstall pushboat` does not remove your keys, your settings or the working copies. [Update and remove](https://pushboat.dev/update-and-remove.html) lists each step.

Pushboat looks one time each day for a newer version, and the page tells you. It installs nothing by itself. You can switch this off in **Settings**, **General**.

## What comes next

Today, Pushboat works on one project at a time, on one Mac, with Claude Code. In the backlog: more projects at the same time, more Macs, Docker and Linux VMs, Grok Build, Codex and other agents, and more issue trackers. I’d love your help with all of it: read [CONTRIBUTING.md](CONTRIBUTING.md).

## Help and changes

- Something goes wrong: [report a problem](https://github.com/patrickjraymond/pushboat/issues/new/choose). Put the output of `pushboat status` in it, and read it first, because it can hold the titles of your issues.
- Pushboat is useful to you: a star helps other people find it.

Free, under the [MIT license](LICENSE). [THIRD-PARTY.md](THIRD-PARTY.md) lists the work of others in Pushboat.

Pushboat is an independent project. Anthropic did not make it and does not endorse it. Claude and Claude Code are products of Anthropic.
