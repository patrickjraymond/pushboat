# What you need first

Pushboat is free. Every service that it needs has a free option, except Claude.

## Your Mac

| | What Pushboat needs |
| --- | --- |
| macOS | We do not know the oldest version that works, because Pushboat was built and tested on one Mac |
| Processor | An Apple chip. Nobody has tried Pushboat on an Intel Mac |
| Memory | Pushboat suggests one lane for each 8 GB |
| Disk | Pushboat suggests one lane for each 10 GB of free space. It does not start new tickets if less than 15 GB is free |
| Power | The Mac must be awake. The agents pause when it sleeps |

A lane is a full copy of your project, together with everything that your project builds. If your builds are large, each lane needs that much disk space.

Setup suggests how many lanes your Mac can run. It uses the figures in this table, and it also allows at most 2 lanes for every 5 processor cores. This is only an estimate, because Pushboat does not measure your project. A new install starts with 2 lanes. You can choose any number from 1 to 8.

## The tools

| Tool | Why you need it | Cost |
| --- | --- | --- |
| Homebrew | It installs Pushboat | Free |
| Python 3.11 or later | Pushboat is written in Python. It does not need any other Python packages | Free |
| git | Each lane is a git clone | Free |
| GitHub's command-line tool, `gh` | Pushboat uses it to read GitHub, label tickets and write comments. It uses your own sign-in | Free |
| Claude Code | It is the agent that writes the code | You need a Claude plan that includes Claude Code, or an API key |

Use these three commands to check that the tools are ready:

```sh
git --version
```

```sh
gh auth status
```

```sh
claude --version
```

The second command must say that you are logged in to github.com.

## The accounts

| Account | Free option | What a paid plan gives you |
| --- | --- | --- |
| GitHub, with a repository that you can administer | A free account, with a public or a private repository | Nothing that Pushboat needs |
| Claude | None. You need a plan that includes Claude Code, or an API key | A bigger plan lets you run more lanes for more hours |
| A place for your tickets | GitHub Issues | Linear, if your tickets are already there |

During setup, you create a GitHub App and install it on your repository. The setup page helps you with this step, but your GitHub account must have permission to do it.

## Optional

| Tool | Why you may want it |
| --- | --- |
| Checks on GitHub (GitHub Actions) | If your project has them, Pushboat waits for them. If not, it runs your check command on the Mac |
| Linear | Pushboat can take its tickets from Linear instead of GitHub Issues. You give it one Linear key |
| Tailscale | You can open the page on your phone |
| A separate Mac account | The agents cannot reach your personal files. See [Set it up](setup.md) and [Security](security.md) |

## What your project needs

- The project needs a main branch on GitHub.
- It needs a way to check a change. This can be a command that exits with 0 when the change is good, or checks that GitHub runs on pull requests. Setup looks for a command and shows you what it finds.
- It needs tickets that say what must be true when the work is done.
