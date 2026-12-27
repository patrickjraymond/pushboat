# Set it up

You do the setup on a web page on your Mac, in six steps: **Sign in**, **Project**, **Agents**, **Tests**, **Issues** and **Settings**. Read [What you need first](what-you-need.md) before you start.

## Install Pushboat

Paste this line in Terminal:

```sh
brew install patrickjraymond/tap/pushboat && pushboat setup
```

Homebrew can ask you two times: if you trust this one app, and if it can install it. Press `y`. The last part opens the setup page in your browser. Terminal shows its address:

```
Set up Pushboat at http://127.0.0.1:4870/#setup
```

If you close the page, run `pushboat setup` again. Run it in the folder of your project, so that setup can find your repository.

If you see `Pushboat did not start.`, read the lines below it. They are the end of Pushboat's log.

### Leave the background job on

When setup opens, macOS can show a notice about background activity. It is about Pushboat's background job. Leave it on. Without this job, Pushboat does not run and its page does not open.

If you turned it off, turn it on again:

1. Open **System Settings**, **General**, **Login Items & Extensions**.
2. Find the list of apps that can run in the background. In macOS 27, it is **Background App Activity**. In macOS 26, it is **App Background Activity**. In macOS 15, it is **Allow in the Background**.
3. Turn on **pushboat**.
4. If you did not finish setup, run `pushboat setup` in Terminal. If you did, run `pushboat start`. Both show the address of the page.

### Go through the steps

On each step, **Continue** is gray until the step is complete. The line beside it says what to do.

## 1. Sign in

Pushboat needs GitHub and Claude.

**GitHub.** Press **Sign in**. A code appears. Press **Open GitHub** and enter the code there. The setup page continues by itself. If Pushboat cannot find GitHub's tool, `gh`, the page shows a command that installs it.

**Claude Code.** If it is not on your Mac, press **Install it**. Pushboat runs Anthropic's own install script. If the page says to sign in, run `claude` in Terminal and sign in.

**Claude's token.** Your agents cannot open your Keychain, so Claude needs a token of its own.

1. On the page, press **Copy the command**. The command is `claude setup-token`.
2. Open Terminal, paste the command and press Return.
3. Allow the request in your browser.
4. Copy the long line that starts with `sk-ant-`.
5. Paste it in the field and press **Save**.

You need a paid Claude plan to make this token.

**Your files.** A new project starts at **Files hidden**. An agent sees its copy of your project and the tools on your Mac. Your other files and your sign-ins stay hidden. Claude's own sign-in goes with the agent, and agents can use the internet.

The other two levels are **Light** and **Off**. You can change the level later in **Settings**, then **Agents**. [Security](security.md) compares the three.

## 2. Project

Choose your project in the **Repository** list. The list shows every repository that you can change. If you ran setup in the folder of a project, Pushboat chooses it for you. Start with a repository that you can afford to break.

Then choose the **Branch**. Each change starts from this branch and goes back into it.

If your repository is not in the list, press **Show me**. The page gives the possible reasons. If another person owns the repository, they must allow the agents to use it.

**To try Pushboat first,** press **Use a practice project**. Pushboat makes a private repository with the name `pushboat-practice` on your GitHub account. It holds a small bird list with tests and four issues. You need Node.js for it. To install Node.js, run `brew install node`.

Pushboat works on one project at a time. If you change to another project later, the page asks first. **Change** removes the working copies of the old project. Pushboat keeps one copy of that repository on your Mac, with the work on each issue. **Overview**, **History**, **Usage** and the bell then show only the new project. The issues of the old one are there again when you go back.

If your issues are in Linear, Pushboat pauses after the change, because it still takes issues from the same team. In **Settings**, **Issues**, choose the team or the label for the new project. Then press **Resume**.

## 3. Agents

The agents get their own name on GitHub, so you see which changes are theirs.

1. Press **Create it**. GitHub opens with the details filled in.
2. Press the green button on GitHub. If GitHub says that another App has this name, change it there. Any name works. You come back to the setup page.
3. Press **Allow it**. GitHub opens again.
4. On GitHub, choose **Only select repositories** and pick your repository.

