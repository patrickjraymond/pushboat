"""Real programs behind the real rules, in a stand-in home. No test reads the rules themselves."""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from pushboat import sandbox
from tests.test_agent import alive, wait_for

PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
REPO = Path(sandbox.__file__).parents[1]
NODE = shutil.which("node")
# Says the path of each file that changes in the folder it is given, as macOS tells it. Node opens a folder before it watches
# it, and a program does not have to.
WATCH = """
import ctypes, sys
from ctypes import c_void_p as p
mac = ctypes.CDLL("/System/Library/Frameworks/CoreServices.framework/CoreServices")
for name in ("CFStringCreateWithCString", "CFArrayCreate", "FSEventStreamCreate", "CFRunLoopGetCurrent"):
    getattr(mac, name).restype = p
@ctypes.CFUNCTYPE(None, p, p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_char_p), p, p)
def told(stream, more, count, paths, flags, ids):
    for path in paths[:count]:
        print(path.decode(), flush=True)
folder = p(mac.CFStringCreateWithCString(None, sys.argv[1].encode(), 0x08000100))
from_now, each_file = ctypes.c_uint64(2**64 - 1), 0x10
stream = p(mac.FSEventStreamCreate(None, told, None, p(mac.CFArrayCreate(None, ctypes.byref(folder), 1, None)), from_now,
                                   ctypes.c_double(0.05), each_file))
mac.FSEventStreamScheduleWithRunLoop(stream, p(mac.CFRunLoopGetCurrent()), p.in_dll(mac, "kCFRunLoopDefaultMode"))
mac.FSEventStreamStart(stream)
mac.CFRunLoopRun()
"""


