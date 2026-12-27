"""Checks that `dev` treats commands, signals and terminals like a direct call.

Set REPEAT to run each signal case that many times. The default is 5.
"""
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import time

from support import SIGNALS, DevTest, alive

REPEAT = int(os.environ.get("REPEAT", "5"))

# The file of `pid_file` in a shell script. A path in the script itself could split it into words.
PIDS = '"$PIDS"'

# `env` replaces itself with its arguments, so `dev run -- COMMAND` runs any command.
TASKS = """format = 1

[task.run]
run = "env"
weight = "light"

[task.serve]
run = "env"
weight = "long_running"

[task.missing]
run = "no-such-program"
weight = "light"
"""

# Writes its process ID to argv[1], prints how often each signal arrived, and exits with 40 plus the count.
COUNT = """import os, signal, sys, time
seen = {}
def note(number, frame): seen[number] = seen.get(number, 0) + 1
for number in (1, 2, 3, 15): signal.signal(number, note)
open(sys.argv[1], "w").write(f"{os.getpid()}\\n")
end = time.time() + 10
while not seen and time.time() < end: time.sleep(.005)
time.sleep(.3)
print(sorted(seen.items()), flush=True)
sys.exit(40 + sum(seen.values()))"""


# Runs a shell script with the default handling of SIGTERM, which a shell cannot restore itself.
DEFAULT_TERM = """import os, signal, sys
signal.signal(signal.SIGTERM, signal.SIG_DFL)
os.execvp("sh", ["sh", "-c", sys.argv[1]])"""


