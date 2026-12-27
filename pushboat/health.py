"""The checkup: rules in code, no model. Each one says what it has to see before it warns, and says nothing when it
cannot know. The program fills `Facts`; `from_history` fills the part of it that the history file holds."""
from __future__ import annotations

import time
from dataclasses import dataclass, replace
from pathlib import Path

from pushboat.history import SLOT
from pushboat.shapes import shown

FULL_MEMORY = 7 / 8  # of the Mac's memory, so 28 of 32 GB
PINNED = 90  # percent of all cores
LONG = 30  # minutes before a full memory or a pinned processor counts
WIDE = "Your GitHub sign-in reaches every repository you can"
DAY, WEEK = 86400, 7 * 86400
LIMIT = 5 * 3600  # Claude's 5-hour limit


@dataclass
class Facts:
    """Plain values. A value left at its default is not known, and the rule that needs it stays quiet."""
    now: float = 0
    troubles: tuple = ()  # (what is wrong, what it means), as the world found them
    # lanes and this Mac
    lanes: int = 0  # the limit that is set
    running: int = 0
    enough: int = 0  # the number of lanes this Mac is enough for
    memory_gb: float = 0
    samples: tuple = ()  # rows of the history's mac table, oldest first
    disk_free_gb: float | None = None
    disk_floor_gb: int = 15
    old_lanes_gb: float = 0  # in lane folders that can be freed
    awake: bool = False  # the keep-awake setting
    slept_minutes: float | None = None  # asleep while a lane was running, in the last day
    lanes_folder: str = ""
    lanes_disk_away: str = ""  # the name of the chosen disk while it is not connected
    # tickets
    ready: int = 0  # ready tickets that wait
    idle_reason: str = ""  # the one reason none of them may start
    big: tuple = ()  # keys that needed several handoffs or hit the time limit in the last 7 days
    fixes_before: float | None = None  # fix rounds for each ticket, the week before last
    fixes_now: float | None = None  # and last week
    limit_hits: int = 0  # times the 5-hour limit was reached in the last 7 days
    limit_ends_early: bool = False  # at this pace it ends before its reset
    # what is connected: "ok", "silent", "signed out", or "" when not known
    github: str = ""
    github_user: str = ""
    github_wide: bool | None = None  # the sign-in reaches every repository its owner can
    github_silent_minutes: float = 0
    tracker: str = "github"
    linear: str = ""
    claude: str = ""
    # the check command
    github_checks: bool = False  # GitHub runs the project's checks
    check_command: str | None = None  # None when not known, "" when the project has none
    check_minutes: float = 0
    check_passed_at: float = 0
    # phone and the agents' identity
    phone: bool = False
    tailscale: bool | None = None
    phone_login: str = ""
    identity: str = ""  # "ok" or "missing"
    identity_name: str = ""


def from_history(history, now):
    """The fields of Facts that the history file answers. now is in seconds."""
    samples = tuple(history.since("mac", now - 6 * 3600, "at"))
    return {"now": now, "samples": samples, **fix_rounds(history, now), **limit_trouble(history, now)}


def fix_rounds(history, now):
    """A week counts once five tickets ended in it."""
    def average(start, end):
        rows = history.all("SELECT fixes FROM tickets WHERE end >= ? AND end < ?", start, end)
        return sum(r["fixes"] or 0 for r in rows) / len(rows) if len(rows) >= 5 else None
    return {"fixes_before": average(now - 2 * WEEK, now - WEEK), "fixes_now": average(now - WEEK, now + 1)}


def limit_trouble(history, now):
    """How often the 5-hour limit was reached, and whether it is on course to end before its reset."""
    rows = history.all("SELECT at, used, resets FROM limits WHERE kind = 'session' AND at >= ? ORDER BY at", now - WEEK)
    last, early = rows[-1] if rows else None, False
    if last and last["resets"] > now and last["used"] >= 50:
        elapsed = last["at"] - (last["resets"] - LIMIT)
        # A fifth of the window has to pass before its pace says anything.
        early = elapsed >= LIMIT / 5 and last["used"] * LIMIT / elapsed > 100
    return {"limit_hits": len({round(r["resets"] / 600) for r in rows if r["used"] >= 100}), "limit_ends_early": early}


