# 4. An agent cannot push

GitHub lets any identity that can push also merge. So no agent is given one. An agent commits in its lane and stops. Pushboat copies the commits into a repository of its own, looks at what changed there, pushes, opens the pull request and merges.

Three things follow from it.

- Pushboat never runs git with a sign-in inside a lane. An agent can write anything into its lane's `.git`, and git runs what it finds there. The git calls that a lane does need run in a sandbox, as page 6 tells.
- What a change touches is read from Pushboat's own copy, not from what the agent says.
- A change to `.github/workflows` or `.github/actions` is not pushed before the owner says yes. GitHub runs those files as soon as they arrive, before any review and with the repository's secrets.

What stays open depends on the sandbox, which came later (page 6). With files hidden, an agent finds no sign-in that other programs keep, cannot read the App's key file or the Linear key, and cannot reach the page.

With the sandbox off, an agent in the owner's own Mac account could still find those sign-ins. The guard makes that harder and does not prevent it. A separate Mac account does, but not for what Pushboat itself holds: it runs beside its agents, so one that means to can take the GitHub sign-in, the App's key file and the Linear key that Pushboat uses there, and press the page's buttons. Setup and the checkup say so when that sign-in reaches every repository. A fine-grained token for the one repository would limit what it is worth, but GitHub does not let one read checks, and Pushboat reads checks as the owner. Reading them as the App would open that way. It is not built.

A project whose own checks run on GitHub has one more way in. Those checks run the changed code, its tests and its scripts, on a branch of the same repository, so they run with whatever secrets those workflows are given. Pushboat cannot see into that. A workflow that runs on pull requests should hold no secret worth taking.