The page then shows **Allowed**. The name is a private GitHub App. It starts with the name of your repository and ends in `-builder`, for example `birdlist-3fa9-builder`.

If the page says `That answer is not for this setup. Press Create it again.`, press **Create it** again.

## 4. Tests

Pushboat must know how to test a change. If GitHub already tests your project, the page says **GitHub tests your project**, and you can continue. If the command is already in your project, the page says **Saved**.

If not, do one of these:

- Choose the command that Pushboat found, or choose **Use a command** or **Use another command** and type yours. Then press **Test it**.
- If you have no tests, choose **I do not have tests yet**. Press **Copy the prompt** and paste it into Claude Code, in the folder of your project. Then press **Look again**.

Pushboat runs the command in a new copy of your project. If it passes, the page says **It works**. Pushboat then writes the command to `.pushboat/check.md` and commits it to your branch in your name. If the branch does not accept this commit, the page tells you that it could not write the file.

If it fails:

1. Press **Show what it said** to read the output, if the page shows that button.
2. If the page asks to try without the sandbox, press **Try it once** only for code that you trust. The code then runs with all your rights.
3. If the page says **It passes with Light**, read the warning. Then press **Use Light** or correct your tests.

If the page says **This command needs a small change**, press **Use this command**.

## 5. Issues

An issue is one small piece of work. Choose where you keep yours.

**GitHub Issues.** Press **Add them**. Pushboat adds these labels: `ready`, `in-progress`, `needs-you`, `ask-me`, `report`, `urgent`, `high`, `medium` and `low`. It also commits the issue form `.github/ISSUE_TEMPLATE/ticket.yml` to your default branch.

**Linear.** Connect your team with a key. [Integrations](integrations.md#linear) gives the steps.

## 6. Settings

The page starts with safe choices. You can change them here or later in **Settings**.

**When should Pushboat ask you?**

- **Ask me before each change goes in.** A new install starts here.
- **Ask me only for important files.** For example, the list of packages, build scripts, or signing files.
- **Do not ask me** (experimental). The page asks you to confirm. A public repository cannot use this choice.

[Merging](merging.md) says what always asks.

**Issues at the same time.** Each issue gets its own lane. A lane is the agent's own copy of your project. A new install starts with 2 lanes, and you can choose 1 to 8.

**Where should the working copies go?** You see this only if your Mac has an external drive. The startup disk is right for most projects.

Press **Open Pushboat**. You see a list of your open issues, with the title **Choose what to start**. If you have no open issues, you see **Make your first issues**. Next, read [Your first issue](first-issue.md), and [start with a coordinator chat](coordinator.md).

## What setup changes

**On your Mac**

| What | Where | When |
| --- | --- | --- |
| A background job that starts when you log in | `~/Library/LaunchAgents/io.github.patrickjraymond.pushboat.plist` | When you run `pushboat setup` |
| Settings, history and run records | `~/Library/Application Support/Pushboat/` | When you run `pushboat setup` |
| The page | `http://127.0.0.1:4870`, or the next free port | While the background job runs |
| Claude Code | Where Anthropic's script puts it | When you press **Install it** |
| Your GitHub sign-in | In `gh` | When you sign in |
| Claude's token | The Keychain, under `pushboat` | When you press **Save** |
| The key for the agents' GitHub name | `app.pem` in the settings folder | When you press **Create it** |
| The working copies | `~/pushboat-lanes/`, or the disk that you choose | At the first test or the first issue |
| A Linear key, if you use Linear | The Keychain, under `pushboat` | When you press **Connect** |

**On GitHub**

| What | When |
| --- | --- |
| A private GitHub App for the agents | When you press **Create it** |
| That App on your repository | When you press **Allow it** and confirm on GitHub |
| Nine labels and the issue form | When you press **Add them** |
| The file `.pushboat/check.md` | When a test of your command passes |
| The repository `pushboat-practice` | Only when you press **Use a practice project** |

To remove all of this, see [Update and remove](update-and-remove.md).

## Change an answer later

Open **Settings**. **Project** has the repository, the agents' name and the tests. **Issues** has the place for your issues. **Work** has the merge choice and the lanes. **Agents** has the level.
