# Start here

Pushboat is a free, open source Mac app that takes your issues from ready to merged with your coding agents, without a model coordinating the work.

The demo is the fastest way to see what it does. It is the real page with a made-up project behind it, so you can press every button safely.

[Open the demo](demo/index.html){: .go}
{: .acts}

The **Situation** menu shows you how the page looks at six different moments: Questions waiting, All running, Nothing can start, Claude limit reached, GitHub offline and Nothing to do. You can find the menu at the lower left, or at the top on a phone.

In **Questions waiting**, answer the three questions. Then look at the row **Merge line** under the lanes. Two finished changes are in one test there. In a real project, they then merge together.

If you reload the demo, the project starts again from the beginning. The demo keeps the color, the look and the text size that you chose. The links to issues do not work, because the project does not exist.

## Run the demo on your Mac

You can also run the demo on your own Mac after you install Pushboat. [Set it up](setup.md) has the install command. The demo does not need an account or any setup.

```sh
pushboat demo
```

```
The demo is at http://127.0.0.1:4871/. Press Ctrl-C to close it.
```

The demo opens in your browser. If another program uses port 4871, Pushboat takes the next free port and prints that address.

## See where your tokens go

This command is useful even if you do not use the rest of Pushboat. It reads the logs that Claude Code keeps on your Mac, and it does not write any files.

```sh
pushboat profile
```

It shows the tokens that you used in the last 14 days, by kind and by model. It also lists your biggest chats, and it shows what Claude had to read again.

## The word experimental

Some features have the word **experimental** beside them. They are new, so they can have more faults. If one gives you a problem, [tell us](https://github.com/patrickjraymond/pushboat/issues/new/choose).

## What to read next

- If you want to install Pushboat, start with [What you need first](what-you-need.md).
- If you installed Pushboat, [start with a coordinator chat](coordinator.md). It helps you with the first issues.
- If you want to know what an agent can do to your Mac, read [Security](security.md).
- If you want to change the code, read [How it works](how-it-works.md).
