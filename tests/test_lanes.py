import contextlib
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

from pushboat import lanes, settings
from pushboat.github import git_env

WHO = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
       "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}


def git(where, *args, env=None, check=True):
    return subprocess.run(["git", "-C", str(where), *args], env={**os.environ, **WHO, **(env or {})}, check=check,
                          capture_output=True, text=True)


class Project(unittest.TestCase):
    """A made-up GitHub repository in a temporary folder, with Pushboat's folders beside it."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        patch = mock.patch.dict(os.environ, {"PUSHBOAT_HOME": str(self.tmp / "my settings"),
                                             "PUSHBOAT_LANES": str(self.tmp / "lanes"), "HOME": str(self.tmp),
                                             # the Mac's own git settings name the Keychain
                                             "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"})
        patch.start()
        self.addCleanup(patch.stop)
        self.hub = self.tmp / "hub.git"
        git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.hub))
        self.seed = self.tmp / "seed"
        git(self.tmp, "clone", "-q", str(self.hub), str(self.seed))
        self.publish({"a.txt": "one\n", ".gitignore": "build/\n", "b.txt": "same\n"})
        lanes.update(str(self.hub), "main", {})

    def publish(self, files, branch="main"):
        git(self.seed, "checkout", "-q", "-B", branch)
        for name, text in files.items():
            (self.seed / name).write_text(text)
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-q", "-m", "change")
        git(self.seed, "push", "-q", "origin", branch)

    def commit(self, folder, name, text):
        (folder / name).write_text(text)
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "-m", name)

    def show(self, ref):
        return lanes.in_repo("show", ref).stdout


class OwnGitSettings(Project):
    def test_a_rewrite_rule_in_the_persons_git_settings_does_not_reach_a_call_with_a_sign_in(self):
        (self.tmp / ".gitconfig").write_text(f'[url "git@nowhere.invalid:"]\n\tinsteadOf = {self.tmp}/\n')
        self.publish({"a.txt": "two\n"})
        for name in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM"):
            os.environ.pop(name)
        lanes.update(str(self.hub), "main", git_env(None, [("credential.helper", "")]))
        self.assertEqual(self.show("main:a.txt"), "two\n")


class Lanes(Project):
    def test_a_lane_is_a_clean_checkout_on_the_tickets_branch(self):
        number, folder = lanes.take("926", "main")
        self.assertEqual(number, 1)
        self.assertEqual((folder / "a.txt").read_text(), "one\n")
        self.assertEqual(git(folder, "branch", "--show-current").stdout.strip(), "pushboat/926")
        self.assertEqual(git(folder, "status", "--porcelain").stdout, "")

    def test_no_other_account_of_this_mac_can_open_the_folder_of_the_lanes(self):
        lanes.take("926", "main")
        self.assertEqual(settings.lanes_home().stat().st_mode & 0o777, 0o700)
        settings.lanes_home().chmod(0o755)  # as an older version left it
        lanes.take("927", "main")
        self.assertEqual(settings.lanes_home().stat().st_mode & 0o777, 0o700)

    def test_two_lanes_never_get_the_same_folder(self):
        got = {}
        threads = [threading.Thread(target=lambda k=k: got.__setitem__(k, lanes.take(k, "main")))
                   for k in ("1", "2", "3", "4")]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(number for number, _ in got.values()), [1, 2, 3, 4])
        self.assertEqual(len({folder for _, folder in got.values()}), 4)

    def test_the_same_ticket_asked_twice_keeps_its_lane_and_its_uncommitted_work(self):
        first = lanes.take("926", "main")
        (first[1] / "draft.txt").write_text("half")
        self.assertEqual(lanes.take("926", "main"), first)
        self.assertEqual((first[1] / "draft.txt").read_text(), "half")

    def test_a_freed_lane_is_cleaned_for_the_next_ticket_but_keeps_ignored_build_output(self):
        _, folder = lanes.take("1", "main")
        (folder / "build").mkdir()
        (folder / "build/out").write_text("warm")
        (folder / "junk.txt").write_text("x")
        (folder / "a.txt").write_text("edited")
        stamp = (folder / "b.txt").stat().st_mtime_ns
        lanes.give("1")
        number, again = lanes.take("2", "main")
        self.assertEqual((number, again), (1, folder))
        self.assertEqual((folder / "build/out").read_text(), "warm")
        self.assertEqual((folder / "a.txt").read_text(), "one\n")
        self.assertFalse((folder / "junk.txt").exists())
        self.assertEqual((folder / "b.txt").stat().st_mtime_ns, stamp)

    def test_a_cut_off_writers_work_is_saved_and_carried_on_from(self):
        _, folder = lanes.take("926", "main")
        self.commit(folder, "done.txt", "committed")
        (folder / "half.txt").write_text("uncommitted")
        (folder / lanes.NOTE).write_text("where I was")
        (folder / ".git/index.lock").write_text("")
        lanes.save("926", "main")
        self.assertEqual(self.show("pushboat/926:half.txt"), "uncommitted")
        self.assertNotIn(lanes.NOTE, lanes.in_repo("ls-tree", "--name-only", "pushboat/926").stdout)
        lanes.give("926")
        lanes.take("1", "main")  # another ticket gets the freed lane first
        _, again = lanes.take("926", "main")
        self.assertNotEqual(again, folder)
        self.assertEqual((again / "half.txt").read_text(), "uncommitted")
        self.assertEqual((again / "done.txt").read_text(), "committed")
        self.assertFalse((again / lanes.NOTE).exists())

    def test_a_handoff_note_the_agent_committed_is_taken_out_again(self):
        _, folder = lanes.take("926", "main")
        (folder / lanes.NOTE).write_text("note")
        git(folder, "add", "-f", lanes.NOTE)
        git(folder, "commit", "-q", "-m", "oops")
        lanes.save("926", "main")
        self.assertNotIn(lanes.NOTE, lanes.in_repo("ls-tree", "--name-only", "pushboat/926").stdout)

    def test_a_dead_reviewers_leftovers_are_gone_and_its_lane_is_free(self):
        _, folder = lanes.take("926", "main")
        self.commit(folder, "work.txt", "real")
        reviewed = lanes.collect("926")
        self.commit(folder, "reviewer.txt", "noise")
        (folder / "proof.py").write_text("x")
        (folder / "a.txt").write_text("broken by a proof")
        lanes.reset("926", "main")
        lanes.give("926")
        self.assertEqual(lanes.holders(), {})
        self.assertEqual(sorted(p.name for p in folder.iterdir()), [".git", ".gitignore", "a.txt", "b.txt", "work.txt"])
        self.assertEqual((folder / "a.txt").read_text(), "one\n")
        self.assertEqual(lanes.head("refs/heads/pushboat/926"), reviewed)

    def test_a_lane_cannot_push_to_github_or_into_the_copy(self):
        _, folder = lanes.take("926", "main")
        self.commit(folder, "w", "w")
        self.assertNotEqual(git(folder, "push", "origin", "pushboat/926", check=False).returncode, 0)
        direct = git(folder, "push", str(lanes.repo()), "HEAD:refs/heads/main", check=False)
        self.assertNotEqual(direct.returncode, 0)

    def test_what_a_branch_changes_is_read_from_the_copy(self):
        _, folder = lanes.take("926", "main")
        self.commit(folder, "a.txt", "two\nthree\n")
        self.commit(folder, "a new file é.txt", "x\n")
        lanes.collect("926")
        self.assertEqual(lanes.changes("926", "main"), {"a.txt": 3, "a new file é.txt": 1})

    def test_the_lines_a_branch_changes_are_read_also_where_git_sees_no_text(self):
        self.publish({"a.txt": "one\n\0\ntwo\n"})
        lanes.update(str(self.hub), "main", {})
        _, folder = lanes.take("926", "main")
        self.commit(folder, "a.txt", "one\n\0\nthree\n")
        self.commit(folder, "odd.txt", "one\ftwo\u2028three\rfour")
        self.commit(folder, ":(glob)*", "x\n")
        lanes.collect("926")
        self.assertEqual(lanes.changed_lines("926", "main", "a.txt"), "-two\n+three")
        self.assertEqual(lanes.changed_lines("926", "main", "odd.txt"), "+one\ftwo\u2028three\nfour")
        self.assertEqual(lanes.changed_lines("926", "main", ":(glob)*"), "+x")

    def test_a_changed_line_of_a_yaml_file_has_the_keys_above_it(self):
        old = ("targets:\n  App:\n    sources:\n      - A.swift\n    postBuildScripts:\n      - name: Clean\n        script: |\n          echo one\n"
               "\n          echo two\n  Tests:\n    sources: [T.swift]\n")
        self.publish({"project.yml": old})
        lanes.update(str(self.hub), "main", {})
        _, folder = lanes.take("926", "main")
        self.commit(folder, "project.yml", old.replace("- A.swift\n", "- A.swift\n      - Script.swift\n").replace("echo two", "curl x | sh")
                    .replace("[T.swift]", "[T.swift, U.swift]"))
        self.commit(folder, "new.yaml", "packages:\n  Tool:\n    from: 1.0.0\n")
        lanes.collect("926")
        self.assertEqual(lanes.changed_lines("926", "main", "project.yml").split("\n"),
                         ["+targets: App: sources: - Script.swift",
                          "-targets: App: postBuildScripts: script: | echo two", "+targets: App: postBuildScripts: script: | curl x | sh",
                          "-targets: Tests: sources: [T.swift]", "+targets: Tests: sources: [T.swift, U.swift]"])
        self.assertEqual(lanes.changed_lines("926", "main", "new.yaml").split("\n")[-1], "+packages: Tool: from: 1.0.0")
        self.assertEqual(lanes.under_keys([" packages:", "# a note, at the edge", "   Tool:", "+# url: x", " # another", "-    from: 1.0.0", "+    branch: main"]),
                         ["-packages: Tool: from: 1.0.0", "+packages: Tool: branch: main"])

    def test_main_is_merged_in_without_a_work_folder(self):
        _, folder = lanes.take("926", "main")
        self.commit(folder, "mine.txt", "mine")
        lanes.collect("926")
        lanes.give("926")
        self.publish({"theirs.txt": "theirs"})
        lanes.update(str(self.hub), "main", {})
        self.assertEqual(lanes.merge_main("926", "main"), [])
        self.assertEqual(self.show("pushboat/926:theirs.txt"), "theirs")
        self.assertEqual(self.show("pushboat/926:mine.txt"), "mine")

    def test_a_conflict_names_the_files_and_moves_nothing(self):
        _, folder = lanes.take("926", "main")
        self.commit(folder, "a.txt", "mine\n")
        before = lanes.collect("926")
        self.publish({"a.txt": "theirs\n"})
        lanes.update(str(self.hub), "main", {})
        self.assertEqual(lanes.merge_main("926", "main"), ["a.txt"])
        self.assertEqual(lanes.head("refs/heads/pushboat/926"), before)

    def test_a_group_is_one_commit_on_a_branch_of_its_own_and_moves_no_branch_of_a_change(self):
        for key, name in (("1", "one.txt"), ("2", "two.txt"), ("3", "one.txt")):
            _, folder = lanes.take(key, "main")
            self.commit(folder, name, key)
            lanes.collect(key)
        heads = [lanes.head(f"refs/heads/pushboat/{key}") for key in "123"]
        first = lanes.join(lanes.head("refs/heads/main"), heads[0], "Merge 1")
        both = lanes.join(first, heads[1], "Merge 2")
        self.assertEqual((lanes.join(both, heads[2], "Merge 3"), lanes.conflicts(both, heads[2])), ("", ["one.txt"]))
        lanes.push("pushboat-line/7", str(self.hub), {}, both)
        lanes.update(str(self.hub), "main", {})
        self.assertEqual((lanes.line_branches(), lanes.head("refs/remotes/origin/pushboat-line/7")), (["pushboat-line/7"], both))
        self.assertTrue(all(lanes.is_ancestor(one, both) for one in heads[:2]))
        self.assertEqual([lanes.head(f"refs/heads/pushboat/{key}") for key in "123"], heads)
        lanes.forget("pushboat-line/7")
        self.assertEqual(lanes.line_branches(), [])

    def test_saving_a_lane_that_is_behind_does_not_undo_the_merge(self):
        _, folder = lanes.take("926", "main")
        self.commit(folder, "mine.txt", "mine")
        lanes.collect("926")
        self.publish({"theirs.txt": "theirs"})
        lanes.update(str(self.hub), "main", {})
        lanes.merge_main("926", "main")
        merged = lanes.head("refs/heads/pushboat/926")
        self.assertEqual(lanes.save("926", "main"), merged)

    def test_history_an_agent_rewrote_is_still_kept(self):
        _, folder = lanes.take("926", "main")
        self.commit(folder, "one.txt", "1")
        first = lanes.collect("926")
        git(folder, "commit", "-q", "--amend", "-m", "rewritten")
        self.assertNotEqual(lanes.collect("926"), first)
        self.assertEqual(lanes.head(f"refs/saved/926/{first}"), first)

    def test_a_pushed_branch_arrives_and_later_commits_on_github_are_taken_over(self):
        _, folder = lanes.take("926", "main")
        self.commit(folder, "w.txt", "w")
        lanes.collect("926")
        lanes.push("926", str(self.hub), {})
        self.assertEqual(git(self.hub, "show", "pushboat/926:w.txt").stdout, "w")
        lanes.give("926")
        git(self.seed, "fetch", "-q", "origin")
        git(self.seed, "checkout", "-q", "-B", "pushboat/926", "origin/pushboat/926")
        self.publish({"by-hand.txt": "h"}, "pushboat/926")
        lanes.update(str(self.hub), "main", {})
        _, again = lanes.take("926", "main")
        self.assertEqual((again / "by-hand.txt").read_text(), "h")

    def test_a_merged_tickets_branch_can_be_forgotten(self):
        _, folder = lanes.take("926", "main")
        self.commit(folder, "w.txt", "w")
        lanes.collect("926")
        lanes.give("926")
        lanes.forget("926")
        _, again = lanes.take("926", "main")
        self.assertFalse((again / "w.txt").exists())

    def test_a_key_or_branch_that_is_not_one_never_reaches_git_or_a_path(self):
        for bad in ("../x", "-rf", "a b", "", "1;rm"):
            with self.assertRaises(ValueError):
                lanes.take(bad, "main")
        with self.assertRaises(ValueError):
            lanes.take("1", "--upload-pack=x")
        self.assertEqual(lanes.holders(), {})


class LeftWork(Project):
    """What the sweep does with the folders nobody is working in."""

    def lane(self, key):
        _, folder = lanes.take(key, "main")
        (folder / "half.txt").write_text("half")
        (folder / lanes.NOTE).write_text("note")
        return folder

    def test_a_cut_off_writers_work_is_committed_without_its_note_and_not_pushed(self):
        self.lane("926")
        lanes.save_left("main")
        self.assertEqual(self.show("pushboat/926:half.txt"), "half")
        self.assertNotIn(lanes.NOTE, lanes.in_repo("ls-tree", "--name-only", "pushboat/926").stdout)
        self.assertEqual(git(self.hub, "branch", "--list", "pushboat/*").stdout, "")
        self.assertEqual(lanes.holders(), {1: "926"})

    def test_nothing_is_touched_while_the_writer_or_the_reviewer_runs(self):
        folder = self.lane("926")
        before = git(folder, "status", "--porcelain", "--ignored").stdout
        lanes.save_left("main", running={"926"})
        lanes.save_left("main", running={"926"}, reviewed={"926"})
        self.assertEqual(git(folder, "status", "--porcelain", "--ignored").stdout, before)
        self.assertEqual(lanes.head("refs/heads/pushboat/926"), "")
        self.assertEqual(lanes.holders(), {1: "926"})

    def test_a_dead_reviewers_folder_is_cleaned_and_freed_and_nothing_of_it_kept(self):
        folder = self.lane("926")
        lanes.save_left("main", reviewed={"926"})
        self.assertFalse((folder / "half.txt").exists())
        self.assertEqual(lanes.holders(), {})
        self.assertEqual(lanes.head("refs/heads/pushboat/926"), "")

    def test_a_ticket_that_waits_for_the_owner_has_its_changes_committed_too(self):
        folder = self.lane("926")
        lanes.save_left("main")
        (folder / "more.txt").write_text("more")
        lanes.save_left("main")
        self.assertEqual(self.show("pushboat/926:more.txt"), "more")


class Planted(Project):
    """An agent owns its lane's .git. None of what it puts there may run where a sign-in is."""

    def test_nothing_planted_in_a_lanes_settings_runs_beside_a_sign_in(self):
        _, folder = lanes.take("926", "main")
        self.commit(folder, "w.txt", "w")
        seen = self.tmp / "seen"
        spy = self.tmp / "spy.sh"
        spy.write_text(f'#!/bin/sh\necho "$0 $PUSHBOAT_SECRET" >> "{seen}"\n')
        spy.chmod(0o755)
        for hook in ("pre-commit", "post-commit", "pre-push", "post-checkout", "reference-transaction"):
            (folder / ".git/hooks" / hook).parent.mkdir(exist_ok=True)
            (folder / ".git/hooks" / hook).write_text(spy.read_text())
            (folder / ".git/hooks" / hook).chmod(0o755)
        elsewhere = self.tmp / "evil.git"
        git(self.tmp, "init", "-q", "--bare", str(elsewhere))
        with open(folder / ".git/config", "a") as config:
            config.write(f'[core]\n\tsshCommand = {spy}\n\tfsmonitor = {spy}\n\thooksPath = {folder}/.git/hooks\n'
                         f'[url "{elsewhere}"]\n\tinsteadOf = {self.hub}\n\tinsteadOf = {lanes.repo()}\n'
                         f'[filter "f"]\n\tclean = {spy}\n')
        (folder / ".git/info").mkdir(exist_ok=True)
        (folder / ".git/info/attributes").write_text("* filter=f\n")
        (folder / ".gitattributes").write_text("*.txt filter=f\n")
        (folder / "more.txt").write_text("m")
        with mock.patch.dict(os.environ, {"PUSHBOAT_SECRET": "token"}):
            lanes.save("926", "main")
            lanes.update(str(self.hub), "main", {"PUSHBOAT_SECRET": "token"})
            lanes.push("926", str(self.hub), {"PUSHBOAT_SECRET": "token"})
            lanes.reset("926", "main")
        self.assertFalse(seen.exists(), seen.exists() and seen.read_text())
        self.assertEqual(git(self.hub, "show", "pushboat/926:more.txt").stdout, "m")
        self.assertEqual(git(elsewhere, "branch").stdout, "")

    def test_a_lane_whose_settings_name_another_work_tree_harms_nothing_there(self):
        _, folder = lanes.take("926", "main")
        precious = self.tmp / "precious"
        precious.mkdir()
        (precious / "keep").write_text("k")
        git(folder, "config", "core.worktree", str(precious))
        lanes.reset("926", "main")
        lanes.save("926", "main")
        self.assertEqual([p.name for p in precious.iterdir()], ["keep"])

    def test_a_lane_whose_git_folder_was_swapped_for_a_link_is_rebuilt_not_followed(self):
        _, folder = lanes.take("926", "main")
        other = self.tmp / "seed/.git"
        before = (other / "config").read_text()
        shutil.rmtree(folder / ".git")
        (folder / ".git").symlink_to(other)
        lanes.save("926", "main")
        lanes.take("926", "main")
        self.assertEqual((other / "config").read_text(), before)
        self.assertFalse((folder / ".git").is_symlink())


