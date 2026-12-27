"""Checks how tasks share the machine through Berth."""
import os
import pathlib
import shlex
import shutil
import signal
import subprocess
import time
import unittest
import unittest.mock

from support import DevTest, alive

# Writes down how it was called, then runs the command as Berth does.
STAND_IN = """#!/bin/sh
echo "berth $*" >>"$CALLS"
while [ "$1" != -- ]; do shift; done
shift
exec "$@"
"""

TASKS = """format = 1

[task]
standard = "echo standard"
missing = "no-such-program"

[task.light]
run = "echo light"
weight = "light"

[task.shared]
run = ["echo one", "echo two"]
weight = "shared"

[task.exclusive]
run = "echo exclusive"
weight = "exclusive"

[task.exclusive.variant.quick]
weight = "light"

[task.exclusive.variant.watch]
weight = "long_running"

[task.serve]
run = "echo serve"
weight = "long_running"

[task.path]
run = "tool"
env = { PATH = "PLACEHOLDER/tools" }

[task.group]
needs = ["light", "standard"]
weight = "exclusive"

[task.state]
run = "berth status"
weight = "light"

[task.held]
run = "berth status"

[task.outer]
run = "DEV inner"

[task.inner]
run = "echo inner"
weight = "exclusive"

[task.fails]
run = "sh -c 'exit 75'"

[task.stubborn]
run = "env -u BERTH_SLOT sh stubborn"

[task.queues-itself]
run = "berth -- sh stubborn"
weight = "light"

[task.talks]
run = "sh -c 'echo ready; sleep 5'"

[task.text]
run = "tools/text"

[task.waits]
run = "sh -c 'sleep 30 & echo $$ $! >pids; wait'"
"""


class Queue(DevTest):
    def setUp(self):
        self.root = os.path.join(self.dir.name, "repository")
        self.repository(self.root, TASKS.replace("PLACEHOLDER", self.root).replace("DEV", shlex.quote(self.dev)))
        self.calls = pathlib.Path(self.root, "calls")
        for name, text in (("bin/berth", STAND_IN), ("tools/tool", "#!/bin/sh\necho tool\n")):
            file = pathlib.Path(self.root, name)
            file.parent.mkdir(exist_ok=True)
            file.write_text(text)
            file.chmod(0o755)
        pathlib.Path(self.root, "tools/text").write_text("echo text\n")

    def queued(self, *words, before=""):
        """How a call with the stand-in for Berth ended, and what the stand-in was asked to run."""
        self.calls.write_text("")
        path = before + os.path.join(self.root, "bin") + os.pathsep + os.environ["PATH"]
        ran = self.call(*words, env={**os.environ, "PATH": path, "CALLS": str(self.calls)})
        return ran, self.calls.read_text().splitlines()

    # @mara verifies REQ-WEIGHT
    def test_weight_selects_the_queue(self):
        cases = {
            ("light",): ("light\n", []),
            ("standard",): ("standard\n", ["berth -- echo standard"]),
            ("shared",): ("one\ntwo\n", ["berth -- echo one", "berth -- echo two"]),
            ("exclusive",): ("exclusive\n", ["berth --exclusive -- echo exclusive"]),
            ("exclusive", "--variant", "quick"): ("exclusive\n", []),
            ("path",): ("tool\n", ["berth -- tool"]),
            # The group itself takes no slot.
            ("group",): ("light\nstandard\n", ["berth -- echo standard"]),
        }
        for words, (shown, asked) in cases.items():
            with self.subTest(words):
                ran, calls = self.queued(*words)
                self.assertEqual((ran.returncode, ran.stdout, calls), (0, shown, asked))

    # @mara verifies REQ-LONG-RUNNING
    def test_long_running_task_is_not_queued(self):
        for words, shown in ((("serve",), "serve\n"), (("exclusive", "--variant", "watch"), "exclusive\n")):
            with self.subTest(words):
                ran, calls = self.queued(*words)
                self.assertEqual((ran.returncode, ran.stdout, calls), (0, shown, []))

    # @mara verifies REQ-WEIGHT
    def test_missing_program_does_not_wait(self):
        ran, calls = self.queued("missing")
        self.assertEqual((ran.returncode, calls), (127, []))
        self.assertIn("cannot find the program no-such-program", ran.stderr)

    # @mara verifies REQ-EXIT-STATUS
    def test_program_that_cannot_run_does_not_wait(self):
        ran, calls = self.queued("text")
        self.assertEqual((ran.returncode, calls), (126, []))
        self.assertIn("cannot start tools/text", ran.stderr)

    # @mara verifies REQ-WEIGHT
    def test_berth_is_found_like_any_program(self):
        folder = pathlib.Path(self.root, "text")
        folder.mkdir(exist_ok=True)
        folder.joinpath("berth").write_text("not executable\n")
        for name, before in (("a file that cannot run", f"{folder}:"), ("a name that is not UTF-8", "/bad\udcff:")):
            with self.subTest(name):
                ran, calls = self.queued("standard", before=before)
                self.assertEqual((ran.returncode, calls), (0, ["berth -- echo standard"]))
        # The only Berth is one that cannot run, so there is no queue.
        ran = self.call("standard", env={**os.environ, "PATH": f"{folder}:{os.environ['PATH']}"})
        self.assertEqual((ran.returncode, ran.stdout), (0, "standard\n"))

    # @mara verifies REQ-NO-QUEUE
    def test_every_task_runs_without_berth(self):
        for words, shown in ((("light",), "light\n"), (("shared",), "one\ntwo\n"), (("exclusive",), "exclusive\n"), (("path",), "tool\n")):
            with self.subTest(words):
                ran = self.call(*words)
                self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, shown, ""))


