# Set it up

You do most of the setup on a web page that Pushboat opens for you. Pushboat does not change anything on GitHub until you press a button that says so. If you press a button twice, nothing breaks.

We wrote these steps from the code, and nobody has followed them on a clean Mac yet. Some details can be different on yours.

## What setup changes

**On your Mac**

| What | Where | When |
| --- | --- | --- |
| A background job. It starts when you log in, and it starts again if it stops | `~/Library/LaunchAgents/io.github.patrickjraymond.pushboat.plist` | When you run `pushboat setup` |
| The settings, the history and a record of each agent run | `~/Library/Application Support/Pushboat/` | When you run `pushboat setup` |
| The page | `http://127.0.0.1:4870`, on this Mac only | While the background job runs |
| The lane folders. Each one is a copy of your project | `~/pushboat-lanes/` | When the first ticket starts |
| The GitHub key for the agents | A file in the settings folder that only your Mac account can read | When you press **Create it** |
| The Linear key, if you use Linear | The Keychain, with the name `pushboat` | When you press **Save** |
| A Tailscale share of the page, if you use your phone | Tailscale's own settings | When you press **Turn on** |

Setup does not ask for an administrator password, and it does not use `sudo`.

**On GitHub**

| What | When |
| --- | --- |
| A GitHub App that is private to you. Its name is the name of your repository with `-builder` at the end | When you press **Create it** |
| The App on your repository | When you press **Install it** and choose the repository |
| Seven labels: `ready`, `in-progress`, `needs-you`, `urgent`, `high`, `medium`, `low` | When you press **Add them** |
| The file `.github/ISSUE_TEMPLATE/ticket.yml` on the main branch | When you press **Add them** |
| The file `.pushboat/check.md` on the main branch | Only if you press **Add it** |

Pushboat commits the two files directly to the main branch, in your name. If your main branch does not accept direct commits, the page tells you, and you add the file yourself.

## 1. Install Pushboat

```sh
brew install patrickjraymond/tap/pushboat
```

This command does not work yet, because Pushboat is not released. After the release, use this command to make sure that the install worked:

```sh
pushboat --version
```

```
0.1.0
```

## 2. Open the setup page

Go to your project's folder in Terminal, so that setup can find the repository. Then run this command:

```sh
pushboat setup
```

```
Set up Pushboat at http://127.0.0.1:4870/#setup
```

The page opens in your browser.

If you see `Pushboat did not start.` instead, read the lines below it. They are the end of Pushboat's log. The usual cause is another program that already uses port 4870.

## 3. Choose a Mac account

You can run Pushboat in your own Mac account, or you can make a separate account for it. The page shows you both and lets you choose.

| | Your own account | A separate account |
| --- | --- | --- |
| Extra time | None | About ten minutes, by the page's estimate |
| What an agent can read | Everything that you can read: mail, photos, browser sign-ins, SSH keys and other projects | Only the files in that account |
| What an agent can reach in both cases | The things that Pushboat keeps for itself: the `gh` sign-in, the agents' key file, the Linear key and the page | The same |
| Your own Claude Code chats in the Usage view | Included | Not included. The view tells you this |

A separate account protects your personal files. It does not protect Pushboat's own sign-ins, because Pushboat and its agents run in the same account. [Security](security.md) tells you how to lower that risk.

**If you choose a separate account,** the page shows you these four steps. Nobody has tried them yet.

1. Create a standard user in System Settings. The page has a button that opens the correct screen.
2. Stop Pushboat in your own account, because only one copy can use the port. The setup page then stops answering, so keep it open to read the next steps.

```sh
pushboat stop
```

3. Log in to the new account. Install Pushboat there, and sign in to `gh` and to Claude Code.
4. Run `pushboat setup` in the new account and answer the questions again. Pushboat does not copy your first answers, because each Mac account has its own settings.

You also need to know two things about a separate account:

