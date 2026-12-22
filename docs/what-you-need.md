# What you need first

Everything required has a free option. Pushboat itself is free.

## The Mac

| | What Pushboat asks |
| --- | --- |
| macOS | Built and tested on one Mac so far, so the oldest version it runs on is not known |
| Processor | An Apple chip. An Intel Mac has not been tried |
| Memory | It suggests one lane for each 8 GB |
| Disk | New tickets are refused below 15 GB free. It suggests one lane for each 10 GB free |
| Staying on | Agents work only while the Mac is awake. A sleeping Mac pauses them |

The number of lanes this Mac "is enough for" is a rule of thumb from those figures and from the cores: at most 2 lanes for every 5 cores. It is not measured on your project. A new install starts with 2 lanes, and you can set 1 to 8.

Each lane is a full copy of your project plus whatever it builds. A project with large build output needs that much disk for every lane.

## The tools

| Tool | Why | Cost |
| --- | --- | --- |
| Homebrew | Installs Pushboat | Free |
| Python 3.11 or later | Pushboat is written in it and uses nothing beyond its standard library. | Free |
| git | Every lane is a clone | Free |
| GitHub's command-line tool, `gh` | Pushboat reads GitHub, labels tickets and comments through it, signed in as you | Free |
| Claude Code | The agent | Needs a Claude plan that includes Claude Code, or an API key that Claude Code is signed in with |

Check each one:

```sh
git --version
```

```sh
gh auth status
```

It should say you are logged in to github.com.

```sh
claude --version
```

## The accounts

| Account | Free option | What a paid plan adds |
| --- | --- | --- |
| GitHub, with a repository you can administer | A free account, public or private repository | Nothing Pushboat depends on |
| Claude | Any plan that includes Claude Code | A larger allowance, so more lanes for more hours |
| A place for tickets | GitHub Issues | Linear, if your tickets are there already |

You need to be able to create a GitHub App on the repository's account, and to install it on that one repository. Setup does this with you.

## Optional

| Thing | What it is for |
| --- | --- |
| Checks on GitHub (GitHub Actions) | Pushboat waits for them when the project has them. Without them it runs your check command on the Mac |
| Linear | Tickets from Linear instead of GitHub Issues. Needs one key |
| Tailscale | The same page on your phone. Not needed otherwise |
| A separate Mac account | Keeps agents away from your personal files. See [Set it up](setup.md) and [Security](security.md) |

## What your project needs

- A main branch on GitHub.
- A command that checks a change and exits with 0 when it passes, or checks that GitHub runs on pull requests. Setup looks for one and offers what it finds.
- Tickets that say what should be true when they are done.

Next: [Set it up](setup.md)