# ---- what the samples say
def stretch(facts, over):
    """Minutes that `over` has held in an unbroken run of samples up to now."""
    minutes, after = 0, None
    for row in reversed(facts.samples):
        recent = facts.now - row["at"] <= 2 * SLOT if after is None else after - row["at"] == SLOT
        if not recent or not over(row):
            break
        minutes, after = minutes + SLOT // 60, row["at"]
    return minutes


def memory_used(row):
    return row["mem_lanes"] + row["mem_checks"] + row["mem_other"]


def memory_minutes(facts):
    if not facts.memory_gb:
        return 0
    return stretch(facts, lambda row: memory_used(row) > facts.memory_gb * FULL_MEMORY)


def pinned_minutes(facts):
    return stretch(facts, lambda row: row["cpu_lanes"] + row["cpu_checks"] + row["cpu_other"] >= PINNED)


def lanes_to_use(facts):
    """What the "Use N lanes" button sets: the number this Mac is enough for when memory is full and more are set,
    else one lane fewer."""
    if memory_minutes(facts) >= LONG and 0 < facts.enough < facts.lanes:
        return facts.enough
    return max(1, facts.lanes - 1)


# ---- the lines
def line(k, word, head, text, fix="", do=""):
    return {"k": k, "w": word, "head": head, "text": text, "fix": fix, "do": {"fix": do} if do else None}


def good(head, text):
    return line("yes", "Good", head, text)


def count(n, one):
    return f"{n:.0f} {one}" if round(n) == 1 else f"{n:.0f} {one}s"


def fewer_button(facts):
    """(label, fix) for a row that a lower limit would help, or nothing when there is one lane."""
    return (f"Use {count(lanes_to_use(facts), 'lane')}", "lanes") if facts.lanes > 1 else ("", "")


def memory(facts):
    """Needs 30 minutes of samples over seven eighths of the memory, with a lane running."""
    if not facts.samples or not facts.memory_gb:
        return None
    minutes = memory_minutes(facts)
    if minutes >= LONG and facts.running:
        better = (f"{count(lanes_to_use(facts), 'lane')} would finish sooner than {facts.lanes}."
                  if facts.lanes > 1 else "Close other apps to give the lane more room.")
        return line("warn", "Overloaded", f"Memory has been nearly full for {minutes} minutes", better, *fewer_button(facts))
    used = memory_used(facts.samples[-1])
    return good("Memory", f"{used:.0f} of {facts.memory_gb:.0f} GB in use with {count(facts.running, 'lane')}.")


def disk(facts):
    """Needs the free space. Warns within 10 GB of the floor."""
    if facts.lanes_disk_away:
        return line("no", "Not connected", "The disk with the lanes is not connected.",
                    f"Nothing starts until {facts.lanes_disk_away} is connected again.")
    if facts.disk_free_gb is None:
        return None
    free, floor = facts.disk_free_gb, facts.disk_floor_gb
    fix = ("Clean up", "clean") if facts.old_lanes_gb else ("", "")
    if free < floor:
        return line("no", "Full", f"Only {free:.0f} GB of disk is free", f"New issues are refused below {floor} GB.", *fix)
    if free < floor + 10:
        return line("warn", "Nearly full", "The disk is close to its floor",
                    f"{free:.0f} GB free. New issues are refused below {floor} GB.", *fix)
    return good("Disk", f"{free:.0f} GB free.")


def old_lanes(facts):
    """Needs over 5 GB that can be freed."""
    if facts.old_lanes_gb <= 5:
        return None
    free = "" if facts.disk_free_gb is None else f"{facts.disk_free_gb:.0f} GB free. "
    return line("warn", "Can be freed", f"{facts.old_lanes_gb:.0f} GB sits in old lane folders",
                f"{free}New issues are refused below {facts.disk_floor_gb} GB.", "Clean up", "clean")


