---
layout: front
title: Pushboat
---
<section class="hero" markdown="1">

# Pushboat runs coding agents on your Mac so you don’t burn tokens on a chat that manages them

Pushboat is a free, open source Mac app that takes your issues from ready to merged with your coding agents, without a model coordinating the work.
{: .lead}

[Open the demo](demo/index.html){: .go} [Install it](setup.md){: .quiet}
{: .acts}

</section>

<div class="pic">{% include shot.html %}</div>

<section class="why" markdown="1">

## Why I built this

I burned through nearly all of my weekly Claude usage in about two and a half days and realized that I had a problem.

At first I was pleased with my progress. I was shipping iOS and macOS apps without an engineering team, and we should take a moment to reflect on how incredible that really is. Then I thought, how does this scale? If I had to pause a few days after each release, or go to API based spend with no subsidy, this was going to become extremely slow or extremely expensive. I wanted to ship like I had a whole team, but at the time I only had a MacBook Air with an M3 and 16GB of RAM. I couldn’t really run powerful local AI, and cloud agents at scale are expensive.

I analyzed my token usage. About 98% of it was the model re-reading its own conversations, and more than a third went to the chats where I used the model as a coordinator. I had a backlog, and a chat that fed the tasks to the agents. I didn’t know that you could just build an app that would run your pipeline for you without having to invoke the model to do it.

I wanted to run as many agents as my Mac’s processor and memory could handle. The problem reminded me of how the Kubernetes scheduler does this for servers: it gives the next job to a machine that has room for it. The only logical next step was to build an app that does the same for coding agents. Now I just fill my product backlog, feed it into Pushboat, and the software comes out the other side.

It’s possible that you will look at this and say this is all pretty obvious, but it wasn’t obvious to me. What I learned along the way to build this has been extremely valuable. Hopefully Pushboat can help you coordinate your work, understand your token spend and build something awesome.

Patrick
{: .by}

</section>

<section class="why" markdown="1">

## Why not run the agents from a chat?

Agents can already work for hours without you. When a chat manages them, every result goes into that chat, and the model reads it all again at each step. The longer the list of work, the more it costs to manage.

Most of that coordination does not need a model. Did the tests pass? Is a lane free? Does this issue wait for another one? A fixed rule can answer each question. Pushboat uses rules for these. It uses models to write the code, to review it, and to find out why something failed.

<div class="proof"><b>98.5%</b><p>of the agents’ tokens went to writing and reviewing code, in a run of 14 real changes to an iPhone app.<small>December 26, 2026: 15.5 million tokens in under four hours. The other 1.5% went to one search for the cause of a failed review.</small></p></div>

</section>

<section class="does" markdown="1">
<div markdown="1">

## From ready to merged

Pushboat pulls from your backlog in GitHub or Linear, so you can automate development from ready issue to merge without a model coordinating for you.

- Each issue gets its own agent and its own copy of your project.
- Your tests run, and a second agent reviews the change.
- Finished changes are tested together, then merged.
- If an issue stops, Pushboat tries to correct it. If that does not work, it asks you one question and suggests an answer.
- You decide what to build. Pushboat asks you when a change needs your decision.

</div>

<div class="art"><div class="on-wide">{% include drawing.html name="flow" alt="Issues move from the backlog to a coordinator that uses no AI model. It gives each one a free lane, where a coding agent writes the change, your tests run and a second agent reviews it. Then the issue merges on GitHub." %}</div><div class="on-phone">{% include drawing.html name="flow-phone" alt="Issues move from the backlog to a coordinator that uses no AI model. It gives each one a free lane, where a coding agent writes the change, your tests run and a second agent reviews it. Then the issue merges on GitHub." %}</div></div>

</section>

<section class="why" markdown="1">

## Do you use goals, skills or pstack?