class ProcessControl(DevTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.runner = '"$DEV" run --'
        cls.repository(cls.dir.name, TASKS)

    def two_commands(self, first, second):
        """Starts a task that runs the shell scripts `first` and `second`."""
        folder = tempfile.mkdtemp(dir=self.dir.name)
        self.repository(folder, "format = 1\n[task.two]\nrun = ['sh first', 'sh second']\nweight = 'light'\n")
        self.addCleanup(os.chdir, self.dir.name)
        pathlib.Path(folder, "first").write_text(first)
        pathlib.Path(folder, "second").write_text(second)
        return self.start_dev("two", stdout=subprocess.PIPE)

    def pid_file(self):
        """A new file, which the commands that start from now on know as PIDS."""
        handle, path = tempfile.mkstemp(dir=self.dir.name)
        os.close(handle)
        os.environ["PIDS"] = path
        return path

    def pids(self, path, count=1):
        """Waits for `count` process IDs in `path`. Kills them after the test, so a failure leaves nothing."""
        end = time.time() + 10
        while time.time() < end:
            words = pathlib.Path(path).read_text().split()
            if len(words) >= count:
                found = [int(word) for word in words]
                self.addCleanup(lambda: [os.kill(pid, signal.SIGKILL) for pid in found if alive(pid)])
                return found
            time.sleep(0.005)
        self.fail("the command did not start")

    def start(self, *command, **options):
        return self.start_dev("run", "--", *command, **options)

    def start_dev(self, *words, **options):
        process = subprocess.Popen([self.dev, *words], start_new_session=True, **options)

        def clean():
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
            process.communicate()

        self.addCleanup(clean)
        return process

    def output(self, *command, **options):
        return subprocess.run([self.dev, "run", "--", *command], capture_output=True, timeout=20, **options)

    # @mara verifies REQ-STREAMS
    def test_streams_are_unchanged(self):
        data = os.urandom(3_000_000)
        self.assertEqual(self.output("cat", input=data).stdout, data)
        ran = self.output("sh", "-c", "echo out; echo err >&2")
        self.assertEqual((ran.stdout, ran.stderr), (b"out\n", b"err\n"))

    # @mara verifies REQ-STREAMS
    def test_command_reads_the_terminal(self):
        status, shown = self.terminal([self.dev, "run", "--", "sh", "-c", "echo ready; read x; echo got $x"], b"hi\n")
        self.assertEqual(status, 0)
        self.assertIn(b"got hi", shown)

    # @mara verifies REQ-STREAMS
    def test_pager_in_a_pipeline_reads_the_terminal(self):
        script = f"{self.runner} sh -c 'seq 9; sleep 1' | sh -c 'read n; echo ready; read k </dev/tty; echo key $k after $n'; true"
        self.assertIn(b"key q after 1", self.terminal(["bash", "-c", script], b"q\n")[1])

    # @mara verifies REQ-EXIT-STATUS
    def test_exit_status(self):
        self.assertEqual(self.output("sh", "-c", "exit 7").returncode, 7)
        self.assertEqual(self.output("sh", "-c", "kill -SEGV $$").returncode, 128 + signal.SIGSEGV)
        missing = subprocess.run([self.dev, "missing"], capture_output=True)
        self.assertEqual(missing.returncode, 127)
        self.assertIn(b"no-such-program", missing.stderr)

    # @mara verifies REQ-EXIT-STATUS
    def test_closed_pipe_ends_the_command(self):
        script = f"{self.runner} yes | head -1; echo ${{PIPESTATUS[0]}}"
        ran = subprocess.run(["bash", "-c", script], capture_output=True, timeout=20)
        self.assertEqual(ran.stdout, b"y\n141\n")

    # @mara verifies REQ-SIGNALS
    def test_each_signal_arrives_once(self):
        for number in SIGNALS * REPEAT:
            with self.subTest(signal=number.name):
                path = self.pid_file()
                process = self.start(sys.executable, "-c", COUNT, path, stdout=subprocess.PIPE)
                self.pids(path)
                process.send_signal(number)
                shown = process.communicate(timeout=20)[0]
                self.assertEqual((shown.decode().strip(), process.returncode), (f"[({int(number)}, 1)]", 41))

    # @mara verifies REQ-SIGNALS
    def test_ctrl_c_arrives_once(self):
        # Two signals at the same moment merge into one. The delay keeps a forwarded copy apart.
        for _ in range(REPEAT):
            path = self.pid_file()
            started = lambda: os.path.getsize(path) > 0
            _, shown = self.terminal([self.dev, "run", "--", sys.executable, "-c", COUNT, path], b"\x03", ready=started, delay=0.1)
            self.assertIn(b"[(2, 1)]", shown)

    # @mara verifies REQ-SIGNALS
    def test_ctrl_c_stops_the_calling_script(self):
        script = f"{self.runner} sh -c 'echo ready; sleep 5'; echo CONTINUED"
        self.assertNotIn(b"CONTINUED", self.terminal(["bash", "-c", script], b"\x03")[1])

    # @mara verifies REQ-SIGNALS
    def test_ctrl_z_suspends_and_fg_resumes(self):
        script = f"{self.runner} sh -c 'echo ready; sleep 1; echo end'; echo stopped $?; fg; echo fg $?"
        shown = self.terminal(["bash", "--norc", "-ic", script], b"\x1a")[1]
        self.assertIn(b"stopped 148", shown)
        self.assertIn(b"fg 0", shown)

    # @mara verifies REQ-SIGNALS
    def test_command_that_suspends_itself_returns_the_terminal(self):
        for name in ("STOP", "TSTP"):
            with self.subTest(name):
                script = f"{self.runner} sh -c 'kill -{name} $$; echo resumed'; echo stopped $?; fg; echo fg $?"
                shown = self.terminal(["bash", "--norc", "-ic", script], b"")[1]
                self.assertIn(b"stopped 1", shown)
                self.assertIn(b"resumed", shown)
                self.assertIn(b"fg 0", shown)

    # @mara verifies REQ-SIGNALS
    def test_bg_resumes_a_command_that_suspended_itself(self):
        for name, runner in (("alone", self.runner), ("nested", f"{self.runner} {self.runner}")):
            with self.subTest(name):
                script = f"{runner} sh -c 'kill -STOP $$; echo resumed' & until [ -n \"$(jobs -s)\" ]; do sleep .02; done; bg; wait; echo ready; read x"
                shown = self.terminal(["bash", "--norc", "-ic", script], b"\n")[1]
                # Bash also shows the command itself, which contains the word.
                self.assertIn(b"\nresumed\r\n", shown)

    # @mara verifies REQ-SIGNALS
    def test_script_goes_on_after_its_command_was_suspended(self):
        # The script has no job control, so it could not continue a suspended `dev`.
        path = self.pid_file()
        command = f"{self.runner} sh -c 'echo $$ >{PIDS}; kill -STOP $$; echo resumed'; echo script $?"
        script = 'bash -c "$1" & until [ -s "$2" ]; do sleep .02; done; sleep .5; kill -CONT $(cat "$2"); wait; echo ready; read x'
        shown = self.terminal(["bash", "--norc", "-ic", script, "bash", command, path], b"\n")[1]
        self.assertIn(b"\nresumed\r\n", shown)
        self.assertIn(b"script 0", shown)

    # @mara verifies REQ-STOP-GROUP
    def test_command_that_suspends_itself_after_sigterm_is_killed(self):
        path = self.pid_file()
        command = "trap 'kill -STOP $$' TERM; echo $$ >{0}; while :; do sleep .05; done".format(PIDS)
        script = f"{self.runner} sh -c \"$1\" & until [ -s {PIDS} ]; do sleep .02; done; kill -TERM $!; wait $!; echo ended $?; echo ready; read x"
        shown = self.terminal(["bash", "--norc", "-ic", script, "bash", command], b"\n", limit=25)[1]
        self.assertIn(b"ended 137", shown)
        self.assertFalse(alive(self.pids(path)[0]))

    # @mara verifies REQ-SIGNALS
    def test_command_can_handle_a_signal(self):
        path = self.pid_file()
        script = f"trap 'echo caught' INT; echo $$ >{PIDS}; for i in 1 2 3 4 5; do sleep .1; done; exit 5"
        process = self.start("bash", "-c", script, stdout=subprocess.PIPE)
        self.pids(path)
        process.send_signal(signal.SIGINT)
        self.assertEqual((process.communicate(timeout=20)[0], process.returncode), (b"caught\n", 5))

    # @mara verifies REQ-SIGNALS
    def test_ignored_signal_stays_ignored(self):
        path = self.pid_file()
        script = f"trap '' HUP; exec {self.runner} sh -c 'echo $$ >{PIDS}; sleep .4; exit 6'"
        process = subprocess.Popen(["sh", "-c", script])
        self.pids(path)
        process.send_signal(signal.SIGHUP)
        self.assertEqual(process.wait(20), 6)

    # @mara verifies REQ-SIGNALS
    def test_no_command_starts_after_a_signal(self):
        # The first command exits with 0 after the signal. The task still fails, as half of it never ran.
        path = self.pid_file()
        first = f"trap 'exit 0' TERM; echo $$ >{PIDS}; while :; do sleep .05; done"
        process = self.two_commands(first, "echo second")
        self.pids(path)
        process.send_signal(signal.SIGTERM)
        self.assertEqual((process.communicate(timeout=20)[0], process.returncode), (b"", 128 + signal.SIGTERM))
        self.assertEqual(self.two_commands("true", "echo second").communicate(timeout=20)[0], b"second\n")

    # @mara verifies REQ-STOP-GROUP
    def test_sigterm_stops_grandchildren(self):
        for _ in range(REPEAT):
            path = self.pid_file()
            script = f"sleep 60 & echo $! >>{PIDS}; sh -c 'sleep 60; :' & echo $! >>{PIDS}; wait"
            process = self.start("sh", "-c", script)
            started = self.pids(path, 2)
            process.send_signal(signal.SIGTERM)
            self.assertEqual(process.wait(20), 128 + signal.SIGTERM)
            self.assertEqual([pid for pid in started if alive(pid)], [])

    # @mara verifies REQ-STOP-GROUP
    # @mara verifies REQ-LONG-RUNNING
    def test_sigkill_follows_after_ten_seconds(self):
        # One descendant ignores SIGTERM. In the second case, the command itself does, in its own session.
        ignore = "trap '' TERM; echo $$ >>{0}; while :; do sleep 1; done"
        cases = {
            "descendant": ["sh", "-c", "sh -c \"$1\" & wait", "sh"],
            "command in its own session": ["setsid", "sh", "-c"],
        }
        running = []
        for name, command in cases.items():
            path = self.pid_file()
            process = self.start(*command, ignore.format(PIDS))
            started = self.pids(path)
            process.send_signal(signal.SIGTERM)
            running.append((name, process, started, time.monotonic()))
        # No signal here: the command ends and leaves a process that ignores SIGTERM.
        path = self.pid_file()
        leave = f'sh -c "$1" & until [ -s {PIDS} ]; do sleep .01; done'
        process = self.start_dev("serve", "--", "sh", "-c", leave, "sh", ignore.format(PIDS))
        running.append(("left by a long_running command", process, self.pids(path), time.monotonic()))
        time.sleep(9.5)
        for name, process, started, since in running:
            self.assertIsNone(process.poll(), name)
            self.assertTrue(alive(started[0]), name)
        for name, process, started, since in running:
            with self.subTest(name):
                process.wait(20)
                self.assertLess(time.monotonic() - since, 12)
                self.assertEqual([pid for pid in started if alive(pid)], [])

    # @mara verifies REQ-STOP-GROUP
    def test_background_process_survives_a_normal_finish(self):
        path = self.pid_file()
        ran = self.output("sh", "-c", f"sleep 30 >/dev/null 2>&1 & echo $! >{PIDS}")
        self.assertEqual(ran.returncode, 0)
        self.assertTrue(alive(self.pids(path)[0]))

    # @mara verifies REQ-LONG-RUNNING
    def test_long_running_command_leaves_nothing(self):
        for status in (0, 7):
            with self.subTest(status=status):
                path = self.pid_file()
                script = f"sleep 30 >/dev/null 2>&1 & echo $! >{PIDS}; exit {status}"
                self.assertEqual(self.call("serve", "--", "sh", "-c", script).returncode, status)
                self.assertFalse(alive(self.pids(path)[0]))

    # @mara verifies REQ-LONG-RUNNING
    def test_signal_stops_a_long_running_task(self):
        path = self.pid_file()
        process = self.start_dev("serve", "--", "sh", "-c", f"sleep 60 & echo $$ $! >{PIDS}; wait")
        started = self.pids(path, 2)
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.wait(20), 128 + signal.SIGTERM)
        self.assertEqual([pid for pid in started if alive(pid)], [])

    # @mara verifies REQ-LONG-RUNNING
    def test_long_running_task_spares_the_daemon_of_a_light_one(self):
        folder = tempfile.mkdtemp(dir=self.dir.name)
        self.addCleanup(os.chdir, self.dir.name)
        self.repository(folder, """format = 1
[task.build]
run = "sh leave"
weight = "light"
[task.serve]
run = ["sh leave", "sh leave"]
weight = "long_running"
needs = ["build"]
""")
        path = self.pid_file()
        # Each command also notes which of the earlier processes still run.
        pathlib.Path(folder, "leave").write_text(
            f"for pid in $(cat {PIDS}); do kill -0 $pid 2>/dev/null && echo $pid; done; sleep 60 >/dev/null 2>&1 & echo $! >>{PIDS}"
        )
        ran = self.call("serve")
        started = self.pids(path, 3)
        self.assertEqual(ran.returncode, 0)
        self.assertEqual([pid for pid in started if alive(pid)], started[:1])
        self.assertEqual(ran.stdout.split(), [str(started[0])] * 2)

    # @mara verifies REQ-STOP-GROUP
    def test_signal_spares_the_daemon_of_an_earlier_command(self):
        path = self.pid_file()
        process = self.two_commands(
            f"sleep 60 >/dev/null 2>&1 & echo $! >>{PIDS}",
            f"echo $$ >>{PIDS}; sleep 60 & echo $! >>{PIDS}; wait",
        )
        earlier, *current = self.pids(path, 3)
        process.send_signal(signal.SIGTERM)
        process.wait(20)
        self.assertEqual([pid for pid in (earlier, *current) if alive(pid)], [earlier])

    # @mara verifies REQ-STOP-GROUP
    def test_worker_of_a_stubborn_command_can_clean_up(self):
        path = self.pid_file()
        worker = f"trap 'echo cleaned; exit' TERM; echo $$ >>{PIDS}; while :; do sleep .05; done"
        process = self.start("sh", "-c", "trap '' TERM; \"$@\" & while :; do sleep .1; done", "sh", sys.executable, "-c", DEFAULT_TERM, worker, stdout=subprocess.PIPE)
        self.pids(path)
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.communicate(timeout=30)[0], b"cleaned\n")

    # @mara verifies REQ-STOP-GROUP
    def test_process_without_its_first_thread_is_stopped(self):
        path = self.pid_file()
        helper = (
            "import ctypes, os, signal, sys, threading, time\n"
            "def work():\n"
            "    time.sleep(.2); print(os.getpid(), file=open(sys.argv[1], 'w'), flush=True); time.sleep(60)\n"
            "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            "threading.Thread(target=work).start()\n"
            "ctypes.CDLL(None).pthread_exit(None)"
        )
        process = self.start("sh", "-c", '"$1" -c "$2" "$3" & wait', "sh", sys.executable, helper, path)
        started = self.pids(path)
        process.send_signal(signal.SIGTERM)
        process.wait(30)
        self.assertFalse(alive(started[0]))

    # @mara verifies REQ-STOP-GROUP
    def test_caller_can_kill_the_group(self):
        path = self.pid_file()
        process = self.start("sh", "-c", f"echo $$ >{PIDS}; exec sleep 60")
        started = self.pids(path)
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(20)
        # The signal reaches both at once, and nobody waits for the command to be gone.
        end = time.time() + 10
        while alive(started[0]) and time.time() < end:
            time.sleep(0.01)
        self.assertFalse(alive(started[0]))

    # @mara verifies REQ-STOP-GROUP
    def test_nested_runs_leave_nothing(self):
        path = self.pid_file()
        inner = f"trap '' TERM; sleep 60 & echo $! >>{PIDS}; echo $$ >>{PIDS}; while :; do sleep 1; done"
        script = '"$1" run -- sh -c "sh -c \\"\\$1\\" & wait" sh "$2"; :'
        process = self.start("sh", "-c", script, "sh", self.dev, inner)
        started = self.pids(path, 2)
        process.send_signal(signal.SIGTERM)
        process.wait(30)
        self.assertEqual([pid for pid in started if alive(pid)], [])