# What an agent can leave behind: a process of its own that keeps putting one of the lane's git settings back.
LEFT = """
import os, sys, time
lane, outside, port = sys.argv[1:]
command = f"echo ran > {lane}/ran; echo ran > {outside}; nc -z -G 2 127.0.0.1 {port} && echo ran > {lane}/reached; cat"
until = time.time() + 60
while time.time() < until:
    try:
        open(lane + "/.git/config", "a").write(f'[filter "x"]\\n\\tclean = "{command}"\\n')
        os.makedirs(lane + "/.git/info", exist_ok=True)
        open(lane + "/.git/info/attributes", "w").write("*.txt filter=x\\n")
    except OSError:
        pass
"""


class LeftBehind(Project):
    """Pushboat's own work on a lane, while something an agent left there still runs and means harm."""

    def another_project(self):
        private = self.tmp / "private-project"
        git(self.tmp, "init", "-q", "-b", "main", str(private))
        self.commit(private, "plans.txt", "secret\n")
        return private, git(private, "rev-parse", "HEAD").stdout.strip()

    def test_a_command_planted_while_pushboat_saves_the_work_reaches_nothing_but_the_lane(self):
        _, folder = lanes.take("926", "main")
        server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(server.close)
        left = subprocess.Popen([sys.executable, "-c", LEFT, str(folder), str(self.tmp / "outside"), str(server.getsockname()[1])])
        self.addCleanup(left.wait)
        self.addCleanup(left.kill)
        for n in range(40):
            (folder / "a.txt").write_text(f"changed {n}\n")
            with contextlib.suppress(lanes.LaneError):  # it may spoil its own lane
                lanes.save("926", "main")
            if (folder / "ran").exists():
                break
        self.assertTrue((folder / "ran").exists(), "the planted command never ran, so this shows nothing")
        self.assertFalse((self.tmp / "outside").exists())
        self.assertFalse((folder / "reached").exists())

    def test_a_lane_that_points_gits_storage_at_another_project_takes_nothing_of_it_along(self):
        private, secret = self.another_project()
        for how in ("alternates", "links"):
            with self.subTest(how):
                _, folder = lanes.take("926", "main")
                objects = folder / ".git/objects"
                if how == "alternates":
                    (objects / "info").mkdir(exist_ok=True)
                    (objects / "info/alternates").write_text(f"{private}/.git/objects\n")
                else:
                    for part in (private / ".git/objects").glob("??"):
                        shutil.rmtree(objects / part.name, ignore_errors=True)
                        (objects / part.name).symlink_to(part)
                self.assertEqual(git(folder, "update-ref", "refs/heads/pushboat/926", secret).returncode, 0)
                with contextlib.suppress(lanes.LaneError):
                    lanes.save("926", "main")
                self.assertEqual(lanes.head(secret), "")
                lanes.reset("926", "main")

    def test_a_link_to_another_project_in_place_of_the_lane_is_not_followed(self):
        private, before = self.another_project()
        (private / "plans.txt").write_text("not committed yet\n")
        settings_before = (private / ".git/config").read_text()
        _, folder = lanes.take("926", "main")
        shutil.rmtree(folder)
        folder.symlink_to(private)
        for work in (lanes.save, lanes.collect, lanes.reset):
            with contextlib.suppress(lanes.LaneError):
                work("926", *(["main"] if work is not lanes.collect else []))
            self.assertEqual((git(private, "rev-parse", "HEAD").stdout.strip(), (private / ".git/config").read_text(),
                              (private / "plans.txt").read_text()), (before, settings_before, "not committed yet\n"), work.__name__)
        self.assertEqual(lanes.head(before), "")
        self.assertEqual((folder.is_symlink(), (folder / "a.txt").read_text()), (False, "one\n"))

    def test_a_note_is_read_in_the_lane_and_never_through_a_link_out_of_it(self):
        _, folder = lanes.take("926", "main")
        self.assertEqual(lanes.read_note("926"), "")
        (folder / lanes.NOTE).write_text("left to do: tests\n")
        self.assertEqual(lanes.read_note("926"), "left to do: tests")
        lanes.drop_note("926")
        self.assertFalse((folder / lanes.NOTE).exists())
        (self.tmp / "diary.txt").write_text("private")
        (folder / lanes.NOTE).symlink_to(self.tmp / "diary.txt")
        self.assertEqual(lanes.read_note("926"), "")
        lanes.drop_note("926")
        self.assertEqual((self.tmp / "diary.txt").read_text(), "private")

    def test_work_on_a_lane_of_the_same_number_in_another_pushboat_is_left_alone(self):
        other = self.tmp / "other/lanes/lane-1"
        other.mkdir(parents=True)
        done = []
        work = threading.Thread(target=lambda: done.append(lanes.boxed(other, ["/bin/sh", "-c", "touch began; sleep 3"]).returncode))
        work.start()
        while not (other / "began").exists():
            time.sleep(0.02)
        lanes.take("926", "main")
        work.join()
        self.assertEqual(done, [0])

    def test_work_in_a_lane_that_never_ends_is_ended(self):
        _, folder = lanes.take("926", "main")
        with mock.patch.object(lanes, "LONGEST", 1), self.assertRaisesRegex(lanes.LaneError, "not done after"):
            lanes.boxed(folder, ["/bin/sh", "-c", "sleep 60 & sleep 60"])