Keep using them. Skills from people such as [Matt Pocock](https://github.com/mattpocock/skills) and [Addy Osmani](https://github.com/addyosmani/agent-skills) are good for planning and design. A [goal](https://code.claude.com/docs/en/goal) or [pstack](https://github.com/cursor/plugins/tree/main/pstack) can also work through a backlog. The difference is who manages the list. There, a model does it. With Pushboat, the app does it, through tests, review, repair and merge.

Pushboat has a skill too. The [issue skill](issue-skill.md) takes your idea or your plan, asks you a few questions, and turns it into small issues in the right order. You decide what to build and which issues start.

</section>

<section class="why" markdown="1">

## If you don’t have a team

You know what the product must do, and you can see when it is wrong. Pushboat adds the steps that a team does around the code, in the same order each time.

<div class="tw" markdown="1">

| Pushboat needs | What you get from it |
| --- | --- |
| An issue with a goal | You decide what “done” means before the work starts |
| Small issues | You can understand, test and reverse each change |
| A command that tests your project | Proof that does not depend on the agent’s own report |
| A review by a second agent | The writer does not approve its own work |

</div>

No tests yet? Setup gives you a prompt that asks a coding agent to write them. You also have the last word: a new install asks you before each merge.

</section>

<section class="install" markdown="1">

## Try it

You do not need Pushboat for one agent and one task. It helps when you have a list of work, or when you hit your usage limit before the week ends. The [demo](demo/index.html) runs in your browser, and setup can make a practice project for you.

At the start, run a [coordinator chat](coordinator.md) beside it. The chat learns your project, watches the first issues and helps you set the rules. You spend those tokens once. Then your backlog moves without the chat, and you close it. There is a starter prompt for it.

```bash
brew install patrickjraymond/tap/pushboat && pushboat setup
```

Homebrew can ask you two times: if you trust this one app, and if it can install it. Press `y`. You need a Mac with an Apple chip and macOS 15 or later, [Homebrew](https://brew.sh), a GitHub account and a Claude plan that includes Claude Code. Pushboat runs Claude Code today. Grok Build, Codex and other agents are in the backlog: [tell us which one you want first](https://github.com/patrickjraymond/pushboat/issues/new/choose).

</section>

<section class="two" markdown="1">
<div markdown="1">

## A good fit

- Your project is on GitHub, and a command or GitHub itself tests a change. If you have no tests yet, setup helps you write the first one.
- Your issues are in GitHub Issues or in Linear. Each one is small and says what the result must be.
- Your Mac can stay on.

</div>
<div markdown="1">

## Not a good fit

- You do not want tests in your project. Pushboat needs a way to check each change.
- You use Windows or Linux.
- You need several projects or several Macs at the same time.

</div>
</section>

<section class="phone" markdown="1">
<div markdown="1">

## Run it from your phone

The same page opens on your phone. See what runs, start or pause work, and answer a question when you are not at your desk.

It uses [Tailscale](https://tailscale.com), a private network between your own devices, so the page is not on the internet. It answers only you. [How to turn it on](integrations.md#tailscale)

</div>
<div class="screen"><img class="light" src="assets/pic/phone-usage-light.png?v=574711ba" width="880" height="1812" alt="The Usage page of Pushboat on an iPhone: the tokens by hour, and who used them"><img class="dark" src="assets/pic/phone-usage-dark.png?v=6df1d452" width="880" height="1812" alt="The Usage page of Pushboat on an iPhone: the tokens by hour, and who used them"><div class="glass"><iframe src="demo/phone.html" width="402" height="812" title="The Usage page of Pushboat, in motion" loading="lazy" tabindex="-1" aria-hidden="true" inert="inert"></iframe></div></div>
</section>

<section class="why" markdown="1">

## What it can do today, and what comes next

Today, Pushboat works on one project at a time, on one Mac, with Claude Code. In the backlog: more projects at the same time, more Macs, Docker and Linux VMs, Grok Build, Codex and other agents, and more issue trackers. I’d love [your help](https://github.com/patrickjraymond/pushboat) with all of it.

</section>

<section class="why" markdown="1">

## Before you try it

- The agents change real code. Start with a project that you can afford to break. Pushboat comes as is, with no warranty.
- Agents do not push or merge. Pushboat does that work itself.
- Agents work in a sandbox. They see a copy of your project, and not your other files. [Security](security.md) tells you what stays open.
- Pushboat sends no data to its author. There is no Pushboat server and no account.

</section>
