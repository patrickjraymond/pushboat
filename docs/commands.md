# Commands

You do the daily work on the page. You need these commands for setup, updates and problems.

## pushboat setup

Run this command in the folder of your project. It starts the background job if necessary and opens the setup page.

```sh
pushboat setup
```

```
Set up Pushboat at http://127.0.0.1:4870/#setup
```

If port 4870 is in use, Pushboat takes the next free port and prints that address.

## pushboat start

Use this command after `pushboat stop`. It installs the background job again and starts it.

```sh
pushboat start
```

```
Pushboat is running: http://127.0.0.1:4870
```

If setup is not complete, it prints `Run pushboat setup first.`

## pushboat stop

This command stops Pushboat. Pushboat then does not start at your next login. Agents that work now finish their step.

```sh
pushboat stop
```

To stop the agents and the checks too, add `--now`. Pushboat saves their work.

```sh
pushboat stop --now
```

If you see `Pushboat is still finishing a step. Try again in a minute.`, wait and run the command again.

## pushboat status

This command shows what Pushboat does now.

```sh
pushboat status
```

```
2 lanes running. 1 question for you.
Lanes: 2 of 2. Ready: 3. Waiting: 1. Parked: 0.
  Merge “Sort sightings by date”?
http://127.0.0.1:4870
```

Below the counts, you see up to five open questions. The exit code is 1 when Pushboat does not run.

## pushboat check

This command prints the checkup.

```sh
pushboat check
```

```
Good:         Disk. 212 GB free.
Good:         Claude Code. Signed in.
```

The exit code is 1 if a line says that something is broken.

## pushboat demo

This command opens the page with a made-up project. It needs no setup. It uses port 4871 or the next free port. To close it, press Ctrl-C.

```sh
pushboat demo
```

To save the demo as files, add `--export` and a folder name. Then open `index.html` in that folder.

```sh
pushboat demo --export ~/Desktop/pushboat-demo
```

## pushboat profile

This command reads the logs of Claude Code on your Mac and shows where your tokens went. It writes no files and needs no setup.

```sh
pushboat profile
```

| Option | What it does |
| --- | --- |
| `--days N` | Sets how many days to read. The default is 14 and the minimum is 1 |
| `--json` | Prints the numbers as JSON |

## The version

```sh
pushboat --version
```

It prints the version, such as `0.3.0`. A release also prints a short commit number.

## Use different folders

These variables move the folders of Pushboat. Set them before `pushboat setup` or `pushboat start`. The background job keeps them. Do not use them for a second copy in the same Mac account, because the second copy replaces the background job of the first one.

| Variable | What it moves | Default |
| --- | --- | --- |
| `PUSHBOAT_HOME` | The settings folder | `~/Library/Application Support/Pushboat` |
| `PUSHBOAT_LANES` | The working copies | `~/pushboat-lanes` |

A disk that you choose on the page overrides `PUSHBOAT_LANES`. Do not put the working copies in Desktop, Documents or Downloads. macOS can block a background job from these folders.