def processor(facts):
    """Needs 30 minutes of samples at 90 percent or more, with a lane running."""
    minutes = pinned_minutes(facts)
    if minutes < LONG or not facts.running:
        return None
    return line("warn", "Overloaded", f"The processor has been pinned for {minutes} minutes",
                "One lane fewer would leave each of the others more of it.", *fewer_button(facts))


def idle_lane(facts):
    """Needs a free lane, ready tickets and the reason they wait."""
    if facts.running >= facts.lanes or not facts.ready or not facts.idle_reason:
        return None
    waiting = f"{count(facts.ready, 'ready issue')} {'waits' if facts.ready == 1 else 'wait'}"
    return line("warn", "Idle", "A lane is free and nothing may start", f"{waiting}. {facts.idle_reason.rstrip('.')}.")


def allowance(facts):
    """Needs the limit reached three times in 7 days, or a pace that ends it before its reset."""
    if facts.limit_hits < 3 and not facts.limit_ends_early:
        return None
    head = ("The 5-hour limit will run out before it resets" if facts.limit_ends_early
            else f"The 5-hour limit was reached {facts.limit_hits} times this week")
    return line("warn", "Limit", head, "Use fewer lanes, or a cheaper writer model for small issues.", *fewer_button(facts))


def big_tickets(facts):
    """Needs three tickets in 7 days that needed handoffs or ran out of time."""
    if len(facts.big) < 3:
        return None
    names = [shown(key) for key in facts.big[:5]]
    listed = ", ".join(names[:-1]) + " and " + names[-1]
    return line("warn", "Too big", "Some issues are too big",
                f"{listed} needed several handoffs or ran out of time. Split issues like these before you mark them ready.")


def rising_fixes(facts):
    """Needs two weeks of five tickets or more, with a quarter of a round more in the second."""
    before, now = facts.fixes_before, facts.fixes_now
    if before is None or now is None or now < 0.5 or now - before < 0.25:
        return None
    return line("warn", "Rising", "Changes need more fix rounds than the week before",
                f"{now:.1f} for each issue, up from {before:.1f}. Make the done-when lines or the writer's own check stricter.")


def sleep(facts):
    """Warns when the Mac slept while a lane was running and keep-awake is off."""
    if facts.awake:
        return good("Sleep", "This Mac stays awake while a lane is running.")
    if facts.slept_minutes is None:
        return None
    if not facts.slept_minutes:
        return good("Sleep", "This Mac has not slept during a run in the last day.")
    return line("warn", "May pause", "This Mac can fall asleep during a run",
                f"It slept for {count(facts.slept_minutes, 'minute')} in the last day while a lane was running.",
                "Keep it awake", "awake")


def service(name, state, fine, silent_minutes=0):
    """A sign-in or a connection. Needs to have been tried."""
    if state == "ok":
        return good(name, fine)
    if state == "signed out":
        return line("no", "Signed out", name, f"{name} refused the sign-in. Sign in again on this Mac.")
    if state == "silent":
        since = f" for {count(silent_minutes, 'minute')}" if silent_minutes >= 1 else ""
        return line("no", "No answer", name, f"No answer{since}. It is asked again every 2 minutes.")
    return None


def github(facts):
    who = f"Signed in as {facts.github_user}." if facts.github_user else "Signed in."
    return service("GitHub", facts.github, who, facts.github_silent_minutes)


def github_reach(facts):
    """Needs to know what the sign-in reaches."""
    if not facts.github_wide:
        return None
    return line("warn", "Wide", WIDE,
                "An agent that means to can take it. A token for one repository does not work here yet, because GitHub does "
                "not let one read checks.")


def linear(facts):
    return service("Linear", facts.linear, "The key works.") if facts.tracker == "linear" else None


def claude(facts):
    return service("Claude Code", facts.claude, "Signed in.")


