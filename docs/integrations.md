# Integrations

Pushboat works with GitHub, Claude Code, Linear and Tailscale. You sign in to each one yourself, with its own tool.

| Service | Do you need it? | Where the secret is |
| --- | --- | --- |
| GitHub, as you | Yes | In GitHub's own tool, `gh` |
| GitHub, as the agents | Yes | In a key file in Pushboat's settings folder |
| Claude Code | Yes | In Claude Code |
| Linear | Only if your tickets are in Linear | In the Mac's Keychain |
| Tailscale | Only if you want the page on your phone | In Tailscale |

We tested all of this with stand-ins and not with the real services, so the connection steps can still change.

## GitHub, as you

Pushboat uses your own GitHub sign-in for the work around a ticket. It reads tickets, pull requests and checks, and it finds out who has write access. It adds labels, writes comments, closes tickets, and creates the tickets that it writes itself. If you press the button for a failed release job, it also runs that job again. During setup, it also adds the labels and commits up to two files to your main branch. After setup, it pushes code with your sign-in in one case only: when you approve a change to a GitHub workflow.

**To connect it,** sign in with GitHub's tool. Pushboat uses `gh`, but it does not see your sign-in.

```sh
gh auth login
```

**What it can reach.** Pushboat does only the things in this list, and only in your repository. But the sign-in itself can do more. A normal sign-in reaches every repository that you can reach. If yours does, setup and the checkup warn you.

You cannot use a token that is limited to one repository yet. GitHub does not let such a token read checks, and Pushboat reads the checks as you. With that token, Pushboat would stop each time it tried.

**To disconnect it,** sign out:

```sh
gh auth logout
```

## GitHub, as the agents

The agents have their own GitHub identity, so you can see which pull requests come from them. Pushboat uses this identity to fetch your repository and to push branches that start with `pushboat/`. It also uses it to open, update and merge pull requests, and to delete branches after a merge.

**To connect it,** press **Create it** and then **Install it** in setup. Pushboat sends GitHub the details of a private App. The name of the App is the name of your repository with `-builder` at the end. You confirm it on GitHub, and then you install it on your repository only.

**What it can reach.** The App has these permissions: Contents write, Pull requests write, Checks read, Commit statuses read, Actions read and Metadata read. It does not listen to any GitHub events, and it has no web address that GitHub can call.

Pushboat asks GitHub for a token when it needs one. The token works for one hour and for one repository. It has only three permissions: Contents write, Pull requests write and Checks read. It does not have the Workflows permission, so it cannot change what GitHub runs.

On GitHub, an identity that can push to a repository can also merge there. For this reason, Pushboat does not give this identity to any agent.

**Where the key is.** The private key of the App is in the file `app.pem` in the settings folder. Only your Mac account can read it. Pushboat keeps the tokens in memory, and it gives a token to git for one command at a time.

**To disconnect it,** open **Settings** on GitHub, then **Developer settings**, then **GitHub Apps**. Choose the App and delete it. Then delete `app.pem`.

**If you do not want an App,** you can use your own program that prints a GitHub token. Put its name in the setting `token_command` in `settings.json`. You cannot change this setting on the page, because Pushboat runs the command that it contains.

## GitHub checks and release workflows

Pushboat waits for GitHub's checks in two cases. The first is a workflow on your main branch that runs on pull requests. The second is a main branch that has a rule for required checks. If a job fails, Pushboat reads the end of its log and gives it to the next writer. Pushboat does not start workflows itself.

Be careful with secrets here. GitHub's checks run code that an agent wrote, and that code can use every secret that the workflow has. Pushboat cannot control this. Do not give important secrets to a workflow that runs on pull requests.

## Linear

You can use the tickets of one Linear team instead of GitHub Issues. The pull requests, the checks and the merges are still on GitHub.

**To connect it,** choose Linear in setup and press **Open Linear's key page**. Create a personal API key, paste it and press **Save**. Then choose the team and press **Prepare it**.

If your team has no state called Ready, setup suggests a different state. It tells you how many tickets are in that state, and it asks you before it uses it. If you add a state called Ready later, setup offers to change to it.

**What it can reach.** The key can do everything that you can do in Linear. Pushboat uses it for five kinds of change only. It changes the state and the labels of an issue, and it creates issues, comments and labels. It also marks one issue as blocked by another. Pushboat refuses all other changes before it sends them.

**Linear tickets get fewer safety checks.** In GitHub Issues, Pushboat checks who marked the ticket as ready, and it notices if a person without write access edits the ticket later. In Linear, Pushboat makes sure that an active member moved the ticket to the ready state. A guest, an automation or an integration cannot start a ticket. But Pushboat does not check who wrote the text, and it does not notice an edit after the move. Agents see only the comments from active members who are not guests.

**Where the key is.** The key is in the Keychain of the Mac account that runs Pushboat. The service is `pushboat` and the account is `linear-key`.

**To disconnect it,** delete the key on Linear's key page. Then remove it from the Keychain:

```sh
security delete-generic-password -s pushboat -a linear-key
```

## Claude Code

Each agent is one run of Claude Code in a lane. Pushboat also uses Claude Code for three smaller jobs, and it gives them no tools. These jobs are the investigation of a stopped ticket, the lining up of work, and Ask Claude in the Usage view.

**To connect it,** install Claude Code and sign in once. Pushboat starts Claude Code, but it does not see your sign-in and it does not keep an AI key.

```sh
claude
```

**What an agent gets.** Pushboat starts Claude Code in print mode, with the model that you chose. The agent has six tools: Read, Edit, Write, Glob, Grep and Bash. It has no MCP servers, no slash commands and no skills.

The agent does not use your own Claude Code settings, and it does not save the session. It also does not load your notes files or your memory. Pushboat adds a hook that guards the agent's folder. A writer also gets a second hook, which tells it to hand over its work when the conversation gets too long.

**To disconnect it,** stop Pushboat. Your Claude Code sign-in stays, because it belongs to you.

## Other agents

This version works only with Claude Code. The Agents tab lists the agents that Pushboat finds on your Mac, so today you see one name there.

## Tailscale

Tailscale lets you open the page on your phone or on another device that you own.

**To connect it,** install Tailscale on the Mac and on the phone, and sign in to both with the same account. Then press **Turn on** next to Phone access in setup. Pushboat runs this command for you:

```sh
tailscale serve --bg --https=443 http://127.0.0.1:4870
```

If Tailscale already uses that port for something else, Pushboat does not change it and tells you. On the phone, open `https://` and the Tailscale name of your Mac.

**Who can open it.** Tailscale adds the name of the signed-in person to each request. The page answers only the person who was signed in on the Mac when you pressed **Turn on**. Other people on your Tailscale network see "This page opens only for its owner." Pushboat also refuses a device that has no person signed in. Do not use Tailscale Funnel, because requests from the open internet have no name and the page refuses them.

From your phone, you can do everything except setup. You can approve a merge, and you can change when Pushboat asks you. Keep your phone locked, because a person who holds your unlocked phone can do the same things.

Phone access also adds one more risk, and [Security](security.md) explains it.

**To disconnect it,** press **Turn off** in setup. Pushboat then runs this command:

```sh
tailscale serve --https=443 off
```