@unittest.skipUnless(os.environ.get("BERTH"), "needs Berth")
class RealBerth(DevTest):
    """Uses a queue of its own with one slot, so nothing else on the machine takes part."""

    def setUp(self):
        self.root = os.path.join(self.dir.name, "repository")
        self.repository(self.root, TASKS.replace("PLACEHOLDER", self.root).replace("DEV", shlex.quote(self.dev)))
        pathlib.Path(self.root, "stubborn").write_text("trap '' TERM; echo $$ >pids; while :; do sleep .1; done")
        pathlib.Path(self.root, "berth.toml").write_text("slots = 1\nwait_exclusive_secs = 1\n")
        self.environment = {
            **os.environ,
            "PATH": os.environ["PATH"] + os.pathsep + os.path.dirname(os.environ["BERTH"]),
            "BERTH_CONFIG": os.path.join(self.root, "berth.toml"),
            "BERTH_RUNTIME_DIR": os.path.join(self.root, "queue"),
        }

    # @mara verifies REQ-WEIGHT
    def test_only_a_queued_task_holds_a_slot(self):
        self.assertIn("slots: 0 of 1", self.call("state", env=self.environment).stdout)
        self.assertIn("slots: 1 of 1", self.call("held", env=self.environment).stdout)

    # @mara verifies REQ-LONG-RUNNING
    def test_long_running_task_starts_while_the_queue_is_full(self):
        process, _ = self.start("waits")
        self.assertIn("slots: 1 of 1", self.call("state", env=self.environment).stdout)
        ran = self.call("serve", env=self.environment)
        self.assertEqual((ran.returncode, ran.stdout), (0, "serve\n"))
        self.assertIsNone(process.poll())

    # @mara verifies REQ-WEIGHT
    def test_nested_call_takes_no_second_slot(self):
        ran = self.call("outer", env=self.environment)
        self.assertEqual((ran.returncode, ran.stdout), (0, "inner\n"))

    # @mara verifies REQ-EXIT-STATUS
    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-STOP-GROUP
    def test_status_and_signals_survive_the_queue(self):
        self.assertEqual(self.call("fails", env=self.environment).returncode, 75)
        for number in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(number.name):
                process, started = self.start("waits")
                # A measurement cannot start now and gives up after its wait limit.
                if number == signal.SIGTERM:
                    self.assertEqual(self.call("inner", env=self.environment).returncode, 75)
                process.send_signal(number)
                self.assertIn(process.wait(25), (-number, 128 + number))
                self.assertEqual([pid for pid in started if alive(pid)], [])

    # @mara verifies REQ-SIGNALS
    def test_ctrl_c_stops_the_calling_script(self):
        script = f"{shlex.quote(self.dev)} talks; echo CONTINUED"
        with unittest.mock.patch.dict(os.environ, self.environment):
            shown = self.terminal(["bash", "-c", script], b"\x03")[1]
        self.assertNotIn(b"CONTINUED", shown)

    def native_berth(self):
        """The program that holds the slot. Berth from npm is a script that starts it."""
        look = [os.environ["BERTH"], "--", "sh", "-c", "readlink /proc/$PPID/exe"]
        return subprocess.run(look, env=self.environment, capture_output=True, text=True, check=True).stdout.strip()

    def install_berth(self, name):
        """Puts a copy of Berth with the file name `name` in a new folder, and returns its path."""
        copy = pathlib.Path(self.root, "installed", name)
        copy.parent.mkdir()
        shutil.copy(self.native_berth(), copy)
        return copy

    def find_first(self, folder):
        self.environment["PATH"] = f"{folder}:{self.environment['PATH']}"

    def check_slot_outlives_command(self, task, once_started=lambda: None):
        process, started = self.start(task)
        once_started()
        since = time.monotonic()
        process.send_signal(signal.SIGTERM)
        used = lambda: "slots: 1 of 1" in self.call("state", env=self.environment).stdout
        while process.poll() is None and time.monotonic() - since < 25:
            # The command can end between the two looks, but not come back.
            held, runs = used(), alive(started[0])
            self.assertTrue(held or not runs, "the command runs without its slot")
            time.sleep(0.01 if time.monotonic() - since > 9.5 else 0.5)
        self.assertEqual(process.wait(1), 128 + signal.SIGKILL)
        self.assertTrue(9.5 < time.monotonic() - since < 12)
        self.assertFalse(alive(started[0]))

    # @mara verifies REQ-STOP-GROUP
    # @mara verifies REQ-WEIGHT
    def test_stubborn_command_keeps_its_slot_until_it_is_killed(self):
        # Berth can have any file name, for example one with its version.
        copy = self.install_berth("berth-1.2.3")
        copy.with_name("berth").symlink_to(copy.name)
        self.find_first(copy.parent)
        self.check_slot_outlives_command("stubborn")

    # @mara verifies REQ-STOP-GROUP
    # @mara verifies REQ-WEIGHT
    def test_stubborn_command_keeps_its_slot_when_an_update_removes_berth(self):
        # Like the package from npm: a script that replaces itself with the program.
        copy = self.install_berth("berth")
        launcher = pathlib.Path(self.root, "launcher", "berth")
        launcher.parent.mkdir()
        launcher.write_text(f'#!/bin/sh\nexec {shlex.quote(str(copy))} "$@"\n')
        launcher.chmod(0o755)
        self.find_first(launcher.parent)

        def update():
            copy.unlink()
            launcher.unlink()

        self.check_slot_outlives_command("stubborn", update)

    # @mara verifies REQ-STOP-GROUP
    def test_stubborn_command_of_a_task_that_calls_berth_keeps_its_slot(self):
        self.check_slot_outlives_command("queues-itself")

    # @mara verifies REQ-STOP-GROUP
    def test_stubborn_command_without_a_slot_is_killed_in_time(self):
        # Berth cannot use this as its directory, so it runs the command without a slot.
        self.environment["BERTH_RUNTIME_DIR"] = os.path.join(self.root, "berth.toml")
        process, started = self.start("stubborn")
        since = time.monotonic()
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.wait(25), 128 + signal.SIGKILL)
        self.assertTrue(9.5 < time.monotonic() - since < 12)
        self.assertFalse(alive(started[0]))

    def start(self, task):
        """Starts `task`, and returns it with the process IDs that it wrote down."""
        pids = pathlib.Path(self.root, "pids")
        pids.unlink(missing_ok=True)
        process = subprocess.Popen([self.dev, task], env=self.environment, start_new_session=True)
        # The last one runs first. A task that still runs must not hold up the end of the test.
        self.addCleanup(process.wait)
        self.addCleanup(self.stop, process.pid)
        end = time.time() + 10
        while time.time() < end and not (pids.exists() and pids.read_text().endswith("\n")):
            time.sleep(0.01)
        return process, [int(pid) for pid in pids.read_text().split()]

    @staticmethod
    def stop(group):
        try:
            os.killpg(group, signal.SIGKILL)
        except ProcessLookupError:
            pass
