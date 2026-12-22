# Your data

Pushboat keeps its files on your Mac, in two folders and a few other places. This page lists all of them. It also tells you how to update, move, stop and remove Pushboat.

## The settings folder

The folder is `~/Library/Application Support/Pushboat/`. Only your Mac account can read it.

| File or folder | What is in it | How long it stays |
| --- | --- | --- |
| `settings.json` | All settings. It contains no secrets | Until you remove it |
| `app.pem` | The private key of the agents' GitHub App | Until you remove it |
| `repo.git/` | Pushboat's own copy of your repository, with every `pushboat/` branch | Until you remove it |
| `lanes.json`, `held.json` | One entry for each ticket in work: its step, its lane, the writer's last report, and the reason if the change was sent back | While the ticket is open |
| `belt.json` | What Pushboat knows about each open ticket, and the questions that it asked | While the ticket is open |
| `answers/` | An answer that you gave, before Pushboat acts on it | About 20 seconds |
| `record.tsv` | One line for each step: the time, who did it, the ticket and the action | Always. The file only grows |
| `history.db` | The finished tickets with their titles. Every run, with its tokens and model. The token counts and one reading of this Mac for every 5 minutes. The titles and sizes of your chats, and the ids of the chat messages that Pushboat already counted. Claude's limits | Always. The file only grows |
| `runs/` | For each agent run and each check: the instructions, the full output, the errors and the exit code | Always. Pushboat does not delete these files |
| `asks/` | The same information for each Ask Claude | Always |
| `job.log` | Pushboat's own log | When the log is larger than 5 MB, Pushboat keeps the newer half |
| `prompts/` | Your own versions of Pushboat's texts, if you made any | Until you remove it |
| `filed.json`, `linear-writes.json`, `linear-marks.json`, `slept.json` | The tickets that Pushboat created, what it wrote to Linear in the last hour, who marked the Linear tickets as ready, and when the Mac slept during a run | These files are small, and Pushboat replaces them |
| `HOLD`, `beat`, `told`, `stopped`, `folder`, `manifest-state`, `program.lock`, `lanes.lock`, `sign-in/` | Small markers. For example, they show that Pushboat is paused, when it last looked at your tickets, or where you started setup. One is the one-time code that creates the App | These files are small, and Pushboat replaces them |

**Your code can be in the saved runs.** The `runs/` folder contains everything that an agent read and wrote: the ticket, the files that it opened, and the output of its commands. If your code or the output contains private information, that information is in `runs/` as plain text. Pushboat does not delete these files, so you must do it.

This command deletes the files that are older than 30 days. Before you run it, make sure that no ticket is in work.

```sh
find ~/Library/Application\ Support/Pushboat/runs -type f -mtime +30 -delete
```

**Your own chats.** For each chat, Pushboat saves the title, the models, the size of each step, and the number of tokens for every 5 minutes. It does not save the text of any message.

## The lane folders

The lanes are in `~/pushboat-lanes/`, in folders called `lane-1`, `lane-2` and so on. Each one is a full clone of your project, with everything that the project built. There is also a hidden folder called `.env`. It contains an empty settings folder and a small git settings file for each lane.

After a ticket is done, its files stay in the lane until the next ticket starts there. To delete the folders of all free lanes, open **This Mac** and press **Clean up**. You see this button only if these folders contain more than 5 GB, or if your disk is nearly full. You do not lose any work of a writer, because Pushboat commits it to `repo.git` before it frees the lane. Pushboat does not save the files that a reviewer leaves in a lane.

## Other places

| What | Where |
| --- | --- |
| The background job | `~/Library/LaunchAgents/io.github.patrickjraymond.pushboat.plist` |
| The Linear key | In the Keychain, with the service `pushboat` and the account `linear-key` |
| On GitHub | The App, the seven labels, `.github/ISSUE_TEMPLATE/ticket.yml`, the `pushboat/` branches, the pull requests and the comments. Also `.pushboat/check.md`, if setup wrote it |
| In Linear | The `needs-you` label, the comments and the state changes |
| In Tailscale | One share on port 443, if phone access is on |

## Move to another Mac

The simplest way is to do a new setup on the new Mac. If you want to keep your history, copy `history.db` and `record.tsv` into the new settings folder before you start Pushboat there. If you want to keep the same GitHub App, also copy `app.pem` and the `app` entry of `settings.json`.

## Update Pushboat

```sh
brew upgrade pushboat
```

```sh
pushboat start
```

 The second command starts the new version. It does not interrupt the agents and checks that are running, and the new version continues with them.

## Stop Pushboat

```sh
pushboat stop
```

```
Pushboat is stopped. Agents already working finish their step. To stop them too: pushboat stop --now
```

After this command, Pushboat also does not start at your next login. The file of the background job stays on your Mac, but it is off.

If you also want to stop the agents, use this command:

```sh
pushboat stop --now
```

```
Pushboat is stopped. Its agents are stopped and their work is saved.
```

## Remove Pushboat

Homebrew removes only the program. To remove everything, do these steps in order.

1. If phone access is on, turn it off in setup.
2. Stop Pushboat and its agents:

```sh
pushboat stop --now
```

3. Remove the file of the background job:

```sh
rm ~/Library/LaunchAgents/io.github.patrickjraymond.pushboat.plist
```

4. Remove the lane folders:

```sh
rm -rf ~/pushboat-lanes
```

5. Remove the settings folder. This deletes the agents' key, your history and all saved runs.

```sh
rm -rf ~/Library/Application\ Support/Pushboat
```

6. If you used Linear, remove the key from the Keychain. Then delete the key on Linear's key page.

```sh
security delete-generic-password -s pushboat -a linear-key
```

7. Uninstall the program:

```sh
brew uninstall pushboat
```

8. On GitHub, delete the App in the developer settings of your account.
9. In your repository, delete the labels that you no longer want and the `pushboat/` branches. If you do not want to keep them, also delete `.github/ISSUE_TEMPLATE/ticket.yml` and the `.pushboat` folder.

Your sign-ins to `gh` and Claude Code stay as they are, because they belong to you.