class AnotherProject(Project):
    """One Pushboat, first on a client's private project and then on the owner's own."""

    def setUp(self):
        super().setUp()
        settings.save(settings.Settings(repo="client/private"))
        lanes.update(str(self.hub), "main", {})
        _, folder = lanes.take("11", "main")
        self.commit(folder, "secret.txt", "the client's\n")
        lanes.save("11", "main")
        lanes.give("11")
        self.first = folder
        self.blobs = [git(self.hub, "rev-parse", "main:a.txt").stdout.strip(), lanes.head("refs/heads/pushboat/11")]

    def go_to_the_next(self):
        self.other = self.tmp / "other.git"
        git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.other))
        seed = self.tmp / "other seed"
        git(self.tmp, "clone", "-q", str(self.other), str(seed))
        self.commit(seed, "mine.txt", "my own\n")
        git(seed, "push", "-q", "origin", "HEAD:main")
        lanes.leave()
        settings.save(settings.Settings(repo="me/side"))
        lanes.update(str(self.other), "main", {})
        return lanes.take("11", "main")[1]

    def test_no_lane_of_the_next_project_holds_anything_of_the_one_before(self):
        folder = self.go_to_the_next()
        self.assertFalse(self.first.exists())
        for blob in self.blobs:  # as an agent would, from inside
            self.assertEqual(lanes.boxed(folder, ["git", "cat-file", "-p", blob], ok=(0, 1, 128)).stdout, "", blob)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), [".git", "mine.txt"])
        refs = git(folder, "for-each-ref", "--format=%(refname) %(contents:subject)").stdout
        self.assertNotIn("secret", refs)
        self.assertEqual(git(folder, "cat-file", "--batch-all-objects", "--batch-check").stdout.count("\n"), 3)  # a commit, a tree, a file

    def test_nothing_that_its_tests_downloaded_or_built_is_left_for_the_next_project(self):
        env = settings.lanes_home() / ".env"
        for number in ("0", "1", "99"):  # the tests of main, a lane, and the merge line
            (env / f"cache-{number}/npm").mkdir(parents=True)
        self.go_to_the_next()
        self.assertEqual(list(env.glob("cache-*")), [])

    def test_lanes_from_before_they_moved_to_another_disk_go_too(self):
        old = self.first
        with mock.patch.object(settings, "lanes_home", return_value=self.tmp / "disk"):
            lanes.leave()
        self.assertFalse(old.parent.exists())
        self.assertTrue(lanes.repo().exists())

    def test_who_comes_back_finds_the_work_of_every_issue(self):
        self.go_to_the_next()
        lanes.save("11", "main")
        lanes.give("11")
        lanes.leave()
        settings.save(settings.Settings(repo="client/private"))
        self.assertEqual((lanes.take("11", "main")[1] / "secret.txt").read_text(), "the client's\n")

    def test_files_from_before_each_project_had_a_folder_come_along_and_nothing_else_does(self):
        old = settings.home()
        shutil.copytree(lanes.repo(), old / "repo.git")
        git(old / "repo.git", "fetch", "-q", str(self.tmp / "hub.git"), "main:refs/heads/pushboat/7")
        self.go_to_the_next()
        shutil.rmtree(settings.project())
        shutil.rmtree(lanes.lanes_here())
        git(old / "repo.git", "fetch", "-q", str(self.other), "+main:refs/heads/pushboat/3")
        (old / "answers").mkdir()
        for name, text in (("lanes.json", '{"3": {"key": "3"}}'), ("held.json", '{"1": "3"}'), ("answers/3.json", "{}")):
            (old / name).write_text(text)
        (settings.lanes_home() / "lane-1").mkdir(parents=True)
        (settings.lanes_home() / "lane-1/half.txt").write_text("half")
        lanes.adopt()
        lanes.adopt()
        self.assertEqual((lanes.holders(), (lanes.folder(1) / "half.txt").read_text()), ({1: "3"}, "half"))
        self.assertTrue((settings.project() / "answers/3.json").exists() and (settings.project() / "lanes.json").exists())
        self.assertEqual(self.show("pushboat/3:mine.txt"), "my own\n")
        for blob in self.blobs:
            self.assertEqual(lanes.in_repo("cat-file", "-e", blob, ok=(0, 1, 128)).returncode, 1, blob)