- The account must stay logged in. If the Mac restarts, Pushboat does not run until you log in to that account again.
- You can open the page from your everyday account, but the buttons do not work there. The page answers "The page could not tell who sent that, so nothing was changed." To press a button, use the separate account or your phone.

## 4. Choose the project

Choose your repository from the list. The first one is the repository of the folder where you ran setup. Below it, you see up to 100 other repositories that `gh` can find.

The page then shows "Its main branch is" and the name of your default branch on GitHub.

You can use one install of Pushboat for one repository only.

## 5. Fix what the checkup finds

The checkup looks at everything that Pushboat needs. If something is missing, its line has a button or tells you what to do.

| Line | What you see when it is good | What to do if it is not |
| --- | --- | --- |
| Git and GitHub's command-line tool | "Signed in to GitHub as" and your name | Run `gh auth login` in Terminal |
| The reach of your GitHub sign-in | No line | You see "Your GitHub sign-in reaches every repository you can". This is a warning, and you can continue. [Security](security.md) explains the risk |
| Claude Code | "Signed in. Pushboat starts it and never sees the sign-in." | Install Claude Code, or run `claude` in Terminal and sign in |
| The agents' GitHub identity | "Pushboat opens pull requests as" and the name of the App | Press **Create it**, then **Install it** |
| Labels and the ticket form | "The repository has them." | Press **Add them** |
| A check command | The command and the file where Pushboat found it, or "GitHub runs the project's checks on each pull request." | Press **Add it**, or write `.pushboat/check.md` yourself |
| Disk space | 25 GB or more is free | Make more space. Pushboat does not start tickets below 15 GB |
| Phone access | This is optional | See [Integrations](integrations.md) |

**Create it** opens GitHub with the details of the App already filled in. GitHub asks you to confirm the name. After you confirm, you return to the setup page, and the line says "It is created. Install it on this one repository."

**Install it** opens GitHub's install page for the App. GitHub lets you choose all your repositories or only some of them. Choose only this repository.

If the page says "That answer is not for this setup. Press Create it again.", press **Create it** again.

**The check command.** Pushboat looks in the top folder of your project for a command that it can use. It looks for a `check` or `test` script in `package.json`, a `check` or `test` target in a `Makefile`, and `pytest` in `pyproject.toml`. It also looks for `Package.swift`, `Cargo.toml` and `go.mod`. It shows you the command before it writes anything.

**Rules for the agents.** You can start without rules and add them later. [Your project's rules](project-rules.md) shows you how.

## 6. Choose where your tickets are

**GitHub Issues.** You do not need a key. The page tells you how many people can add the ready label. If your repository is public, it also says: "Anyone can read this repository and open a ticket. Only a mark from someone with write access starts one, so read a stranger's ticket before you mark it."

**Linear.** Press **Open Linear's key page** and create a key. Paste the key into the setup page and press **Save**. Then choose your team and press **Prepare it**.

The page tells you which Linear state starts a ticket, and how many tickets are in that state now. If your team has no state called Ready, Pushboat asks before it uses a different one, such as Todo. Be careful here, because every ticket that is already in that state will start. If you want to choose tickets one at a time, add a state called Ready in Linear first. [Integrations](integrations.md) tells you more about Linear.

## 7. Choose how it starts

- **Tickets at once.** The page shows your processor cores, your memory and the number of lanes that it suggests. A new install starts with 2.
- **Merging.** You can choose "Ask me every time", "Ask only for protected files" or "Merge by itself". A new install asks you every time. The last option is not available for a public repository.

## 8. Start Pushboat

Press **Start Pushboat**. If something is still missing, the button is gray. The line next to it starts with "First" and lists what you need to do.

When Pushboat starts, you see the Overview. It says "Nothing to do." until you mark a ticket as ready.

You can also check from Terminal:

```sh
pushboat status
```

```
Nothing to do. All 2 lanes are free.
Lanes: 0 of 2. Ready: 0. Waiting: 0. Parked: 0.
http://127.0.0.1:4870
```

If you want to change an answer later, open **Settings**, then **General**, and press **Open setup**.
