"""This Mac, read with no admin rights: load, memory, heat, disks and what each lane takes of them.
A reading that fails is None and is left out, never guessed."""
from __future__ import annotations

import ctypes
import functools
import os
import re
import subprocess

from pushboat.history import SLOT
from pushboat.shapes import Sample

GIB, GB = 2 ** 30, 10 ** 9  # memory is sold in the first, disks in the second
HEAT = {0: 1, 1: 2, 2: 3, 3: 3}  # macOS's nominal, fair, serious, critical as Cool, Warm, Hot
FANLESS = ("MacBook Air", "MacBook")


def output(*command):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


@functools.cache
def system():
    lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    lib.mach_host_self.restype = ctypes.c_uint
    return lib, lib.mach_host_self(), ctypes.c_uint.in_dll(lib, "mach_task_self_")  # the port is asked for once


def core_ticks():
    """[(busy, all)] ticks of each core since the Mac started."""
    try:
        lib, host, task = system()
        cores, length = ctypes.c_uint(), ctypes.c_uint()
        ticks = ctypes.POINTER(ctypes.c_uint)()
        if lib.host_processor_info(host, 2, ctypes.byref(cores), ctypes.byref(ticks), ctypes.byref(length)):
            return None
        out = []
        for core in range(cores.value):
            user, kernel, idle, nice = ticks[core * 4: core * 4 + 4]
            out.append((user + kernel + nice, user + kernel + nice + idle))
        lib.vm_deallocate(task, ctypes.cast(ticks, ctypes.c_void_p), ctypes.c_size_t(length.value * 4))
        return out
    except (OSError, AttributeError, ValueError):
        return None


def loads(before, after):
    """Percent busy of each core between two readings."""
    if not before or not after or len(before) != len(after):
        return None
    out = []
    for (busy, every), (busy_now, every_now) in zip(before, after):
        passed = (every_now - every) % 2 ** 32  # the counters wrap around
        out.append(round(min(100, 100 * ((busy_now - busy) % 2 ** 32) / passed), 1) if passed else 0.0)
    return out


def memory_used():
    """GB in use, as Activity Monitor adds it: apps, wired and compressed."""
    text = output("/usr/bin/vm_stat")
    try:
        head, *lines = text.splitlines()
        page = int(head.split("page size of")[1].split()[0])
        pages = {name.strip('" '): int(n.strip(" .")) for name, _, n in (line.partition(":") for line in lines) if n.strip(" .")}
        used = (pages["Anonymous pages"] - pages["Pages purgeable"] + pages["Pages wired down"]
                + pages["Pages occupied by compressor"])
        return used * page / GIB
    except (AttributeError, IndexError, KeyError, ValueError):
        return None


def pressure():
    level = (output("/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level") or "").strip()
    return {"1": "fine", "2": "high", "4": "high"}.get(level)


def heat():
    """1 Cool, 2 Warm, 3 Hot, from NSProcessInfo's thermalState."""
    try:
        objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
        ctypes.CDLL("/System/Library/Frameworks/Foundation.framework/Foundation")
        objc.objc_getClass.restype = objc.sel_registerName.restype = ctypes.c_void_p
        send = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
        ask = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(send)
        number = ctypes.CFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p)(send)

        def name(text):
            return ctypes.c_void_p(objc.sel_registerName(text))
        info = ask(objc.objc_getClass(b"NSProcessInfo"), name(b"processInfo"))
        return HEAT.get(number(info, name(b"thermalState"))) if info else None
    except (OSError, AttributeError, ValueError):
        return None


def cores():
    return os.cpu_count()


def memory_size():
    text = output("/usr/sbin/sysctl", "-n", "hw.memsize")
    return round(int(text) / GIB) if text else None


def has_fan():
    text = output("/usr/sbin/system_profiler", "SPHardwareDataType") or ""
    name = next((line.split(":", 1)[1].strip() for line in text.splitlines() if "Model Name:" in line), "")
    return name not in FANLESS if name else None