class Boxed(unittest.TestCase):
    """A stand-in home with a private file, Pushboat's settings, two lanes and a folder of tools."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / "home"
        for name in ("lanes/lane-1", "lanes/lane-2", "own/home", "own/tmp", "Library/Application Support/Pushboat", "tools"):
            (self.home / name).mkdir(parents=True)
        self.lane, self.other, self.own = self.home / "lanes/lane-1", self.home / "lanes/lane-2", self.home / "own"
        for file in (self.home / "diary.txt", self.other / "work.txt", self.kept / "app.pem"):
            file.write_text("private")
        patch = mock.patch.dict(os.environ, {"HOME": str(self.home), "PUSHBOAT_LANES": str(self.home / "lanes")})
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("PUSHBOAT_HOME", None)

    @property
    def kept(self):
        return self.home / "Library/Application Support/Pushboat"

    def box(self, **how):
        return sandbox.Box(**{"lane": self.lane, "own": self.own, "path": PATH, "port": 4870, **how})

    def sh(self, command, **how):
        """(whether it went well, what it said), with the command run in the lane by a shell in the box."""
        box = self.box(**how)
        env = {"PATH": box.path, "HOME": str(self.own / "home"), "TMPDIR": str(self.own / "tmp")}
        done = subprocess.run(sandbox.line(box, ["/bin/sh", "-c", command]), cwd=self.lane, env=env, capture_output=True, text=True)
        return done.returncode == 0, (done.stdout + done.stderr).strip()

    def read(self, file, **how):
        return self.sh(f"cat '{file}'", **how) == (True, "private")

    def listen(self, address="127.0.0.1", family=socket.AF_INET, port=0):
        server = socket.socket(family)
        self.addCleanup(server.close)
        server.bind((address, port))
        server.listen()
        return server.getsockname()[1]


class WhatIsOpen(Boxed):
    def test_a_run_works_in_its_own_folders_and_sees_nothing_beside_them(self):
        self.assertEqual(self.sh('echo a > f && cat f && echo b > "$HOME/f" && cat "$HOME/f" && echo c > "$TMPDIR/f" && cat "$TMPDIR/f"'),
                         (True, "a\nb\nc"))
        for path in (self.home / "diary.txt", self.other / "work.txt", self.kept / "app.pem"):
            self.assertFalse(self.read(path), path)
        self.assertFalse(self.sh(f"ls '{self.home}'")[0])
        self.assertFalse(self.sh(f"echo x > '{self.other}/new'")[0])

    def test_a_folder_with_quotes_and_spaces_in_its_name_is_a_folder_like_any_other(self):
        self.lane = self.home / 'lanes/la"ne \\é 1'
        self.lane.mkdir()
        self.assertEqual(self.sh("echo a > f && cat f"), (True, "a"))
        self.assertFalse(self.read(self.home / "diary.txt"))

    def test_a_tool_on_the_path_runs_with_what_its_link_leads_to(self):
        for name, text in (("app/bin/real", '#!/bin/sh\n. "$(dirname "$(readlink "$0")")/../lib/part"\n'), ("app/lib/part", "echo ran\n")):
            (self.home / name).parent.mkdir(parents=True)
            (self.home / name).write_text(text)
        (self.home / "app/bin/real").chmod(0o755)
        (self.home / "app/keys").write_text("private")
        (self.home / "tools/tool").symlink_to(self.home / "app/bin/real")
        (self.home / "current").symlink_to(self.home / "tools")
        path = f"{self.home}/current:{PATH}"
        self.assertEqual(self.sh("tool", path=path), (True, "ran"))
        self.assertFalse(self.sh(f"echo x >> '{self.home}/app/bin/real'", path=path)[0])
        self.assertFalse(self.read(self.home / "app/keys", path=path))

    def test_the_everyday_tools_of_a_mac_work(self):
        self.assertEqual(self.sh("""file=$(mktemp) && folder=$(mktemp -d) && echo a > "$file" && cp "$file" "$folder/b" && cat "$folder/b"
                                    rm -r "$file" "$folder"; perl -e 'print "p\n"'; ruby -e 'puts "r"'"""), (True, "a\np\nr"))
        multi = "import multiprocessing as m; print(m.get_context('fork').Pool(2).map(abs, [-1]))"
        self.assertEqual(self.sh(f'"{sys.executable}" -c "{multi}"', files=(sys.executable, sys.base_prefix)), (True, "[1]"))

    def test_a_script_can_name_what_it_was_given_and_what_it_writes_to(self):
        self.assertEqual(self.sh("echo in | cat /dev/stdin && echo out > /dev/stdout && echo both | tee /dev/stderr"),
                         (True, "in\nout\nboth\nboth"))

    def test_where_pnpm_locks_its_store_is_open_and_nothing_beside_it(self):
        with mock.patch("os.getuid", return_value=10**9 + os.getpid()):  # not where the owner's own pnpm does
            locks = Path(f"/private/tmp/pnpm-store-operation-locks-{os.getuid()}")
            self.addCleanup(shutil.rmtree, locks, True)
            self.assertEqual(self.sh(f"mkdir -m 700 {locks} && echo a > {locks}/one.lock && cat {locks}/one.lock"), (True, "a"))
            for command in (f"ln -s '{self.home}' {locks}/link", f"rm {locks}/one.lock", f"mkdir {locks}-more", "ls /private/tmp"):
                self.assertFalse(self.sh(command)[0], command)

    @unittest.skipUnless(shutil.which("pnpm"), "needs pnpm")
    def test_pnpm_adds_a_package(self):
        (self.lane / "package").mkdir()
        for name in ("package.json", "package/package.json"):
            (self.lane / name).write_text('{"name": "some", "version": "1.0.0"}')
        worked, said = self.sh("tar -czf some.tgz package && pnpm add ./some.tgz", path=f"{os.path.dirname(shutil.which('pnpm'))}:{PATH}")
        self.assertTrue(worked and (self.lane / "node_modules/some/package.json").exists(), said)

    def test_diff_compares_what_two_commands_say(self):
        self.assertEqual(self.sh("/bin/bash -c 'diff <(echo a) <(echo b)'")[1], "1c1\n< a\n---\n> b")
        name = f"/private/tmp/diff.{os.getpid()}"
        self.addCleanup(lambda: os.path.lexists(name) and os.unlink(name))
        for command in (f"ln -s /etc {name}", f"mkdir {name}", f": > {name} && cat {name}", "ls /private/tmp"):
            self.assertFalse(self.sh(command)[0], command)

    @unittest.skipUnless(os.path.isdir(sandbox.developer()), "needs Apple's developer tools")
    def test_a_small_program_in_c_is_built_and_run(self):
        (self.lane / "c.c").write_text('#include <stdio.h>\nint main(void) { puts("built"); }\n')
        self.assertIn("built", self.sh("cc c.c -o c && ./c", path=sandbox.direct(PATH))[1].splitlines())

    def test_the_home_folder_is_not_opened_when_the_path_or_the_owner_names_it(self):
        for folder in (self.home, self.home.parent, "/"):
            self.assertFalse(self.read(self.home / "diary.txt", path=f"{folder}:{PATH}", also_read=(str(folder),)), folder)

    def test_a_folder_the_owner_added_can_be_read_not_changed_and_opens_nothing_of_pushboats(self):
        shared = self.home / "Library/shared.txt"
        shared.write_text("private")
        more = {"also_read": (str(self.home / "Library"), str(self.home / "lanes"))}
        self.assertFalse(self.read(shared))
        self.assertTrue(self.read(shared, **more))
        self.assertFalse(self.sh(f"echo x > '{shared}'", **more)[0])
        self.assertFalse(self.read(self.kept / "app.pem", **more))
        self.assertFalse(self.read(self.other / "work.txt", **more))

    def test_single_files_of_pushboat_are_opened_one_by_one(self):
        (self.kept / "run.jsonl").write_text("private")
        more = {"files": (self.kept / "run.jsonl",), "writes": (self.kept / "run.handoff",)}
        self.assertTrue(self.read(self.kept / "run.jsonl", **more))
        self.assertTrue(self.sh(f"echo told > '{self.kept}/run.handoff'", **more)[0])
        self.assertFalse(self.sh(f"echo x >> '{self.kept}/run.jsonl'", **more)[0])
        self.assertFalse(self.read(self.kept / "app.pem", **more))

    def test_a_run_cannot_put_a_link_where_its_lane_stood(self):
        self.sh(f"cd / && rm -rf '{self.lane}'; mv '{self.lane}' '{self.own}/home/'; ln -s '{self.home}' '{self.lane}'")
        self.assertTrue(self.lane.is_dir() and not self.lane.is_symlink())
        shutil.rmtree(self.lane)
        self.lane.symlink_to(self.other)  # and one that is there opens nothing
        done = subprocess.run(sandbox.line(self.box(), ["/bin/cat", self.lane / "work.txt"]), capture_output=True, text=True)
        self.assertNotIn("private", done.stdout)

    def test_a_folder_that_a_run_may_write_opens_nothing_when_a_link_stands_there(self):
        kept, outside = self.home / "lanes/.env/cache-1", self.home / "outside"
        for folder in (kept / "npm", kept / "pip", outside):
            folder.mkdir(parents=True)
        (outside / "work.txt").write_text("private")
        more = {"writes": (kept / "npm", kept / "pip")}
        self.assertTrue(self.sh(f"echo one > '{kept}/npm/one'", **more)[0])
        for level in ("hidden", "light"):
            self.sh(f"rm -rf '{kept}/npm' '{kept}/pip'; ln -s '{outside}' '{kept}/npm'; ln -s '{self.kept}' '{kept}/pip'", level=level, **more)
            self.assertTrue((kept / "npm").is_symlink() and (kept / "pip").is_symlink())
            self.assertFalse(self.read(self.kept / "app.pem", level=level, **more))
        self.assertFalse(self.read(outside / "work.txt", **more))
        self.assertFalse(self.sh(f"echo changed > '{outside}/work.txt'", **more)[0])

    def test_nothing_is_emptied_through_a_link_that_a_run_left(self):
        places = self.home / "temporary", self.home / "caches"
        for place in places:
            place.mkdir()
        with mock.patch.object(sandbox, "account_folders", lambda: list(map(str, places))):
            box = self.box(kits=("apple",))
            link, folder = sandbox.apple_folders(box)
            link.symlink_to(self.other)
            folder.mkdir()
            (folder / "old").write_text("old")
            sandbox.settle(box)
        self.assertEqual((self.other / "work.txt").read_text(), "private")
        self.assertFalse((folder / "old").exists())

    def test_the_page_is_closed_on_every_address_and_other_servers_are_open(self):
        page, other = self.listen(), self.listen()
        self.listen("::1", socket.AF_INET6, page)
        self.assertTrue(self.sh(f"nc -z -G 5 127.0.0.1 {other}", port=page)[0])
        for address in ("127.0.0.1", "::1", "0.0.0.0", "localhost"):
            self.assertTrue(self.sh(f"nc -z -G 5 {address} {page}", port=other)[0], address)
            self.assertFalse(self.sh(f"nc -z -G 5 {address} {page}", port=page)[0], address)

    def test_without_the_pages_port_there_is_no_network(self):
        self.assertFalse(self.sh(f"nc -z -G 5 127.0.0.1 {self.listen()}", port=0)[0])

    def test_a_closed_folder_cannot_be_read_under_a_new_name(self):
        for command in ("mv '{0}/Library' m", "mv '{0}/Library/Application Support' m", "mv '{1}' m", "ln '{1}/app.pem' m", "ln -s '{1}' m"):
            said = self.sh(f"rm -rf m; {command.format(self.home, self.kept)}; cat m m/app.pem m/*/app.pem m/*/*/app.pem", level="light")[1]
            self.assertNotIn("private", said.splitlines(), command)
            self.assertTrue((self.kept / "app.pem").exists(), command)

    def test_light_closes_the_page_and_pushboats_folder_and_leaves_the_rest_open(self):
        page = self.listen()
        self.assertTrue(self.read(self.home / "diary.txt", level="light"))
        self.assertFalse(self.read(self.kept / "app.pem", level="light"))
        self.assertFalse(self.sh(f"nc -z -G 5 127.0.0.1 {page}", port=page, level="light")[0])


class WatchingFolders(Boxed):
    """The kit "watch", and what else a run learns with it."""

    def started(self, *command, kits=("watch",)):
        """What a program says that goes on in the lane, as a list that grows."""
        box, said = self.box(path=f"{os.path.dirname(NODE or '')}:{PATH}", files=(sys.executable, sys.base_prefix), kits=kits), []
        run = subprocess.Popen(sandbox.line(box, command), cwd=self.lane, env=sandbox.settle(box), stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True)
        reader = threading.Thread(target=lambda: said.extend(line.strip() for line in run.stdout))
        reader.start()
        for last in (run.stdout.close, reader.join, run.wait, run.kill):
            self.addCleanup(last)
        return said

    def write_until(self, said, words, file, text="x"):
        def tried():
            (self.lane / file).write_text(text)
            time.sleep(0.4)
            return any(words in line for line in said)
        wait_for(tried, 30)

    @unittest.skipUnless(NODE, "needs Node")
    def test_node_watches_a_folder_and_starts_again_when_a_file_changes_with_the_kit_only(self):
        watch = 'require("fs").watch(".", (_, name) => console.log(name)).on("error", e => console.log(e.message))'
        self.write_until(self.started(NODE, "-e", watch, kits=()), "EMFILE", "new")
        self.write_until(self.started(NODE, "-e", watch), "new", "new")
        (self.lane / "main.js").write_text('console.log("one")')
        self.write_until(self.started(NODE, "--watch", "main.js"), "two", "main.js", 'console.log("two")')

    def test_a_run_that_watches_is_told_names_outside_its_lane_that_are_gone(self):
        folders = (self.home, self.other)
        for folder in folders:
            for name in ("changed", "deleted", "renamed"):
                (folder / name).write_text("private")
        said = self.started(sys.executable, "-I", "-c", WATCH, self.home)
        self.write_until(said, "lane-1/first", "first")
        for folder in folders:
            (folder / "made").write_text("private")
            (folder / "changed").write_text("private too")
            (folder / "deleted").unlink()
            (folder / "renamed").rename(folder / "new")
        self.write_until(said, "lane-1/last", "last")
        # macOS keeps to the rules for a file that is there, and not for one that is gone. When this fails, the words at the
        # kit can change
        self.assertEqual({path for path in said if not path.startswith((str(self.lane), str(self.own)))},
                         {str(folder / name) for folder in folders for name in ("deleted", "renamed")})

    def test_a_name_that_is_told_opens_no_temporary_file_of_another_program(self):
        theirs = subprocess.run(["/usr/bin/mktemp"], env={}, capture_output=True, text=True, check=True).stdout.strip()
        self.addCleanup(os.unlink, theirs)
        Path(theirs).write_text("private")
        self.assertFalse(self.read(theirs, kits=("watch",)))
        self.assertTrue(self.sh('mktemp "$TMPDIR/name.XXXXXX"', kits=("watch",))[0])


class WhoIsInside(Boxed):
    def test_a_program_that_moved_away_from_its_run_is_known_by_its_box_and_ended_with_it(self):
        def started(name, level):
            """A program with no parent left, in a session of its own."""
            code = ("import os, sys\nif os.fork(): os.wait(); sys.exit()\nos.setsid()\npid = os.fork()\n"
                    "if pid: print(pid, flush=True); os._exit(0)\n"
                    "for fd in range(3): os.close(fd)\nos.execv('/bin/sleep', ['sleep', '60'])")
            more = {"files": (sys.executable, sys.base_prefix)}
            done = subprocess.run(sandbox.line(self.box(name=name, level=level, **more), [sys.executable, "-I", "-c", code]),
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            pid = int(done.stdout)
            self.addCleanup(lambda: alive(pid) and os.kill(pid, 9))
            return pid
        outside = subprocess.Popen(["/bin/sleep", "60"])
        self.addCleanup(outside.wait)
        self.addCleanup(outside.kill)
        for level in ("hidden", "light"):
            one, two = started("one", level), started("two", level)
            self.assertEqual(sandbox.inside("one"), {one})
            sandbox.end("one")
            wait_for(lambda: not alive(one))
            self.assertEqual((alive(two), outside.poll()), (True, None))


class CannotStart(Boxed):
    def setUp(self):
        super().setUp()
        sandbox.ready.cache_clear()
        self.addCleanup(sandbox.ready.cache_clear)

    def test_a_mac_that_starts_no_sandbox_says_why_and_nothing_is_run_without_one(self):
        broken = self.home / "tools/broken"
        broken.write_text("#!/bin/sh\necho 'not today' >&2\nexit 71\n")
        broken.chmod(0o755)
        for tool in (str(broken), str(self.home / "missing")):
            with mock.patch.object(sandbox, "TOOL", tool):
                self.assertRegex(sandbox.problem(), "^macOS did not start a sandbox, and nothing runs without one. It said: .")
                with self.assertRaises(sandbox.NoSandbox):
                    sandbox.line(self.box(), ["/usr/bin/true"])
        self.assertEqual(sandbox.problem(), "")  # asked again, since it may have been put right

    def test_macos_starts_no_sandbox_inside_another_and_that_is_said(self):
        said = subprocess.run([sandbox.TOOL, "-p", "(version 1)(allow default)", sys.executable, "-c",
                               "from pushboat import sandbox; print(sandbox.problem())"], cwd=REPO, capture_output=True, text=True).stdout
        self.assertIn("Operation not permitted", said)


if __name__ == "__main__":
    unittest.main()
