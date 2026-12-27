# Integrations

Pushboat works with GitHub, Claude Code, Linear and Tailscale.

| Service | Do you need it? | Where the secret is |
| --- | --- | --- |
| GitHub, as you | Yes | In GitHub's own tool, `gh` |
| GitHub, as the agents | Yes | In a key file in Pushboat's settings folder |
| Claude Code | Yes | In Claude Code, and a token in the Keychain |
| Linear | Only if your issues are in Linear | In the Keychain |
| Tailscale | Only for the page on your phone | In Tailscale |

[Set it up](setup.md) connects the first three. [Update and remove](update-and-remove.md) removes what Pushboat made. Your own sign-ins stay.

## GitHub, as you

Pushboat uses your own GitHub sign-in, through `gh`. It does not read the sign-in itself.

With it, Pushboat reads issues, pull requests, checks and who has write access. It labels, comments on, closes and creates issues. During setup it adds labels, the issue form and the check command. The practice project creates a repository.

It pushes code with your sign-in in one case only: when you approve a change to what GitHub runs.

The sign-in itself can reach more than your project. A normal sign-in reaches every repository that you can reach. With **Light** or **Off**, setup and the checkup warn you about this. See [Security](security.md).

A token for one repository does not work yet, because GitHub does not let it read checks.

## GitHub, as the agents

The agents have their own GitHub name, a private GitHub App. Its name has the name of your repository, four random characters and `-builder`, unless you gave it another name. Pushboat uses it to fetch your repository, push branches that start with `pushboat/` or `pushboat-line/`, and open and merge pull requests. It also writes a comment on a pull request that names you when a change needs your answer.

The App has these permissions: Contents write, Pull requests write, Checks read, Commit statuses read, Actions read and Metadata read. It receives no events from GitHub.

Each token that Pushboat takes from it works for one hour, for one repository. It has Contents write, Pull requests write and Checks read. It cannot change what GitHub runs. Pushboat gives agents no key and no token. At **Off**, an agent can read your files, and also the key.

The private key is in the file `app.pem` in the settings folder. Only your Mac account can read it.

**Without an App,** put the name of your own program that prints a GitHub token in `token_command` in `settings.json`. You cannot set this on the page, because Pushboat runs that command.

## GitHub checks

Pushboat waits for GitHub's checks in two cases. One is a workflow that runs on pull requests. The other is a branch with a rule for required checks. If your project builds its own releases, the page can run a failed job again when you ask.

What Pushboat does with the result:

- **A job fails.** The next agent gets the lines that name the failure and the end of the log.
- **GitHub cancels a check, or it runs out of time.** Pushboat adds an empty commit, so that GitHub runs it again. It does this one time.
- **GitHub skips every check, or starts none because of a path filter.** Pushboat runs your own check command. If you have none, the reviewer tests the change, and the pull request says that GitHub tested nothing. [Your project's rules](project-rules.md#checkmd) shows how to name files that need no check.
- **GitHub starts no check in 10 minutes, but it should.** Pushboat runs your own check command, if you have one. If you have none, the change waits and says "GitHub has started no test yet". You get one notification for the project. No agent starts, because an agent cannot correct this. Pushboat asks GitHub again after an hour.
- **GitHub forgot only one change.** If a later change has a check, Pushboat asks for the missing one with an empty commit.
- **A required status does not come.** After the other checks, the change waits for it. After 30 minutes, you get a notification with its name, and the other changes merge first.

[When something is stuck](when-stuck.md#a-finished-change-does-not-merge) says what to do.

**How Pushboat merges.** It uses a way to merge that your repository settings and your branch rules both allow. A group of changes needs a merge commit. If your project does not allow merge commits, changes merge one at a time. See [the merge line](merging.md#the-merge-line).

The checks run code that an agent wrote. That code can use every secret that the workflow has. Keep important secrets out of workflows that run on pull requests.

## Claude Code

Each agent is one run of Claude Code in a lane. Pushboat also runs Claude Code with no tools to investigate a stopped issue, to line up work and for **Ask Claude**.

An agent has six tools: Read, Edit, Write, Glob, Grep and Bash. It has no MCP servers and no slash commands. It does not use your Claude Code settings, notes files or memory, and it does not save the session. Pushboat adds hooks that guard its folder and ask for a handover when a chat gets too long.

At **Files hidden** and **Light**, the agent signs in with the token that you made. [Set it up](setup.md) shows how. A token works for one year. To replace it, open **Settings**, then **Agents**, and press **Use another**.

Pushboat runs Claude Code today. Grok Build, Codex and other agents are in the backlog: [tell us which one you want first](https://github.com/patrickjraymond/pushboat/issues/new/choose).

## Linear

You can use the issues of one Linear team instead of GitHub Issues. The pull requests, checks and merges stay on GitHub.

**To connect it:**

1. On the **Issues** step of setup, choose **Linear**.
2. Press **Open Linear**. It opens **Security & Access** in your Linear settings.
3. Under **Personal API keys**, create a key with the name Pushboat.
4. Allow it to read and write, and choose your team.
5. Copy the key, paste it in the field and press **Connect**.
6. If the page asks, choose your **Team**.
7. If your team has no status named Ready, press **Add it** next to **A status named Ready**.
8. If your team has a status named Ready, press **Use it**.
9. Under **Which issues can Pushboat take?**, choose **Every issue in Ready** or **Only with the label pushboat**.

The page says how many issues are in the status now. Pushboat can start all of them, so move out any that you do not want. Use the label if other people or tools also take issues from Ready. Pushboat makes the label if your team does not have it.

If Linear does not let Pushboat add the status, ask an admin of the team to add it. If Linear refuses the key, the field keeps it so that you can correct it. After setup, these choices are in **Settings**, then **Issues**.

**What the key can do.** It can do what you allowed it to do in Linear. Pushboat makes only these changes. It edits and creates issues, adds comments, labels and "blocked by" links, and adds the status Ready.

**Who can start work.** A member of your workspace must move an issue to Ready. A guest, an automation or an integration cannot. If anyone who is not a member changes the text later, the issue waits for a new move. Agents see only the comments of members.

To disconnect, delete the key in Linear and then remove it from the Keychain:

```sh
security delete-generic-password -s pushboat -a linear-key
```

## Tailscale

Tailscale lets you open the page on your phone.

1. Install Tailscale on your Mac and your phone, and sign in to both with the same account.
2. On your Mac, open **Settings**, then **Connections**.
3. Turn on **Your phone**.
4. On your phone, open `https://` followed by the Tailscale name of your Mac.

If Tailscale already shares something else from your Mac, Pushboat leaves it and tells you.

The page answers only one person: the owner of the Tailscale account on this Mac at the time when you turned it on. Others see `This page opens only for its owner.` Do not use Tailscale Funnel.

From your phone you can approve a merge and change when Pushboat asks you. Changes to the repository, tests, issue source and level work only on your Mac. Lock your phone, because a person who holds it can use the page.

Do not turn this on if other people have an account on your Mac. [Security](security.md) explains why.

**To disconnect,** turn off **Your phone**.
