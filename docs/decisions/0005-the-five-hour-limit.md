# 5. The 5-hour limit shows only when Claude reports it

The part about the weekly chart changed in [decision 7](0007-no-weekly-allowance.md). Since [decision 8](0008-no-limit-card-on-usage.md), Usage has no chart of a limit.

Usage draws one chart for each Claude limit. The weekly one is always there: every agent run reports the share used and when it resets.

The 5-hour one was tried before the page was built. On the plan it was tried with, neither an agent's run nor `claude -p "/usage" --output-format stream-json` names a 5-hour limit. So that chart is left out unless a run reports one, and nothing is estimated in its place.

A 5-hour limit that is reached still holds the lanes, because the run that meets it says so and says when it lifts.

What it costs: the demo shows both charts, and an owner whose plan reports only a weekly limit sees one.
