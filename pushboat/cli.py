"""The commands: setup, start, stop, status, check, demo and profile. `run` is what the background job calls."""
from __future__ import annotations

import argparse
import fcntl
import functools
import json
import os
import signal
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from dataclasses import replace
from datetime import datetime
from http.server import SimpleHTTPRequestHandler

from pushboat import BUILD, COMMAND, NAME, VERSION, job, lanes, profile
from pushboat import program as programs
from pushboat import settings as places
from pushboat.fakes import export
from pushboat.history import History
from pushboat.page import server

DEMO_PORT = 4871
WAIT = 30  # seconds for the program to start or to stop


def address(port):
    return f"http://127.0.0.1:{port}"


def ask_page(port, path):
    """What the running program answers, or None."""
    try:
        with urllib.request.urlopen(address(port) + path, timeout=10) as answer:
            return json.loads(answer.read())
    except (OSError, ValueError, urllib.error.URLError):
        return None


def open_page(url):
    os.spawnlp(os.P_WAIT, os.environ.get("PUSHBOAT_OPEN") or "/usr/bin/open", "open", url)


def running():
    """Whether a copy of the program holds the lock."""
    path = places.home() / "program.lock"
    if not path.exists():
        return False
    with open(path, "r") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def wait_for(done, seconds=WAIT):
    until = time.monotonic() + seconds
    while not (found := done()):
        if time.monotonic() > until:
            return found
        time.sleep(0.2)
    return found


def open_port(first):
    """This port, or the next one that is free: another account on this Mac can have a Pushboat of its own."""
    for port in range(first, first + 20):
        with socket.socket() as one:
            one.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                one.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return first


def start_job():
    """The page's address once this program answers, or "" after saying why it does not."""
    set_ = places.load()
    port = set_.port if running() else open_port(set_.port)
    if port != set_.port:
        places.save(replace(set_, port=port))
    job.start([*job.this_program(), "run"])
    if wait_for(lambda: running() and ask_page(port, "/api/state")):  # another account's page would answer too
        return address(port)
    print(f"{NAME} did not start. {job.last_words()}".strip(), file=sys.stderr)
    return ""


def setup(args):
    places.write_private(places.home() / "folder", os.getcwd() + "\n")  # where setup looks for the repository
    port = places.load().port
    url = address(port) if running() and ask_page(port, "/api/state") else start_job()
    if not url:
        return 1
    print(f"Set up {NAME} at {url}/#setup")
    open_page(url + "/#setup")
    return 0


def start(args):
    if not places.load().started:
        print(f"Run {COMMAND} setup first.", file=sys.stderr)
        return 1
    url = start_job()
    if url:
        print(f"{NAME} is running: {url}")
    return 0 if url else 1


def stop(args):
    job.stop()
    if running():  # started by hand, so the job does not end it
        try:
            os.kill(int((places.home() / "program.lock").read_text()), signal.SIGTERM)
        except (ValueError, ProcessLookupError):
            pass
    if not wait_for(lambda: not running()):
        print(f"{NAME} is still finishing a step. Try again in a minute.", file=sys.stderr)
        return 1
    if args.now and places.load().started:
        lock = programs.only_one(places.home())
        lanes.adopt()  # before the history makes the project's folder
        history = History(places.home() / "history.db", places.project())
        try:
            world = programs.real_world(places.load(), history)
            world.stop_all(datetime.now().astimezone())
            world.line.stop()  # also of what the owner approved, since nothing follows it now
        finally:
            history.db.close()
            lock.close()
        if places.lanes_away():
            print(f"{NAME} is stopped. Its agents are stopped. The disk with the lanes is not connected, so their work "
                  "stays on it and is saved at the next start with it connected.")
            return 0
        print(f"{NAME} is stopped. Its agents are stopped and their work is saved.")
        return 0
    more = f" Agents already working finish their step. To stop them too: {COMMAND} stop --now" if places.load().started else ""
    print(f"{NAME} is stopped.{more}")
    return 0


