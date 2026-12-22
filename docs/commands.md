# Commands

There are seven. The page does everything else.

## pushboat setup

Run it inside your project's folder. It notes that folder, installs and starts the background job if it is not running, and opens the setup page.

```sh
pushboat setup
```

```
Set up Pushboat at http://127.0.0.1:4870/#setup
```

## pushboat start

Installs the background job again and starts it. Use it after `pushboat stop` and after an update. It refuses until setup was finished once.

```sh
pushboat start
```

```
Pushboat is running: http://127.0.0.1:4870
```

Before setup it prints `Run pushboat setup first.`

## pushboat stop

Stops the program and keeps it from starting at the next login. Agents already working finish their step.

```sh
pushboat stop
```

With `--now` it also stops every agent and check, after committing what each writer had done.

```sh
pushboat stop --now
```

If a step is still being saved it prints `Pushboat is still finishing a step. Try again in a minute.`

## pushboat status

One look from Terminal. It exits with 0 when Pushboat runs and 1 when it does not.

```sh
pushboat status
```

```
2 lanes running. 1 question for you.
Lanes: 2 of 2. Ready: 3. Waiting: 1. Parked: 0.
  Merge “Sort sightings by date”?
http://127.0.0.1:4870
```

The first line is the sentence at the top of Overview. Up to five open questions follow.

## pushboat check

Prints the checkup, one line for each rule that has something to say. It exits with 1 when a line says something is broken, so a script can use it.

```sh
pushboat check
```

```
Good:         Disk. 212 GB free.
Good:         GitHub. Signed in as you.
Good:         Claude Code. Signed in.
```

## pushboat demo

Serves the page on a made-up project, on this Mac only, from the first free port at or after 4871. It needs no setup and no account. Press Ctrl-C to close it.

```sh
pushboat demo
```

With `--export` it writes the same demo as plain files and stops. Open `index.html` in that folder.

```sh
pushboat demo --export ~/Desktop/pushboat-demo
```

## pushboat profile

Reads Claude Code's logs on this Mac and prints where your tokens went. It writes nothing and needs no setup.

```sh
pushboat profile
```

| Option | What it does |
| --- | --- |
| `--days N` | How far back to read. 14 at first, 1 at least |
| `--json` | The numbers as JSON |

## The version

```sh
pushboat --version
```

## Two names the program reads

For people who run more than one copy, or test it. Set them before `pushboat setup` or `pushboat start`, and the background job keeps them.

| Name | What it moves | Default |
| --- | --- | --- |
| `PUSHBOAT_HOME` | The settings folder | `~/Library/Application Support/Pushboat` |
| `PUSHBOAT_LANES` | The lane folders | `~/pushboat-lanes` |

Keep lane folders out of Desktop, Documents and Downloads. macOS can keep a background job out of those.

Next: [How it works](how-it-works.md)
