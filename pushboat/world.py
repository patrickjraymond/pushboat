"""The one interface the belt talks to. The belt decides, a world acts.

`RealWorld` in real.py reads and moves the real thing. `FakeWorld` in fakes/world.py holds a made-up project, for the
tests and for the demo. Every reading here is as fresh as the world's own clock allows; the belt never asks how."""
from __future__ import annotations

from typing import Protocol

from pushboat.shapes import Unit


class World(Protocol):
    settings: object

    # ---- reading
    def units(self) -> list[Unit]:
        """Every open ticket that is marked ready or that Pushboat already took. Raises Offline or SignedOut."""

    def online(self) -> bool: ...

    def lanes_away(self) -> bool:
        """Whether the disk that holds the lanes is not connected."""

    def held_lanes(self) -> set[str]:
        """The keys of the tickets that hold a lane."""

    def begun(self, key) -> bool:
        """Whether the tracker says that work on this open issue began. Asked for one that is not Pushboat's: then a person works on it."""

    def allowance_until(self):
        """When the model's limit lifts, as a datetime, or None when nothing holds."""

    def answers(self) -> list:
        """The owner's answers that are due, oldest first."""

    def paused(self) -> bool: ...

    # ---- moving a ticket
    def start(self, unit, now):
        """Starts or carries on this ticket's run. A refusal shows in the unit's `refusal` at the next reading."""

    def stop(self, unit, why, now):
        """Ends its run, saves the work it left and frees its lane."""

    def stop_all(self, now, why) -> set[str]:
        """Ends every run but the merge of what the owner approved. Returns the keys of what it stopped."""

    def approve(self, unit): ...

    def grant_round(self, unit):
        """One fix round more than the limit, for its open pull request."""

    def save_left_work(self): ...

    # ---- the tracker
    def tell(self, unit, text):
        """Leaves a note its next writer reads."""

    def ask(self, unit, ask):
        """Writes the question on the ticket, puts the needs-you label on it and tells the owner."""

    def give(self, key):
        """Marks this open ticket ready."""

    def give_back(self, key, drop=False):
        """Takes the ready mark off, and with `drop` closes its pull request and forgets its work."""

    def park(self, unit): ...

    def unpark(self, unit): ...

    def mark_merged(self, unit): ...

    def last_merge(self) -> float:
        """When a change merged last, by an agent or by hand. 0 before the first."""

    def cancel(self, unit, why, done=False):
        """Closes it with no change of its own. done: the project has its work already, so what waits for it can go on."""

    def start_anyway(self, unit):
        """The owner lets it start though a ticket in front of it was canceled."""

    def file(self, title, body, priority, blocks=None) -> str:
        """Files a ready ticket and returns its key. `blocks` is the unit that waits for it."""

    def split(self, unit, parts) -> list[str]:
        """Files each part as a ready ticket, each waiting for the one before it, and closes the unit's ticket."""

    # ---- the calls that use a model
    def investigate(self, unit, state) -> dict: ...

    def backlog(self, units) -> tuple[list, dict]:
        """The tickets a plan may cover, and a count of the rest by the reason they were left out."""

    def plan(self, waiting, units) -> tuple[list, list, str]:
        """What one model call makes of them: units to file, tickets that need a decision first, why the rest was left."""

    def file_planned(self, planned, undecided, units) -> list[str]: ...

    # ---- telling
    def notify(self, title, text): ...

    def answered(self, answer):
        """This answer is acted on; drop it."""
