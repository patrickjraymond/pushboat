# Commands

Pushboat has seven commands. You need most of them only for setup or for problems, because you do the daily work on the page.

## pushboat setup

Run this command in the folder of your project. It starts the background job if it does not run yet, and it opens the setup page.

```sh
pushboat setup
```

```
Set up Pushboat at http://127.0.0.1:4870/#setup
```

## pushboat start

Use this command after `pushboat stop`, or after an update. It installs the background job again and starts it.

```sh
pushboat start
```

```
Pushboat is running: http://127.0.0.1:4870
```

If you did not finish setup yet, it prints `Run pushboat setup first.`

## pushboat stop

This command stops Pushboat, and Pushboat does not start again at your next login. The agents finish the step that they are in.

```sh
pushboat stop
```

To stop the agents and the checks too, add `--now`. Pushboat then commits the work of each writer, so you do not lose it.

```sh
pushboat stop --now
```

If you see `Pushboat is still finishing a step. Try again in a minute.`, Pushboat is saving something. Wait a minute and run the command again.

## pushboat status

This command tells you what Pushboat is doing. Its exit code is 0 when Pushboat runs and 1 when it does not.

```sh
pushboat status
```

```
2 lanes running. 1 question for you.
Lanes: 2 of 2. Ready: 3. Waiting: 1. Parked: 0.
  Merge “Sort sightings by date”?
http://127.0.0.1:4870
```

The first line is the same sentence that you see at the top of Overview. Below the counts, you see up to five open questions.

## pushboat check

This command prints the checkup. Its exit code is 1 if a line says that something is broken, so you can use it in a script.

```sh
pushboat check
```

```
Good:         Disk. 212 GB free.
Good:         GitHub. Signed in as you.
Good:         Claude Code. Signed in.
```

## pushboat demo

This command opens the page with a made-up project. You do not need an account or any setup. The demo uses port 4871, or the next port that is free. To close it, press Ctrl-C.

```sh
pushboat demo
```

To save the demo as files, add `--export` and the name of a folder. Then open `index.html` in that folder.

```sh
pushboat demo --export ~/Desktop/pushboat-demo
```

## pushboat profile

This command reads Claude Code's logs on your Mac and shows you where your tokens went. It does not write any files, and it works without setup.

```sh
pushboat profile
```

| Option | What it does |
| --- | --- |
| `--days N` | Sets how many days to read. The default is 14, and the minimum is 1 |
| `--json` | Prints the numbers as JSON |

## The version

```sh
pushboat --version
```

## Use different folders

If you want to run a second copy of Pushboat, or test it, you can move its folders. Set these two variables before you run `pushboat setup` or `pushboat start`. The background job remembers them.

| Variable | What it moves | Default |
| --- | --- | --- |
| `PUSHBOAT_HOME` | The settings folder | `~/Library/Application Support/Pushboat` |
| `PUSHBOAT_LANES` | The lane folders | `~/pushboat-lanes` |

Do not put the lane folders in Desktop, Documents or Downloads. macOS can block a background job from these folders.