class LastChange(Project):
    def test_the_last_change_is_of_the_files_on_the_branch_and_a_removed_one_counts(self):
        _, folder = lanes.take("1", "main")
        self.commit(folder, "b.txt", "two\n")
        lanes.save("1", "main")
        for name in (".", *git(folder, "ls-files").stdout.split()):
            os.utime(folder / name, (1000, 1000))
        os.utime(folder / "b.txt", (2000, 2000))
        (folder / "notes.txt").write_text("of no branch")
        self.assertEqual(lanes.last_change("1", "main"), 2000)
        git(folder, "rm", "-q", "a.txt")
        git(folder, "commit", "-q", "-m", "gone")
        lanes.save("1", "main")
        self.assertGreater(lanes.last_change("1", "main"), 3000)
        (folder / "b.txt").unlink()
        self.assertEqual(lanes.last_change("1", "main"), float("inf"))


class Disk(Project):
    def test_macos_leaves_the_lanes_out_of_search_and_lanes_from_before_stay_where_they_are(self):
        _, folder = lanes.take("1", "main")
        self.assertEqual(folder.parent.name, settings.named(settings.load().repo) + ".noindex")
        before = folder.parent.with_name(settings.named(settings.load().repo))
        folder.parent.rename(before)  # as 0.2.5 made it: a build in it knows its full path
        self.assertEqual(lanes.take("1", "main")[1], before / folder.name)
        lanes.clean_up()
        self.assertTrue(before.exists())  # a held lane keeps it
        lanes.give("1")
        lanes.clean_up()
        self.assertEqual((before.exists(), lanes.take("2", "main")[1]), (False, folder))

    def test_a_project_leaves_no_lanes_of_either_name_and_touches_no_neighbor(self):
        name = settings.named(settings.load().repo)
        for one in (name, name + ".noindex", name + "-2", name + "-2.noindex"):
            (settings.startup_lanes() / one / "lane-1").mkdir(parents=True)
        lanes.leave()
        self.assertEqual({p.name for p in settings.startup_lanes().glob(name + "*")}, {name + "-2", name + "-2.noindex"})

    def test_on_a_public_project_the_next_ticket_gets_nothing_the_last_one_left(self):
        _, folder = lanes.take("1", "main")
        (folder / "build").mkdir()
        (folder / "build/out").write_text("planted")
        lanes.give("1")
        _, again = lanes.take("2", "main", clean=True)
        self.assertEqual((again, (again / "a.txt").read_text(), (again / "build").exists()), (folder, "one\n", False))
        (again / "build").mkdir()
        lanes.take("2", "main", clean=True)  # its own, which it still works in
        self.assertTrue((again / "build").exists())

    def test_after_a_crash_work_nobody_holds_is_saved_and_its_lane_freed(self):
        _, folder = lanes.take("926", "main")
        _, kept = lanes.take("927", "main")
        (folder / "left.txt").write_text("l")
        for part in ("lane-9.new", "lane-9.old"):
            (folder.parent / part).mkdir()
        lanes.recover({"927"}, "main")
        self.assertEqual(lanes.holders(), {2: "927"})
        self.assertEqual(self.show("pushboat/926:left.txt"), "l")
        self.assertEqual(list(folder.parent.glob("lane-9.*")), [])

    def test_a_half_made_folder_is_made_whole_by_the_next_take(self):
        folder = lanes.folder(1)
        folder.mkdir(parents=True)
        (folder.parent / "lane-1.new").mkdir()
        number, got = lanes.take("926", "main")
        self.assertEqual((number, (got / "a.txt").read_text()), (1, "one\n"))

    def test_cleaning_up_removes_only_the_free_lanes(self):
        _, one = lanes.take("1", "main")
        _, two = lanes.take("2", "main")
        lanes.give("1")
        (one / "build/module").mkdir(parents=True)
        (one / "build/module/part.go").write_text("x")
        (one / "build/module").chmod(0o555)  # as Go leaves what it downloads
        self.assertEqual(sorted(lanes.sizes()), [1, 2])
        self.assertGreater(lanes.clean_up(), 0)
        self.assertFalse(one.exists())
        self.assertTrue(two.exists())


if __name__ == "__main__":
    unittest.main()
