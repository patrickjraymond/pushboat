# Your data

Everything Pushboat writes stays on your Mac, in three places. Nothing is deleted by itself except where the table says so.

## The settings folder

`~/Library/Application Support/Pushboat/`, readable by your Mac account only.

| File or folder | What it holds | Kept |
| --- | --- | --- |
| `settings.json` | Every setting. No secret | Until you remove it |
| `app.pem` | The private key of the agents' GitHub App | Until you remove it |
| `repo.git/` | Pushboat's own copy of your repository, with every `pushboat/` branch | Until you remove it |
| `lanes.json`, `held.json` | One record for each ticket in work: its step, its lane, the writer's last report, the reason a change was sent back | While the ticket is open |
| `belt.json` | What the belt knows about each open ticket, with the questions it asked | While the ticket is open |
| `answers/` | An answer you pressed, until it is acted on | About 20 seconds |
| `record.tsv` | One line for every step: time, who, ticket, what | For ever. It only grows |
| `history.db` | Finished tickets with their titles, every run with its tokens and model, token counts for every 5 minutes, your chats' titles and sizes, the ids of chat messages already counted, a reading of this Mac for every 5 minutes, Claude's limit readings | For ever. It only grows |
| `runs/` | For every agent run and every check: the brief it was given, its whole output stream, its error output and its exit code | For ever. Nothing deletes them |
| `asks/` | The same for each Ask Claude | For ever |
| `job.log` | The program's own log | The newer half is kept once it passes 5 MB |
| `prompts/` | Your own versions of Pushboat's words, if you made any | Until you remove it |
| `filed.json`, `linear-writes.json`, `linear-marks.json`, `slept.json` | Which tickets Pushboat filed, what it wrote to Linear in the last hour, who marked the Linear tickets in work ready, when the Mac slept during a run | Small, overwritten |
| `HOLD`, `beat`, `told`, `stopped`, `folder`, `manifest-state`, `program.lock`, `lanes.lock`, `sign-in/` | Markers: paused, the last sweep, where setup was started, the one-time code for creating the App | Small, overwritten |

**What the transcripts hold.** A run's stream is everything the agent read and wrote: the ticket, the files it opened, what its commands printed. If your code or a command's output holds something private, it is in `runs/` in plain text. Pushboat never deletes these files. Delete old ones yourself when no ticket is in work:

```sh
find ~/Library/Application\ Support/Pushboat/runs -type f -mtime +30 -delete
```

**What is kept of your own chats.** Sizes, times, models and each chat's title. Never a message.

## The lane folders

`~/pushboat-lanes/`, one folder for each lane: `lane-1`, `lane-2` and so on. Each is a full clone of your project with whatever it built. A hidden folder beside them, `.env`, holds an empty settings folder and a small git settings file for each lane.

A lane that no ticket holds keeps its files until the next ticket cleans it. **This Mac**, **Clean up** removes every lane folder nobody holds, build output and all. A writer's work is committed into `repo.git` before its lane is freed, so cleaning loses none of it. What a reviewer left in a lane is dropped on purpose.

## Outside those two

| What | Where |
| --- | --- |
| The background job | `~/Library/LaunchAgents/io.github.patrickjraymond.pushboat.plist` |
| The Linear key | The Keychain, service `pushboat`, account `linear-key` |
| On GitHub | The App, seven labels, `.github/ISSUE_TEMPLATE/ticket.yml`, `.pushboat/check.md` if setup wrote it, `pushboat/` branches, pull requests, comments |
| On Linear | The `needs-you` label, comments, state changes |
| In Tailscale | One share of port 443, if phone access is on |

## Back up or move to another Mac

The simplest move is a fresh setup on the new Mac. To keep your history, copy `history.db` and `record.tsv` into the new settings folder before the first start. To keep the same GitHub App, copy `app.pem` and the `app` entry of `settings.json` too.

## Update

```sh
brew upgrade pushboat
```

```sh
pushboat start
```

 `pushboat start` replaces the background job with the new version. Agents and checks that are running carry on through it, and the new program picks them up from its records.

## Stop

```sh
pushboat stop
```

```
Pushboat is stopped. Agents already working finish their step. To stop them too: pushboat stop --now
```

It also keeps Pushboat from starting at the next login. The job's file stays where it is, switched off.

```sh
pushboat stop --now
```

```
Pushboat is stopped. Its agents are stopped and their work is saved.
```

## Remove it completely

Homebrew's uninstall removes the program and nothing else. Do these by hand.

1. Turn off phone access in setup, if it is on.
2. Stop it and its agents:

```sh
pushboat stop --now
```

3. Remove the background job's file:

```sh
rm ~/Library/LaunchAgents/io.github.patrickjraymond.pushboat.plist
```

4. Remove the lane folders:

```sh
rm -rf ~/pushboat-lanes
```

5. Remove the settings folder. This deletes the agents' key, the history and every transcript:

```sh
rm -rf ~/Library/Application\ Support/Pushboat
```

6. Remove the Linear key from the Keychain, if you used Linear, and delete the key on Linear's key page:

```sh
security delete-generic-password -s pushboat -a linear-key
```

7. Uninstall the program:

```sh
brew uninstall pushboat
```

8. On GitHub: delete the App under your account's developer settings. Delete the labels you no longer want. Delete `.github/ISSUE_TEMPLATE/ticket.yml` and the `.pushboat` folder from the repository if you do not want them. Delete any `pushboat/` branch that is left.

Your `gh` and Claude Code sign-ins are your own and are not touched.

Next: [When something is stuck](when-stuck.md)
