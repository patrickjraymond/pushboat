"""Every test process starts with a settings folder and a lanes folder of its own, and each test sets its own on top. What
goes on after a test has put those back, as a thread can on a busy Mac, finds these: never the Pushboat this account uses."""
import atexit
import os
import shutil
import tempfile

NOBODYS = tempfile.mkdtemp(prefix="pushboat-tests-")
atexit.register(shutil.rmtree, NOBODYS, ignore_errors=True)
os.environ.update(PUSHBOAT_HOME=os.path.join(NOBODYS, "settings"), PUSHBOAT_LANES=os.path.join(NOBODYS, "lanes"))
