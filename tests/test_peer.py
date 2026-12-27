import os
import socket
import subprocess
import sys
import time
import unittest
from unittest import mock

from pushboat import agent, peer

# connects, says it did, and holds the connection open until it is told to leave
SEND = ("import socket, sys\ns = socket.create_connection(('127.0.0.1', int(sys.argv[1])))\n"
        "print(s.getsockname()[1], flush=True)\nsys.stdin.read()\n")
DROP = ("import os, subprocess, sys\nenv = {k: v for k, v in os.environ.items() if k != 'PUSHBOAT_LANE'}\n"
        "subprocess.run(sys.argv[1:], env=env)\n")


class Sent(unittest.TestCase):
    """A real connection on this Mac, looked up with the real lsof and ps."""

    def setUp(self):
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(self.listener.close)
        self.port = self.listener.getsockname()[1]

    def sender(self, marked=False, wrap=False):
        env = {k: v for k, v in os.environ.items() if k != "PUSHBOAT_LANE"}
        if marked:
            env["PUSHBOAT_LANE"] = "12"
        line = [sys.executable, "-c", SEND, str(self.port)]
        if wrap:  # a program between, which drops the marker for its child
            line = [sys.executable, "-c", DROP, *line]
        process = subprocess.Popen(line, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(process.wait)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.stdin.close)
        connection, address = self.listener.accept()
        self.addCleanup(connection.close)
        self.assertEqual(int(process.stdout.readline()), address[1])
        return process, address[1]

    def test_the_owners_own_program_may_press(self):
        _, client = self.sender()
        began = time.monotonic()
        self.assertEqual(peer.refusal(client, self.port, False), "")
        self.assertLess(time.monotonic() - began, 5)  # about a tenth of a second. A busy Mac takes longer, a person waits for it

    def test_an_agent_is_refused_by_its_marker(self):
        _, client = self.sender(marked=True)
        self.assertEqual(peer.refusal(client, self.port, False), peer.AGENT)

    def test_what_an_agent_started_is_refused_even_without_the_marker(self):
        _, client = self.sender(marked=True, wrap=True)
        self.assertEqual(peer.refusal(client, self.port, False), peer.AGENT)

    def test_a_check_of_ours_is_refused_and_so_is_what_it_started(self):
        process, client = self.sender(wrap=True)
        def ours(pid):
            return pid in {process.pid, *agent.under(agent.processes(), process.pid)}
        self.assertEqual(peer.refusal(client, self.port, False, ours), peer.AGENT)

    def test_a_program_of_this_account_may_not_claim_to_be_tailscale(self):
        _, client = self.sender()
        self.assertEqual(peer.refusal(client, self.port, True), peer.AGENT)

    def test_a_sender_that_cannot_be_found_is_refused(self):
        self.assertEqual(peer.refusal(1, self.port, False), peer.UNKNOWN)
        self.assertEqual(peer.refusal(1, self.port, True), peer.UNKNOWN)
        with mock.patch.object(peer, "output", side_effect=OSError):
            with self.assertLogs(level="ERROR"):
                self.assertEqual(peer.refusal(1, self.port, False), peer.UNKNOWN)

    def test_tailscales_daemon_which_this_account_cannot_see_may_press(self):
        ours = f"p{os.getpid()}\nn127.0.0.1:{self.port}->127.0.0.1:50000\n"
        with mock.patch.object(peer, "output", return_value=ours):
            self.assertEqual(peer.refusal(50000, self.port, True), "")


if __name__ == "__main__":
    unittest.main()
