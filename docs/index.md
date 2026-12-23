---
layout: front
title: Pushboat
---
<section class="hero" markdown="1">

# Pushboat runs coding agents on your Mac

You mark a ticket as ready. A Claude Code agent writes the change, your tests run, and a second agent reviews the result. Then Pushboat merges the change, or it asks you first.
{: .lead}

[Open the demo](demo/index.html){: .go} [Read the docs](start.md){: .quiet}
{: .acts}

</section>

<div class="pic">{% include shot.html %}</div>

<section class="why" markdown="1">

## Why I built this

I built Pushboat to help me solve a problem: My weekly Ultra allowance was vanishing fast. At first I was pleased with my progress, I was shipping iOS and macOS apps without an engineering team, that actually is amazing and we should take a moment to reflect on how incredible that really is. Then I thought, how does this scale? If I have to pause a few days after each release or go to API based spend with no subsidy, this was quickly going to become extremely expensive or extremely slow. I wanted to build fast, ship like I had a whole team. But I only had a MacBook Air with an M3 and 16GB of RAM. How could I squeeze more out of this setup? I can’t really run powerful local AI, cloud agents at scale are expensive so I needed something else.

I worked through the analysis and realized that most of my token burn (like 95%+) was actually coming from using the model as a coordinator. I built a backlog and had a chat where I interacted with it and fed the backlog tasks to the model to build the product. I didn’t know that you could just build a program that would run your pipeline for you without having to invoke the model to do it. Consider my mind blown. I had some thoughts about how it should be possible to pack in every nook of the processor and RAM and thought of the parallel to the Kubernetes scheduler and decided that the only logical next step was to build out an app that would run this for me. I could keep building my backlog and then I could just feed it into this tool and the software comes out the other side.

It’s possible that you will look at this and say this is all pretty obvious, but it wasn't obvious to me and it was actually helpful to learn step-by-step what was choking the pipeline, what was consuming my tokens and how it could be made more efficient. Hopefully this helps you understand it too and I hope it helps you build something awesome.

Patrick
{: .by}

</section>

<section class="does" markdown="1">
<div markdown="1">

## What happens to a ticket

Pushboat gives each ticket its own copy of your project. That copy is called a lane. An agent writes the change in the lane and commits it. Then Pushboat pushes the branch, opens the pull request, and waits for your tests.

Sometimes a ticket stops. For example, the agent crashes, or a check does not finish. Pushboat first tries to correct this itself, usually with a new run. If that does not work, it asks a model to find the cause. It asks you only if the ticket is still stuck, and it always suggests an answer.

You can see all of this on one page. No chat has to stay open to watch the agents, so you do not spend tokens on that.

</div>
<div class="art"><div class="on-wide">{% include drawing.html name="ticket-path" alt="The path of a ticket, from ready to merged, and what happens when it stops" %}</div><div class="on-phone">{% include drawing.html name="ticket-path-phone" alt="The path of a ticket, from ready to merged, and what happens when it stops" %}</div></div>
</section>

<section class="two" markdown="1">
<div markdown="1">

## Pushboat is a good fit if

- Your project is in a git repository on GitHub.
- You have a command that tests a change, or GitHub runs your checks.
- Your tickets are in GitHub Issues or in Linear.
- You use Claude Code, and your Mac can stay on.
- Your tickets are small, and each one says what the result must be.

</div>
<div markdown="1">

## It is not a good fit if

- Your project has no tests or other checks. Pushboat does not start a ticket if it cannot check the result.
- Your code is not on GitHub.
- You use Windows or Linux. Pushboat needs tools that are part of macOS.
- You want one install for more than one repository, or lanes on more than one Mac.
- You want each agent in a sealed sandbox. Pushboat does not do that, and [Security](security.md) tells you what an agent can reach.

</div>
</section>

<section class="two" markdown="1">
<div markdown="1">

## What Pushboat does not do

- It does not make releases. It can show the steps of your release build, but it has no release key.
- It does not let agents push or merge. Pushboat does that work itself.
- The page cannot change your project's rules. It shows them, and you change them in your project.
- It does not send data to its author. It connects to GitHub and Claude, and also to Linear and Tailscale if you use them.

</div>
<div markdown="1">

## Before you try it

Pushboat is free and open source, under the MIT license. It runs on your Mac. There is no Pushboat server, and you do not need a Pushboat account.

The agents change real code. Pushboat comes as is, with no warranty, so start with a project that you can afford to break.

</div>
</section>
