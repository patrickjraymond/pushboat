# 3. One process, one sweep at a time

The background job is one program. It sweeps every 30 seconds on one thread, and the page's server answers beside it.

Why: two sweeps that meet could start one ticket twice. With one thread they cannot meet, so there is no lock to get wrong.

Agents and checks run as processes of their own and outlive the program. After a restart it finds them by the record it kept and by the exit code they left in a file.

What it costs: a call to a model for an investigation holds the sweep while it runs, three minutes at most. Lanes carry on meanwhile, because the agents in them do not need the sweep.