def status(args):
    """Exit 0 when it runs, 1 when it does not."""
    port = places.load().port
    found = ask_page(port, "/api/state") if running() else None
    if not found:
        said = job.state()
        words = {"not installed": f"{NAME} is not set up to run. Run {COMMAND} setup.",
                 "stopped": f"{NAME} is stopped. Run {COMMAND} start.",
                 "failing": f"{NAME} keeps failing to start.", "running": f"{NAME} is running and does not answer."}
        print(words[said["state"]])
        if said["words"]:
            print("\n".join(said["words"].splitlines()[-3:]))
        return 1
    if not places.load().started:
        print(f"{NAME} is waiting for setup: {address(port)}/#setup")
        return 0
    head, queue = found["headline"], found["queue"]
    asks = [q for q in found["questions"] if not q["said"]]
    print(f"{head['lead']} {head['rest']}")
    print(f"Lanes: {found['running']} of {found['limit']}. Ready: {len(queue['ready'])}. Waiting: {len(queue['waiting'])}. "
          f"Parked: {len(queue['parked'])}.")
    for question in asks[:5]:
        print(f"  {question['head']}")
    if len(asks) > 5:
        print(f"  and {len(asks) - 5} more")
    print(address(port))
    return 0


def check(args):
    """The checkup. Exit 1 when a line says something is broken."""
    port = places.load().port
    if not places.load().started:
        print(f"Run {COMMAND} setup first.", file=sys.stderr)
        return 1
    found = ask_page(port, "/api/state") if running() else None
    if found:
        rows = found["health"]
    else:
        program = programs.Program(places.home())
        program.tried(program.world)
        program.tried(program.read_disks)
        program.publish()
        rows = program.view.health
        program.book.db.close()
    for row in rows:
        print(f"{row['w'] + ':':<14}{row['head']}. {row['text']}")
    return 1 if any(row["k"] == "no" for row in rows) else 0


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, form, *args):
        pass


def demo_server(folder):
    """The demo's files on this Mac, on the first free port from 4871."""
    for port in range(DEMO_PORT, DEMO_PORT + 20):
        try:
            return server.Server(("127.0.0.1", port), functools.partial(Quiet, directory=str(folder)))
        except OSError:
            continue
    return server.Server(("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder)))


def demo(args):
    if args.export:
        files = export.export(args.export)
        print(f"Wrote {len(files)} files to {args.export}. Open index.html there.")
        return 0
    with tempfile.TemporaryDirectory() as folder:
        export.export(folder)
        web = demo_server(folder)
        url = address(web.server_port) + "/"
        print(f"The demo is at {url}. Press Ctrl-C to close it.", flush=True)
        threading.Thread(target=open_page, args=(url,), daemon=True).start()
        try:
            web.serve_forever()
        except KeyboardInterrupt:
            print()
        finally:
            web.server_close()
    return 0


def run(args):
    try:
        programs.Program(places.home()).run()
    except programs.AlreadyRunning as e:
        print(e, file=sys.stderr)
        return 1
    except OSError as e:
        print(f"{NAME} could not serve its page: {e}", file=sys.stderr)
        return 1
    return 0


def parser():
    top = argparse.ArgumentParser(prog=COMMAND, description="Runs coding agents and takes issues from Ready to merged.")
    top.add_argument("--version", action="version", version=f"{VERSION} {BUILD}".strip())
    commands = top.add_subparsers(metavar="command", required=True)

    def add(name, does, words=None):
        sub = commands.add_parser(name, **({"help": words, "description": words} if words else {}))
        sub.set_defaults(does=does)
        return sub
    add("setup", setup, "set it up for a repository, on a page")
    add("start", start, "run it in the background")
    add("stop", stop, "stop it").add_argument("--now", action="store_true", help="stop the agents too and save their work")
    add("status", status, "say what it is doing")
    add("check", check, "run the checkup")
    add("demo", demo, "show the page with a made-up project").add_argument("--export", metavar="FOLDER",
                                                                         help="write the demo's files and stop")
    add("profile", None, "say where your tokens went (profile --help)")
    add("run", run)
    return top


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["profile"]:  # it reads its own words
        return profile.main(argv[1:])
    args = parser().parse_args(argv)
    try:
        return args.does(args)
    except (RuntimeError, programs.AlreadyRunning) as e:
        print(e, file=sys.stderr)
        return 1
