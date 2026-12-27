# Update and remove

## Update

Pushboat looks for a newer version one time each day. If there is one, **Overview** shows a card with the command, and your Mac shows a notification if notifications are on. Pushboat installs nothing by itself. To switch this off, open **Settings**, **General** and turn off **Tell me about a new version**.

The version is in the sidebar and in **Settings**, **General**. [CHANGELOG.md](https://github.com/patrickjraymond/pushboat/blob/main/CHANGELOG.md) says what is new. To hear of security problems too, watch the repository on GitHub and choose **Security alerts**.

1. Press **Pause**. Wait until **Lanes running** on **Overview** shows 0. An agent that works during the update can lose its run.
2. Get the new version. Use the full name. With the short name, Homebrew can use a list that is up to one day old:

```sh
brew upgrade patrickjraymond/tap/pushboat
```

3. Pushboat starts the new version by itself. On the page, press **Resume**.

If the page still shows the old version, run `pushboat stop`, then `pushboat start`. If it does not start, run `pushboat status`.

If you added [the issue skill](issue-skill.md), run `gh skill update pushboat-issues` too.

## Remove

Do these steps in order. Step 7 deletes your settings, the records of the runs and all work that is not on GitHub yet.

1. If **Your phone** is on, turn it off in **Settings**, **Connections**.
2. Stop Pushboat and its agents:

```sh
pushboat stop --now
```

3. Remove the Claude token from the Keychain:

```sh
security delete-generic-password -s pushboat -a claude-token
```

4. Remove the Linear key from the Keychain:

```sh
security delete-generic-password -s pushboat -a linear-key
```

5. If you do not use `gh` for other work, remove its sign-in to GitHub:

```sh
gh auth logout
```

6. Uninstall the app, and remove its source from Homebrew:

```sh
brew uninstall pushboat
brew untrust --formula patrickjraymond/tap/pushboat
brew untap patrickjraymond/tap
```

7. Remove the background job, the settings folder and the working copies:

```sh
rm -rf ~/Library/LaunchAgents/io.github.patrickjraymond.pushboat.plist ~/Library/Application\ Support/Pushboat ~/pushboat-lanes
```

8. If you chose another disk for the working copies, delete the folder `pushboat-lanes` at the top of that disk.

If step 3 or 4 says that it cannot find the item, you had none. Go on.

In step 6, Homebrew also removes `gh` and Python 3.14, if it installed them for Pushboat and no other program needs them.

If you added [the issue skill](issue-skill.md#turn-it-off-or-remove-it), it stays with your coding agent. Delete its folder `pushboat-issues`.

Temporary files can stay in `/private/tmp`, in a folder with a name that starts with `pushboat-`. You can delete that folder.

If you could not turn off the phone link in step 1, run `tailscale serve --https=443 off`.

## Clean up GitHub and your accounts

1. On GitHub, open **Settings**, **Developer settings**, **GitHub Apps**. For an organization, open its settings.
2. Delete the App of the agents. Its name ends in `-builder`, for example `birdlist-3fa9-builder`. If you gave it another name, look for that name. Its key then opens nothing.
3. In your repository, delete what you do not want to keep:

- the folder `.pushboat`
- the file `.github/ISSUE_TEMPLATE/ticket.yml`
- the labels `ready`, `in-progress`, `needs-you`, `ask-me` and `report`
- the labels `urgent`, `high`, `medium` and `low`, if your project does not use them
- branches that start with `pushboat/` or `pushboat-line/`

4. Cancel the Claude token. It works for one year, also after you delete it from the Keychain. Anthropic's help says how to cancel one.
5. If you used Linear, delete the key there: **Settings**, **Security & access**. In your team, you can also delete the status Ready and the labels `needs-you` and `pushboat`. Keep the ones that you use.

If you made the practice project, you can delete that repository too. Claude Code stays on your Mac.
