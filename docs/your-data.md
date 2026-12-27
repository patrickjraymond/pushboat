# Your data

Pushboat keeps its files on your Mac. This page says what it stores, where, for how long and who can read it. To remove it all, see [Update and remove](update-and-remove.md).

## Who can read it

- **The page.** Every account on your Mac can read it. It shows issue titles, questions and the repository name. It shows no secret.
- **The files.** Pushboat makes its folders for your Mac account only. A disk that ignores who owns a file cannot do this.
- **Agents.** **Files hidden** keeps them out of Pushboat's keys. **Light** stops only mistakes. **Off** does not stop them. See [Security](security.md).
- **Your phone.** If you turn it on, only your own Tailscale account can open the page.

## The settings folder

The folder is `~/Library/Application Support/Pushboat/`.

| File or folder | What is in it | How long it stays |
| --- | --- | --- |
| `settings.json` | Your settings. It holds no secrets | Until you remove it |
| `app.pem` | The key of the agents' GitHub App | Until you remove it |
| `projects/`, one folder for each repository | A copy of the repository with the work of each issue, and where each issue stands. The history of finished issues, their questions and their tokens. The titles and sizes of the chats that worked in the project, with the tokens of that work. The tokens of your other chats as one number, with the size and the folder of each conversation. In `copies/`, up to 20 older copies of where each issue stands | Until you remove it, also after you change the project |
| `history.db` | Claude limits and readings of this Mac | Until you remove it. It only grows |
| `record.tsv` | One line for each step | Until you remove it. It only grows |
| `runs/`, `asks/` | What each agent read, ran and said, with parts of your code. Also the pictures that a reviewer took of a screen | 30 days. You can choose 7 or 90 |
| `job.log` | Pushboat's own log. It can hold issue titles | Above 5 MB, Pushboat keeps the newer half |
| `prompts/` | Your own versions of Pushboat's texts, if you made any | Until you remove it |

The folder also has small state files and markers, for example the pause marker. `newest.json` holds the number of the newest version and when Pushboat looked. While Pushboat gets or sends code, the file `git-sign-in` holds a GitHub token of the agents. Pushboat then removes the file.

To change how long the records stay, open **Settings**, **Work** and set **Full record of each run**.

## Your own chats

Pushboat reads the logs of Claude Code in `~/.claude/projects` to count tokens. For a chat that worked in your project's repository, it keeps the title, the size of the whole conversation, and the tokens of that work. Of other chats, it keeps the tokens as one number for each five minutes. It also keeps the size of each conversation and the folder that it worked in, but no title and no model. It does not save the text of your messages.

## The working copies

The copies are in `~/pushboat-lanes/`, in a folder for each repository. The name of that folder ends in `.noindex`, so macOS search does not read it. If you chose another disk, they are in `pushboat-lanes` at the top of that disk.

Each lane is a copy of your project with what the project built there. A public project starts each issue with a clean copy. A private project keeps its build output for the next issue.

Two more copies are only for tests. `main` is for the main branch. `line` is for finished changes that wait to merge, if this Mac runs the tests.

To remove the copies that no issue uses, press **Clean up** on **This Mac**. You see the button when there is enough to free, or when the disk is nearly full. If less than 15 GB is free, Pushboat removes them itself.

## Other places

| Where | What Pushboat keeps there |
| --- | --- |
| `/private/tmp/`, in a folder that starts with `pushboat-` | Temporary files of each lane |
| The Keychain, service `pushboat` | The Claude token (`claude-token`) and the Linear key (`linear-key`) |
| `~/Library/LaunchAgents/io.github.patrickjraymond.pushboat.plist` | The background job |
| Your browser | If the sidebar is open or closed |
| Tailscale | One share on port 443, if **Your phone** is on |
| GitHub | The App, labels, an issue form, branches that start with `pushboat/` or `pushboat-line/`, pull requests and comments. Also `.pushboat/check.md`, if setup wrote it |
| Linear, if you use it | Status changes, comments, labels and new issues. Also the status Ready, if setup added it |

Anyone who can read the repository can read what Pushboat writes on GitHub. That can include a fault that nobody corrected yet. [Security](security.md#who-can-start-work) says more.
