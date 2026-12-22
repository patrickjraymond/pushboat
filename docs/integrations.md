# Integrations

Pushboat signs in to nothing by itself. You sign in to each service once, with that service's own tool.

| Service | Needed | Secret kept in |
| --- | --- | --- |
| GitHub, as you | Yes | GitHub's own tool, `gh` |
| GitHub, as the agents | Yes | A key file in Pushboat's settings folder |
| Claude Code | Yes | Claude Code |
| Linear | Only for Linear tickets | The Mac's Keychain |
| Tailscale | Only for your phone | Tailscale |

None of this has been run against the real services yet.

## GitHub, as you

**What it is for.** Reading tickets, pull requests, checks and who has write access. Labeling, commenting on and closing tickets. Filing the tickets Pushboat writes itself. Running a failed release job again when you press that button. The one push of a change to what GitHub runs, after your yes.

**How you connect it.**

```sh
gh auth login
```

Pushboat calls `gh` and never sees the sign-in.

**What Pushboat can do there.** Whatever that sign-in can do. Pushboat itself only calls the things listed above, on the one repository. The sign-in is not limited to them. A sign-in made the usual way reaches every repository you can reach.

A token limited to the one repository does not work here yet. GitHub does not let such a token read checks, and Pushboat reads checks as you, so it would stop with every reading. Setup and the checkup warn you when the sign-in reaches everything.

**How you disconnect it.**

```sh
gh auth logout
```

## GitHub, as the agents

**What it is for.** Pull requests opened by agents carry this identity instead of your name. Pushboat uses it to fetch your repository, push `pushboat/` branches, open and update pull requests, merge them and delete merged branches.

**How you connect it.** **Create it** and **Install it** in setup. Pushboat sends GitHub a description of a private App named after your repository and ending in `-builder`. You confirm on GitHub. Install it on the one repository only.

**What it can do there.** The App is created with these permissions: Contents write, Pull requests write, Checks read, Commit statuses read, Actions read, Metadata read. It subscribes to no events and has no web address that GitHub calls. For each job Pushboat asks GitHub for a token that lasts an hour, is limited to the one repository, and carries only Contents write, Pull requests write and Checks read. It never carries the Workflows permission, so it cannot change what GitHub runs.

On GitHub an identity that can push to a repository can also merge there. That is why no agent is handed this one.

**Where the secret is.** The App's private key is the file `app.pem` in the settings folder, readable by your Mac account only. Tokens are held in memory and handed to git through its environment for one command.

**How you disconnect it.** On GitHub, open **Settings**, **Developer settings**, **GitHub Apps**, pick the App and delete it. Then delete `app.pem`.

**Instead of an App.** The setting `token_command` in `settings.json` names a program that prints a GitHub token. Pushboat then uses that token and no App. The page cannot change this setting, because it is a command the program runs.

## GitHub checks and release workflows

If a workflow on your main branch runs on pull requests, or the main branch has a rule that requires status checks, Pushboat waits for GitHub's checks and reads the end of a failed job's log for the next writer. It starts no workflow itself.

Checks on GitHub run the changed code with whatever secrets those workflows are given. Pushboat cannot see into that. A workflow that runs on pull requests should hold no secret worth taking.

## Linear

**What it is for.** Tickets from one Linear team instead of GitHub Issues. Pull requests, checks and merges stay on GitHub.

**How you connect it.** In setup choose Linear, press **Open Linear's key page**, create a personal API key, paste it and press **Save**. Then pick the team and press **Prepare it**.

**What Pushboat can do there.** The key can do whatever you can do in Linear. Pushboat's own code sends only five kinds of change: update an issue (its state and labels), create a comment, create an issue, link two issues as blocking, and create a label. Anything else is refused before it is sent.

**What Linear tickets do not get.** With GitHub Issues, Pushboat checks that the ready mark came from a person with write access and that nobody else edited the ticket since. With Linear the last move to the ready state has to come from an active member who is not a guest. A guest, an automation or an integration cannot start a ticket. What Linear tickets do not get is the second half: Pushboat does not notice who wrote the text, or an edit made after the move. Comments reach an agent only from active members who are not guests.

If your team has no state called Ready, setup names the one it would use, says how many tickets are in it now, and asks. If you add a state called Ready later, setup offers to switch to it.

**Where the secret is.** The Keychain of the Mac account Pushboat runs in, service `pushboat`, account `linear-key`.

**How you disconnect it.** Delete the key on Linear's key page. Then remove it from the Keychain:

```sh
security delete-generic-password -s pushboat -a linear-key
```

## Claude Code

**What it is for.** Every agent is one run of Claude Code in a lane. Three smaller calls use it with no tools: the investigation of a stuck ticket, lining up work when that is on, and Ask Claude on the Usage view when you click it.

**How you connect it.** Install Claude Code and sign in once:

```sh
claude
```

Pushboat starts Claude Code and never sees the sign-in. It keeps no AI key.

**What an agent is started with.** Print mode, a named model, six tools (Read, Edit, Write, Glob, Grep, Bash), no MCP servers, slash commands and skills off, none of your own Claude Code settings, no saved session, and two hooks: the folder guard and the handoff. It does not load your notes files or memory.

**How you disconnect it.** Stop Pushboat. Your Claude Code sign-in is yours and stays.

## Other agents

Only Claude Code works in this version. The Agents tab lists what is found on the Mac, and today that list has one entry.

## Tailscale

**What it is for.** The same page on your phone or another of your own devices.

**How you connect it.** Install Tailscale on the Mac and the phone and sign in to both as yourself. In setup press **Turn on** beside Phone access. Pushboat runs:

```sh
tailscale serve --bg --https=443 http://127.0.0.1:4870
```

If Tailscale already shares something else from the Mac on that port, Pushboat leaves it alone and says so. Open the page on the phone at `https://` and your Mac's Tailscale name.

**What it lets in.** Tailscale adds the signed-in person's name to each request. The page answers only when that name is the one that was signed in on the Mac when you pressed Turn on. Everyone else on your Tailscale network gets "This page opens only for its owner." A device with no person behind it is refused too. Do not use Tailscale Funnel for this: a request from the open internet carries no name, so the page would refuse it anyway.

From the phone you can do everything the page does except setup. That includes approving a merge and changing how merges are approved. A phone that is unlocked in someone else's hand can do the same.

[Security](security.md) has one more limit that phone access brings.

**How you disconnect it.** Press **Turn off** in setup. That runs:

```sh
tailscale serve --https=443 off
```

Next: [Limits and tokens](limits-and-tokens.md)
