# 6. An agent works in a sandbox

An agent runs what it writes, and what it writes can be wrong or planted. So macOS holds each agent and each check to a set of rules, with the sandbox that every Mac has. What a run starts is held by the same rules, and nothing inside can take them off. This changes page 4, which had only a guard that reads commands.

The rules start closed and open what work needs: the lane, a new home and temporary folder for each run, the tools that are installed for the whole Mac, the folders on `PATH` and what their links lead to, folders the owner adds, and the network without Pushboat's own page. An open set of rules that closes what comes to mind was tried first and lost to the first four attempts nobody had thought of. A list of closed things is never complete.

There are three levels, the setting `sandbox`:

- `hidden` is the one above.
- `light` starts open and closes Pushboat's page, its folder, the Keychain and the other sign-ins the guard knows. It stops a run that wanders. One that means to get out can: it can leave something that macOS starts later, or have an app opened.
- `off` is how it was. A settings file from before this page stays there.

If macOS cannot start a sandbox, nothing runs, at any level, and the page says why. It never carries on without one.

## Pushboat's own work on a lane

Pushboat runs git on a lane after the agent has gone. Something the agent left behind could change the lane's settings under that git, and then git ran what was planted, outside. A lane could also point git's storage at another project, or stand as a link in place of the folder, and that project's commits came along. All three were done with the real code.

So all work on a lane runs in a sandbox that holds the lane and no network, at every level. Pushboat itself copies only the reviewer's pictures and small proof files, and only those that lie in the lane. The lane packs its commits into one file. The copy reads that file and never opens the lane. What is deleted is first moved to a name that no run may write to.

## The end of a run

When a run ends, also when it ended well, what it started is stopped. A run in a sandbox is told by its box: its rules allow it one made-up name and refuse it another, and macOS says for each process what it may do. That finds a process wherever it moved. Without a sandbox there is a mark in the environment, and the group.

What can still be missed:

- Without a sandbox, a program of macOS itself that moved to a group of its own. macOS shows no environment for those.
- Without the closed rules, what macOS started because a run asked for it.
- A process that keeps starting itself faster than it is stopped. Three rounds are made. In a sandbox it stays inside: it can change that lane and use the network, which is why the work above trusts nothing in a lane.

## What it costs

- The Keychain is closed, so Claude signs in with a token of its own from `claude setup-token`. Pushboat keeps it in the Keychain under `claude-token`. A project's check never gets it, at any level.
- At `hidden` the home is empty at each run, so what a tool keeps there is fetched again. An agent's brief says so, and where temporary files go. At `light` it is the owner's own home.
- The folder where all apps keep temporary files is closed, but for the names that a plain `mktemp` makes. A script that uses `mktemp -t` with a name of its own fails. `/tmp` is closed too, but for the file that `diff` makes there and the folder where pnpm locks its store.
- macOS allows no sandbox inside another. Swift needs `--disable-sandbox`, and xcodebuild `-IDEPackageSupportDisableManifestSandbox=1 -IDEPackageSupportDisablePluginExecutionSandbox=1 OTHER_SWIFT_FLAGS='$(inherited) -disable-sandbox'`. The last one is for macros, such as `@Observable`. The project's own commands must have them, at `light` too. An agent is told in its brief when the kit for Apple apps is on.
- `ps` does not start in a sandbox, at any level, because macOS starts there no program that runs with the rights of another account. A script of the project that asks `ps` whether a program is alive gets no answer, and can take a program at work for dead. At `light`, `pgrep`, `lsof` and `kill -0` still tell. At `hidden` they do not. Tried on macOS 27.2.
- Work that needs more gets a kit: a small set of rules with a test of its own, off until the project needs it. There are two, `apple` and `watch`. The one for Apple apps does not open the Simulator, because a program started in a Simulator can read what the rules close.
- Folder watching (`fs.watch` on a folder, `node --watch`) is the kit `watch`, because it shows more than the lane. It opens the macOS service that tells which files change. Measured on macOS 27.2: for a file that is there, macOS keeps to the rules and tells no name that is closed. For one that is gone it does not. A run was told the names of files that were deleted or renamed, in the home folder and in another lane, and never what was in them. When it asked for what happened before it started, it was told every name directly in the folders above its lane.
- With `watch` on, a plain `mktemp` fails. The names that `mktemp` makes are told too, and with the name a run could read another program's file, so those files are closed. With the kit for Apple apps on as well, that is still true of the temporary folders of another Swift program: Swift links there, so they stay open.
- The rules are written in Apple's own language, which it may change. The tests in `tests/test_ways_out.py` therefore try each way out for real, without the sandbox and with it, and do not look at the rules.
- On a public project a lane is made new for each issue, build output and all. On a private one the output stays, because builds are quicker with it, and so does whatever the last issue put there.

## What it does not stop

- Sending out what an agent can read: the lane's code and Claude's token.
- Reaching a server or a database on this Mac, other than Pushboat's page. With the phone link on, Tailscale is such a server: the page could be read through it. The page takes no change that way. This one is reasoned, not tried.
- An attack on macOS itself.
- A bad change that the owner approves.
- The calls that use no tools, for an investigation, a plan or a question, run outside it, with the owner's own sign-in.