def disks(volumes="/Volumes"):
    """[{name, free, total}] in GB for every disk that can be written to. Finder does not show the ones macOS keeps for
    itself, such as Recovery, so neither does this."""
    out, seen, hidden = [], set(), set(re.findall(r"^\S+ on (.+?) \(.*\bnobrowse\b", output("/sbin/mount"), re.M))
    try:
        names = sorted(os.listdir(volumes))
    except OSError:
        return out
    for name in names:
        path = os.path.join(volumes, name)
        # the startup disk's own root is sealed: what fills it lives on its Data volume
        if os.path.realpath(path) == "/" and os.path.isdir("/System/Volumes/Data"):
            path = "/System/Volumes/Data"
        elif path in hidden:
            continue
        try:
            device, space = os.stat(path).st_dev, os.statvfs(path)
        except OSError:
            continue
        shared = (space.f_blocks, space.f_bavail)  # volumes of one APFS container are one disk
        if device in seen or shared in seen or space.f_flag & os.ST_RDONLY or not space.f_blocks:
            continue
        seen |= {device, shared}
        out.append({"name": name, "free": round(space.f_bavail * space.f_frsize / GB),
                    "total": round(space.f_blocks * space.f_frsize / GB)})
    return out


def startup(name, volumes="/Volumes"):
    """Whether this entry of /Volumes is the startup disk."""
    return os.path.realpath(os.path.join(volumes, name)) == "/"


def shares(trees, table=None, count=None):
    """{name: [percent of all cores, GB]} for each process in `trees` ({name: pid}) with everything it started."""
    if not trees:
        return {}
    table = table if table is not None else output("/bin/ps", "-A", "-o", "pid=,ppid=,pcpu=,rss=")
    if not table:
        return None
    used, children = {}, {}
    for line in table.splitlines():
        try:
            pid, parent, cpu, resident = line.split()
            used[int(pid)] = (float(cpu), int(resident) * 1024)
            children.setdefault(int(parent), []).append(int(pid))
        except ValueError:
            continue
    out = {}
    for name, root in trees.items():
        found, todo = set(), [root]
        while todo:
            pid = todo.pop()
            if pid in used and pid not in found:
                found.add(pid)
                todo += children.get(pid, [])
        out[name] = [round(sum(used[p][0] for p in found) / (count or cores()), 1),
                     round(sum(used[p][1] for p in found) / GIB, 2)]
    return out


def mean(values):
    return sum(values) / len(values)


class Sampler:
    """Turns readings taken every 10 seconds into one Sample for each five minutes."""

    def __init__(self, ticks=core_ticks, memory=memory_used, warmth=heat, strain=pressure, taken=shares):
        self.ticks, self.memory, self.warmth, self.strain, self.taken = ticks, memory, warmth, strain, taken
        self.before, self.slot, self.readings = None, None, []
        self.latest = {}

    def take(self, at, trees):
        """Reads this Mac. `latest` holds what was read; returns the finished five minutes' Sample when a new one began."""
        after = self.ticks()
        reading = {"each": loads(self.before, after), "memory": self.memory(), "heat": self.warmth(),
                   "pressure": self.strain(), "who": self.taken(trees)}
        self.before, self.latest = after, {k: v for k, v in reading.items() if v is not None}
        slot, done = int(at // SLOT * SLOT), None
        if slot != self.slot:
            done = self.sample()
            self.slot, self.readings = slot, []
        self.readings.append(self.latest)
        return done

    def sample(self):
        """These five minutes so far, or None when processor or memory was never read."""
        # without the shares nothing says whose the load was, so such a reading is not split
        split = [r for r in self.readings if "who" in r]
        cpu = [r for r in split if r.get("each")]
        memory = [r for r in split if "memory" in r]
        if not cpu or not memory:
            return None

        def who(readings, name, i):
            return mean([r["who"].get(name, (0, 0))[i] for r in readings])

        def divide(readings, total, i):
            names = {n for r in readings for n in r["who"]}
            lanes, checks = (sum(who(readings, n, i) for n in names if n.startswith(kind)) for kind in ("Lane", "Check"))
            return round(lanes, 2), round(checks, 2), round(max(0, total - lanes - checks), 2)

        names = sorted({n for r in split for n in r["who"]})
        heats = [r["heat"] for r in self.readings if "heat" in r]
        sample = Sample(self.slot, *divide(cpu, mean([mean(r["each"]) for r in cpu]), 0),
                        *divide(memory, mean([r["memory"] for r in memory]), 1),
                        who={n: [round(who(cpu, n, 0), 2), round(who(memory, n, 1), 2)] for n in names})
        if heats:
            sample.heat = max(heats)
        return sample


def enough(count, memory_gb, free_gb) -> dict:
    """A lane for each 8 GB of memory, at most 2 for every 5 cores and 1 for each 10 GB of free disk; a check for every 2."""
    lanes = max(1, min(8, int(memory_gb // 8), int(count * 2 // 5), int(free_gb // 10)))
    return {"lanes": lanes, "checks": max(1, min(4, lanes // 2))}
