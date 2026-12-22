# Set it up

These steps are written from the code. Nobody has walked them on a clean Mac yet, so treat every result below as expected, not proven.

Setup happens on a page. Nothing changes on GitHub until you press the button that says so, and every button can be pressed twice.

## Before you start: what it will change

**On your Mac**

| What | Where | When |
| --- | --- | --- |
| A background job that starts at login and restarts if it stops | `~/Library/LaunchAgents/io.github.patrickjraymond.pushboat.plist` | When you run `pushboat setup` |
| Its settings, state, history and run transcripts | `~/Library/Application Support/Pushboat/` | When you run `pushboat setup` |
| The page | `http://127.0.0.1:4870`, on this Mac only | While the job runs |
| Lane folders, one copy of your project each | `~/pushboat-lanes/` | At the first ticket |
| The agents' GitHub key | A file in the settings folder that only your Mac account can read | When you press Create it |
| The Linear key, if you use Linear | The Keychain, under the name `pushboat` | When you press Save |
| A Tailscale share of the page, if you want your phone | Tailscale's own settings | When you press Turn on |

It asks for no administrator password and uses no `sudo`.

**On GitHub**

| What | When |
| --- | --- |
| One GitHub App, private to you, named after the repository and ending in `-builder` | When you press Create it |
| That App installed on the one repository | When you press Install it and choose the repository |
| Seven labels: `ready`, `in-progress`, `needs-you`, `urgent`, `high`, `medium`, `low` | When you press Add them |
| One file on the main branch, `.github/ISSUE_TEMPLATE/ticket.yml` | The same button |
| One file on the main branch, `.pushboat/check.md` | Only if you press Add it |

The two files are committed straight to the main branch under your own name. If the branch refuses direct commits, the page says the file was not written and you add it yourself.

## 1. Install

```sh
brew install patrickjraymond/tap/pushboat
```

This line does not work yet. It will once Pushboat is released.

```sh
pushboat --version
```

```
0.1.0
```

## 2. Open setup

Run this inside your project's folder, so setup finds the repository:

```sh
pushboat setup
```

```
Set up Pushboat at http://127.0.0.1:4870/#setup
```

The page opens in your browser.

If it prints `Pushboat did not start.`, the lines after it are the end of its log. The usual cause is another program on port 4870.

## 3. Which Mac account should it run in?

The page offers two and picks neither.

| | My own account | A separate account |
| --- | --- | --- |
| Time | None | The page says about ten minutes more. |
| What an agent can read | Whatever you can: mail, photos, browser sign-ins, SSH keys, other projects | Only what is in that account |
| What an agent can still reach in both | What Pushboat itself keeps in the account it runs in: the `gh` sign-in, the agents' key file, the Linear key, and the page | The same |
| Your own Claude Code chats on the Usage view | Counted | Not counted, and the view says so |

The last row but one matters. A separate account protects your personal files. It does not put Pushboat's own sign-ins out of an agent's reach, because Pushboat runs in the same account as its agents. [Security](security.md) says what to do about that.

**If you pick a separate account.** The page lists four steps. This path has not been walked.

1. Create a standard user in System Settings. The page has a button that opens it.
2. In your own account, stop Pushboat, or it keeps the port. The page stops answering then, so keep it open for the next steps:

```sh
pushboat stop
```

3. Sign in to the new account, install Pushboat there, and sign in to GitHub's tool and to Claude Code there.
4. Run `pushboat setup` there and answer the questions again. Settings live in each account's own Library folder, so your first answers are not carried over.

Two things to know about that account:

- It has to stay logged in. macOS runs an account's background jobs only while it has a session, so after a restart of the Mac nothing runs until you log in to it.
- From your everyday account you can open the page and read it. Buttons answer "The page could not tell who sent that, so nothing was changed." Press them from the separate account, or through phone access.

## 4. Project

Pick the repository from the list. The list holds the repository of the folder you ran setup in, then up to 100 that `gh` can see.

You should see "Its main branch is" with the branch GitHub names as the default.

One install serves one repository.

## 5. Checkup

Each line has a mark, a word and, where something is missing, a button.

| Line | Good | If not |
| --- | --- | --- |
| Git and GitHub's command-line tool | "Signed in to GitHub as" and your name | Run `gh auth login` in Terminal |
| Your GitHub sign-in's reach | No line | "Your GitHub sign-in reaches every repository you can". A warning that does not stop setup. See [Security](security.md) |
| Claude Code | "Signed in. Pushboat starts it and never sees the sign-in." | Install it, or run `claude` in Terminal and sign in |
| The agents' GitHub identity | "Pushboat opens pull requests as" and the App's name | Press **Create it**, then **Install it** |
| Labels and the ticket form | "The repository has them." | Press **Add them** |
| A check command | The command and the file it came from, or "GitHub runs the project's checks on each pull request." | Press **Add it**, or write `.pushboat/check.md` yourself |
| Disk space | 25 GB free or more | Free some space. Tickets are refused below 15 GB |
| Phone access | Optional | See [Integrations](integrations.md) |

**Create it** sends your browser to GitHub with the App already filled in. GitHub asks you to confirm its name. You come back to the setup page, and the line changes to "It is created. Install it on this one repository."

**Install it** opens the App's install page. GitHub offers every repository or selected ones. Take the selected ones and tick this repository alone.

If you come back to "That answer is not for this setup. Press Create it again.", do that.

**A check command.** Setup looks at the top of your project for a `check` or `test` script in `package.json`, a `check` or `test` target in a `Makefile`, `pytest` in `pyproject.toml`, or a `Package.swift`, `Cargo.toml` or `go.mod`. It shows what it found before it writes anything.

**Rules for agents.** Work can start without any. [Your project's rules](project-rules.md) shows how to write them by hand.

## 6. Where are your tickets?

**GitHub Issues.** No key. The line says how many people can add the ready label. On a public repository it adds: "Anyone can read this repository and open a ticket. Only a mark from someone with write access starts one, so read a stranger's ticket before you mark it."

**Linear.** Press **Open Linear's key page**, create a key, paste it and press **Save**. Pick the team, then press **Prepare it**.

The line beside the team says which state starts a ticket and how many tickets are in it now. If your team has no state called Ready, Pushboat asks before it uses another one, such as Todo, because every ticket already in that state starts with Pushboat. To choose tickets one by one, add a state called Ready in Linear. [Integrations](integrations.md) has more on Linear.

## 7. How it starts out

- **Tickets at once.** The page shows your cores and memory and the number of lanes they are enough for. It starts at 2.
- **Merging.** "Ask me every time", "Ask only for protected files" or "Merge by itself". The last is not offered on a public repository. A new install asks every time.

## 8. Start Pushboat

The button stays gray while something is missing, and the line beside it says what: "First" and the list.

Press **Start Pushboat**. You land on Overview. It says "Nothing to do." until a ticket is marked ready.

```sh
pushboat status
```

```
Nothing to do. All 2 lanes are free.
Lanes: 0 of 2. Ready: 0. Waiting: 0. Parked: 0.
http://127.0.0.1:4870
```

To change any answer later, open **Settings**, **General**, **Open setup**.

Next: [Your first ticket](first-ticket.md)
