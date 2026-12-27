# 1. The belt decides, the world acts

`belt.py` holds one table with a row for every way a ticket can stop: the next step, how long to wait, how many tries. It never calls GitHub, git, a tracker or a model. It asks a world for the tickets and tells it what to do.

Why: the same belt runs against real services, in tests, and in the demo. A rule can be read in one place and tried in a second.

The runner is on the world's side. It carries one ticket from its start to its end and says how it ended in one of a fixed list of endings (`shapes.ENDINGS`). The table has a row for each, and a test fails when one is missing.

What it costs: an ending with more than one cause has to say which in its words, since the belt sees nothing else.
