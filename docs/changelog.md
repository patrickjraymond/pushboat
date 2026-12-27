---
layout: default
title: Changelog
---
# Changelog

What is different in each version, for the person who uses Pushboat. The newest version is at the top. Pushboat shows its version in the sidebar and in Settings, General.

## 0.3.0, December 27, 2026

This is the first public version. Pushboat is a free, open source Mac app that takes your issues from ready to merged with your coding agents, without a model coordinating the work.

**What it does**

- **Several issues at the same time.** Each issue gets its own copy of your project. You choose 1 to 8 copies.
- **Two agents for each change.** One writes it, and a different one reviews it, unless the rules of your project leave out the review. A change does not merge when a test fails.
- **Finished changes merge together.** Pushboat tests up to five changes one time, together with the newest main branch. If the main branch moved during the test, it tests them again before they merge.
- **You choose when it asks you.** It can ask before each change, or only for important files.
- **An issue that stops gets help first.** Pushboat tries again. Then a model looks for the cause. Then you get one question, with an answer that Pushboat suggests.
- **It waits when Claude reaches a limit,** and it continues by itself.
- **You see what the project uses.** Pushboat counts the tokens of its agents and of your chats in the project. The other chats on this Mac are a number of their own.
- **Your issues stay where they are,** in GitHub Issues or in Linear.
- **You choose what agents can reach.** Each project starts at Files hidden. There, agents see their copy of the project and the tools on your Mac, but not your other files. The internet is open.
- **An optional skill helps you write issues** that Pushboat accepts. It works in Claude Code, Codex and other coding agents.

**What is experimental**

- the setting "Do not ask me"
- Apple apps at Files hidden, for Swift and Xcode without the Simulator. Setup turns it on for such a project
- Folder watching
- a separate Mac account for the agents
- a Mac with an Intel chip

**What you need to know**

- Pushboat needs macOS 15 or later, a repository on GitHub, and a Claude plan that includes Claude Code. It runs no other coding agent.
- The iPhone Simulator does not work at Files hidden. It needs Light, which stops mistakes but does not stop a misled agent.
- An update ends the runs of agents that are at work, and Pushboat starts them again. Press Pause first, and wait until no lane runs.
- Pushboat asks GitHub one time each day for the number of the newest version, and the page tells you when there is one. It installs nothing by itself. You can switch this off in Settings, General.
- An AI model reviewed the security of Pushboat. No human security engineer reviewed it. `SECURITY.md` says what Pushboat does not protect you from.