def check_command(facts):
    """Needs to have read the project's rules."""
    if facts.github_checks:
        return good("The check", "GitHub runs the project's checks on each pull request.")
    if facts.check_command is None:
        return None
    if not facts.check_command:
        return line("no", "Missing", "The check command", "The project has none, so no issue can start.")
    if not facts.check_passed_at:
        return line("mu", "Not run", "The check command", f"{facts.check_command} has not passed here yet.")
    then, today = time.localtime(facts.check_passed_at), time.localtime(facts.now)
    clock = f"{then.tm_hour % 12 or 12}:{then.tm_min:02d} {'AM' if then.tm_hour < 12 else 'PM'}"
    when = f"at {clock}" if then[:3] == today[:3] else f"on {time.strftime('%b', then)} {then.tm_mday} at {clock}"
    takes = f"takes about {count(facts.check_minutes, 'minute')} and " if facts.check_minutes >= 1 else ""
    return good("The check command", f"{facts.check_command} {takes}last passed {when}.")


def phone(facts):
    """Needs to know whether Tailscale is on."""
    if facts.tailscale is None:
        return None
    if not facts.phone:
        return line("mu", "Optional", "Phone access is off", "Tailscale can share this page with your own devices.")
    if not facts.tailscale:
        return line("no", "Off", "Phone access", "Tailscale is off, so your other devices cannot open this page.")
    if not facts.phone_login:
        return line("warn", "Needs you", "Phone access", "No Tailscale account is set as the owner, so every phone is refused.")
    return good("Phone access", "Tailscale is on. Your own devices can open this page.")


def identity(facts):
    if facts.identity == "missing":
        return line("warn", "Needs you", "The agents need their own GitHub identity",
                    "Pull requests carry it instead of your name, on this one repository. Create it in setup.")
    if facts.identity != "ok":
        return None
    name = f" as {facts.identity_name}" if facts.identity_name else ""
    return good("The agents’ GitHub identity", f"Pull requests are opened{name}, on this one repository.")


def lane_folder(facts):
    """Needs the lanes' folder. macOS can hold these three shut for a background job."""
    if not facts.lanes_folder:
        return None
    for name in ("Desktop", "Documents", "Downloads"):
        if Path(facts.lanes_folder).is_relative_to(Path.home() / name):
            return line("warn", "Move them", f"Lane folders sit under {name}",
                        f"macOS can stop a background job from reading {name}. Keep lane folders outside it.")
    return None


RULES = (memory, disk, old_lanes, processor, idle_lane, allowance, big_tickets, rising_fixes, sleep,
         github, github_reach, linear, claude, check_command, phone, identity, lane_folder)


def checkup(facts):
    """The page's `health` rows."""
    return [line("warn", "Look at this", head, text) for head, text in facts.troubles] + [found for rule in RULES if (found := rule(facts))]


def warnings(facts, history, now):
    """At most one question card about this Mac, for the choice of fewer lanes. now is in seconds."""
    facts = replace(facts, **from_history(history, now))
    if facts.lanes < 2 or not facts.running:
        return []
    want = count(lanes_to_use(facts), "lane")
    if (minutes := memory_minutes(facts)) >= LONG:
        used = memory_used(facts.samples[-1])
        card = ("memory", "Memory is nearly full, so checks are slower.",
                f"It has been for {minutes} minutes, with {used:.0f} of {facts.memory_gb:.0f} GB in use. "
                f"With {want}, checks should finish sooner.")
    elif (minutes := pinned_minutes(facts)) >= LONG:
        card = ("processor", "The processor is pinned, so everything is slower.",
                f"It has been for {minutes} minutes. With {want}, each lane gets more of it.")
    else:
        return []
    name, head, text = card
    return [{"id": f"mac-{name}", "key": "", "head": head, "text": text,
             "buttons": [{"t": f"Use {want}", "do": {"fix": "lanes"}, "main": True}], "said": "", "undo": None}]
