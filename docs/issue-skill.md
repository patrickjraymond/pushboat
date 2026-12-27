# The issue skill

The issue skill turns your idea or your plan into small issues that a coding agent can finish, in the right order. It also examines the issues that you have.

The skill is optional, and it works without Pushboat.

## Why use it

An agent cannot ask you a question while it works. If an issue is not clear, the agent guesses. If an issue is too large, Pushboat does not start it. The skill finds these problems before an agent starts.

Do you already use skills to plan, for example from [Matt Pocock](https://github.com/mattpocock/skills) or [Addy Osmani](https://github.com/addyosmani/agent-skills)? Keep using them. Give the plan to this skill, and it writes the issues.

## What it does

| You want | What you get |
| --- | --- |
| Issues from an idea or a plan | The skill reads your project and asks you five questions at most. It splits the work into small issues and puts them in order. It also says which issue waits for which |
| A look at the issues that you have | A report. It shows which issues Pushboat does not start, which ones an agent cannot finish, and which ones are done already. For each one, it says how to correct it |

The skill shows you the list before it saves an issue. It changes an issue only if you tell it to. It does not mark an issue as ready, so nothing starts by itself. You decide what to build.

## What an issue looks like

```markdown
# The list shows the newest entry first

Expected size: 60 lines, 3 files

### Goal

The list of entries shows the newest entry at the top.

### Done when

- A new entry is the first one in the list.
- The order stays the same after a restart.

### Where

- `src/list.js`: sort the entries by date.
- `tests/order.test.js`: a new file, with a test for the order.

### How to check

npm test
```

The skill writes in short, plain sentences. It does not correct the language of your own issues, unless you ask it to.

## What it works with

| Part | What works |
| --- | --- |
| Issue tools | GitHub Issues and Linear |
| Coding agents | Claude Code, Grok Build, Codex, and other agents that read [Agent Skills](https://agentskills.io) |
| Chat apps | The Claude app, with a ZIP file |
| Pushboat | Not necessary. With Pushboat on the same Mac, the skill uses your own settings and reads your open issues directly |

For GitHub Issues, the skill uses `gh`. For Linear, it uses the Linear connector of your coding agent. Without them, the skill gives you the text to paste. The checker in the skill uses Python 3.9 or later.

## Add it

Run this in the folder of your project:

```sh
gh skill install patrickjraymond/pushboat pushboat-issues
```

`gh` is GitHub's own tool. You have it if you installed Pushboat with Homebrew. It must be version 2.90 or later. It asks which coding agent you use, and if you want the skill in this project or in all your projects. It also warns you that GitHub did not examine the skill. It does this for each skill.

If you use the `skills` tool from Vercel, which needs Node.js, run this in its place:

```sh
npx skills add patrickjraymond/pushboat
```

To read the skill before you add it, run `gh skill preview patrickjraymond/pushboat pushboat-issues`.

In the Claude app, download [pushboat-issues.zip](https://github.com/patrickjraymond/pushboat/releases/latest/download/pushboat-issues.zip) and upload it as a skill. [Anthropic's help](https://support.claude.com/en/articles/12512180-use-skills-in-claude) shows the steps. The app cannot read the project on your Mac, so give it the necessary facts.

## Use it

Open your coding agent in the folder of your project, and write one of these:

- "Use the pushboat-issues skill. Turn this plan into issues."
- "Use the pushboat-issues skill. Are my issues ready for Pushboat?"

In Claude Code, you can also type `/pushboat-issues`. Read the list that you get. If you approve it, the skill saves the issues. Then select them in Pushboat and press **Start**.

## Update it

The skill has the same version number as Pushboat. An update of Pushboat does not update the skill. Run this after you update Pushboat:

```sh
gh skill update pushboat-issues
```

If you added it with `npx`, run `npx skills update`.

## Turn it off or remove it

The skill does nothing until you or your agent uses it. To remove it, delete its folder. Your issues stay as they are.

1. Find which agents have the skill:

```sh
gh skill list
```

2. Delete the folder `pushboat-issues` from the skills folder of that agent. These are the usual folders:

| Agent | For all projects | For one project |
| --- | --- | --- |
| Claude Code | `~/.claude/skills` | `.claude/skills` |
| Codex | `~/.agents/skills` | `.agents/skills` |

In the Claude app, open the list of your skills. There you can stop the skill or delete it.
