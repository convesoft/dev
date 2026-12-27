"""Checks how the steps of one call run side by side.

The steps wait for files, so that the order never depends on how fast the machine is.
"""
import array
import fcntl
import json
import os
import pathlib
import pty
import re
import resource
import select
import shlex
import signal
import subprocess
import sys
import termios
import time
import tty

from support import DevTest, alive, commit, git, queue_environment, scoped

# Says that it runs, and ends when the file `end-NAME` exists.
HOLD = """echo $$ >"pid-$1"; echo "$1" >>started
until [ -e "end-$1" ] || [ ! -e dev.toml ]; do sleep .02; done
echo "$1" >>ended; echo "output of $1"; exit "${2:-0}\""""

# Says how often each signal arrived.
COUNT = """import signal, sys, time
seen = {}
def note(number, frame): seen[number] = seen.get(number, 0) + 1
for number in (1, 2, 3, 15): signal.signal(number, note)
open("started", "a").write(sys.argv[1] + "\\n")
end = time.monotonic() + 10
while not seen and time.monotonic() < end: time.sleep(.005)
time.sleep(.3)
print(sys.argv[1], sorted(seen.items()), flush=True)"""

# Handles SIGINT and SIGTERM and succeeds, as it does once the file `finish` exists. What it leaves behind takes its time to stop.
LINGER = """import os, signal, time
def stop(*_): open("asked", "w").write("x"); time.sleep(1); os._exit(0)
ready, tell = os.pipe()
child = os.fork() == 0
if child:
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, stop)
    os.write(tell, b"x")
else:
    for number in (signal.SIGINT, signal.SIGTERM): signal.signal(number, lambda *_: os._exit(0))
    os.read(ready, 1)
    open("started", "w").write(str(os.getppid()))
while os.path.exists("dev.toml") and (child or not os.path.exists("finish")): time.sleep(.02)"""


def group(weights, **more):
    """The tasks of `weights`, each of which holds under its name, and the group `all`."""
    tasks = "".join(f'[task.{name}]\nrun = "sh hold {name}"\nweight = "{weight}"\n' for name, weight in weights.items())
    return f"format = 1\n{tasks}[task.all]\nneeds = {json.dumps([*weights, *more.get('needs', [])])}\n{more.get('text', '')}"


class Parallel(DevTest):
    """Uses a queue and settings of its own, so nothing else on the machine takes part."""

    def prepare(self, tasks, settings="slots = 1\n"):
        self.root = os.path.join(os.path.realpath(self.dir.name), f"r{time.monotonic_ns()}")
        self.repository(self.root, tasks.replace("PROGRAM", shlex.quote(self.dev)))
        pathlib.Path("hold").write_text(HOLD)
        pathlib.Path("count").write_text(COUNT)
        self.environment = queue_environment(self.root, settings) if settings else dict(os.environ)
        self.slots = pathlib.Path(self.root, "runtime", "queue")

    def begin(self, *words, **options):
        options = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL, **options}
        process = subprocess.Popen([self.dev, *words], env=self.environment, start_new_session=True, text=True, **options)
        self.addCleanup(process.communicate)
        self.addCleanup(self.stop, process.pid)
        return process

    @staticmethod
    def stop(group):
        try:
            os.killpg(group, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def until(self, found, what):
        end = time.monotonic() + 15
        while not found():
            self.assertLess(time.monotonic(), end, what)
            time.sleep(0.01)

    def keeps_output(self, call):
        """Whether `call` still has output of its steps in files without a name."""
        for file in pathlib.Path(f"/proc/{call.pid}/fd").iterdir():
            try:
                if "dev-output" in os.readlink(file):
                    return True
            except FileNotFoundError:
                continue
        return False

    def until_given_up(self, call):
        """Waits until `call` kept output, and then dropped it."""
        self.until(lambda: self.keeps_output(call), "dev keeps the output")
        self.until(lambda: not self.keeps_output(call), "dev gives up")

    def script(self, text):
        """Starts `text` with Bash in a new terminal, and returns its process ID and the terminal."""
        pid, terminal = pty.fork()
        if pid == 0:
            os.environ.update(self.environment)
            os.execvp("bash", ["bash", "-c", text])
        self.addCleanup(os.close, terminal)
        return pid, terminal

    def assert_interrupted(self, pid, terminal):
        """Reads the terminal of a `script` to its end. Ctrl-C must have ended it, not only `dev`."""
        shown = b""
        try:
            while part := os.read(terminal, 65536):
                shown += part
        except OSError:
            pass
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), -signal.SIGINT, shown)
        self.assertNotIn(b"CONTINUED", shown)
        self.assertNotIn(b"AFTER", shown)

    def is_helper(self, pid):
        """Whether `pid` runs `dev` for this test."""
        try:
            return os.path.samefile(f"/proc/{pid}/exe", self.dev) and f"DEV_RUNTIME_DIR={self.root}/".encode() in pathlib.Path(f"/proc/{pid}/environ").read_bytes()
        except OSError:
            return False

    @staticmethod
    def wakeups(pid):
        """How often `pid` stopped to wait."""
        return int(re.search(r"^voluntary_ctxt_switches:\s+(\d+)", pathlib.Path(f"/proc/{pid}/status").read_text(), re.M)[1])

    @staticmethod
    def unread(pipe):
        """How many bytes wait in `pipe`."""
        count = array.array("i", [0])
        fcntl.ioctl(pipe, termios.FIONREAD, count)
        return count[0]

    def until_full(self, pipe):
        """Waits until `pipe` takes nothing more. How much it holds depends on how it was written."""
        seen = []

        def is_full():
            seen.append(self.unread(pipe))
            return seen[-1] > 1024 and len(seen) > 30 and len(set(seen[-30:])) == 1

        self.until(is_full, "the pipe is full")

    def names(self, file):
        path = pathlib.Path(self.root, file)
        return path.read_text().split() if path.exists() else []

    def until_started(self, *names):
        """Waits until exactly `names` have started, in any order. A moment later, nothing else has."""
        self.until(lambda: len(self.names("started")) >= len(names), f"{names} start, not {self.names('started')}")
        time.sleep(0.3)
        self.assertEqual(sorted(self.names("started")), sorted(names))

    def end(self, *names):
        for name in names:
            pathlib.Path(self.root, f"end-{name}").touch()

    def said(self, process, status=0):
        said = scoped(process.communicate(timeout=60)[0])
        self.assertEqual(process.returncode, status, said)
        return said.splitlines()

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-NEEDS
    def test_light_steps_run_together_and_needs_order_them(self):
        after = '[task.after]\nrun = "sh hold after"\nweight = "light"\nneeds = ["a", "b"]\n'
        self.prepare(group({"a": "light", "b": "light"}, needs=["after"], text=after))
        call = self.begin("all")
        self.until_started("a", "b")
        self.end("b")
        self.until(lambda: self.names("ended") == ["b"], "b ends")
        self.until_started("a", "b")
        self.end("a", "after")
        said = self.said(call)
        self.assertEqual(sorted(said[:2]), ["dev: a: started", "dev: b: started"])
        self.assertEqual(said[2:], [
            "dev: b: output:", "output of b", "dev: a: output:", "output of a",
            "dev: after: started", "dev: after: output:", "output of after",
            "dev: a: passed", "dev: b: passed", "dev: after: passed",
        ])

    # @mara verifies REQ-PARALLEL-STEPS
    def test_as_many_light_steps_run_as_there_are_threads(self):
        cpus = sorted(os.sched_getaffinity(0))[:2]
        names = [f"s{i}" for i in range(len(cpus) + 1)]
        self.prepare(group(dict.fromkeys(names, "light")))
        call = self.begin("all", preexec_fn=lambda: os.sched_setaffinity(0, cpus))
        self.until_started(*names[:-1])
        self.end(names[0])
        self.until_started(*names)
        self.end(*names)
        self.said(call)

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies ADR-PARALLEL-SLOTS
    # @mara verifies REQ-NO-QUEUE
    def test_shared_steps_take_a_slot_each(self):
        weights = {"a": "shared", "b": "shared", "c": "shared", "quick": "light"}
        # Without a settings file, or with a broken one, there are no slots that could be free.
        for settings, together in (("slots = 1\n", 1), ("slots = 2\n", 2), ("slots = 9\n", 3), (None, 1), ("slots = 'x'\n", 1)):
            with self.subTest(settings):
                self.prepare(group(weights), settings)
                call = self.begin("all")
                shared = ["a", "b", "c"]
                self.until_started(*shared[:together], "quick")
                if settings and "x" not in settings:
                    self.assertEqual(len(list(self.slots.glob("[0-9]*"))), together)
                for i, name in enumerate(shared):
                    self.end(name)
                    self.until_started(*shared[:i + 1 + together], "quick")
                self.end("quick")
                self.assertEqual(self.said(call)[-4:], [f"dev: {name}: passed" for name in weights])

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-NESTED-SLOT
    def test_call_inside_a_slot_runs_one_shared_step_at_a_time(self):
        self.prepare(group({"a": "shared", "b": "shared"}, text='[task.outer]\nrun = "PROGRAM all"\n'), "slots = 4\n")
        call = self.begin("outer")
        self.until_started("a")
        self.assertEqual(len(list(self.slots.glob("[0-9]*"))), 1)
        self.end("a", "b")
        self.said(call)

    # @mara verifies REQ-PARALLEL-STEPS
    def test_exclusive_step_runs_alone(self):
        for settings in ("slots = 4\n", None):
            with self.subTest(settings):
                self.prepare(group({"alone": "exclusive", "quick": "light", "a": "shared", "second": "exclusive"}), settings)
                call = self.begin("all")
                self.until_started("quick", "a")
                self.end("a")
                self.until(lambda: self.names("ended") == ["a"], "a ends")
                self.until_started("quick", "a")
                self.end("quick")
                self.until_started("quick", "a", "alone")
                self.end("alone", "second")
                self.said(call)
                self.assertEqual(self.names("ended"), ["a", "quick", "alone", "second"])

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-QUEUE-ORDER
    def test_two_calls_share_the_slots(self):
        weights = {"a": "shared", "b": "shared", "alone": "exclusive", "quick": "light"}
        self.prepare(group(weights).replace("sh hold", "sh note"), "slots = 2\n")
        # Notes when each step runs. The clock is that of the machine, which both calls share.
        pathlib.Path("note").write_text('read s _ </proc/uptime; sleep .3; read e _ </proc/uptime; echo "$1 $s $e" >>ran\n')
        calls = [self.begin("all") for _ in range(4)]
        for call in calls:
            self.assertEqual(self.said(call)[-4:], [f"dev: {name}: passed" for name in weights])
        ran = [(name, float(start), float(end)) for name, start, end in (line.split() for line in pathlib.Path("ran").read_text().splitlines())]
        self.assertEqual(len(ran), 16)
        queued = [one for one in ran if one[0] != "quick"]
        for name, start, end in queued:
            beside = [one for one in queued if one[1] < end and one[2] > start]
            # The one itself counts too. Without the hundredths, a slot can change hands within one tick.
            self.assertLessEqual(len([one for one in beside if one[1] <= start]), 1 if name == "alone" else 2, ran)
            if name == "alone":
                self.assertEqual(len(beside), 1, ran)

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-QUEUE-FAILURE
    def test_wait_limit_does_not_count_beside_a_step_of_the_same_call(self):
        self.prepare(group({"a": "shared", "b": "shared"}, text='[task.other]\nrun = "sh hold other"\n'), "slots = 2\nwait_shared_secs = 1\n")
        other = self.begin("other")
        self.until_started("other")
        call = self.begin("all")
        self.until(lambda: len(self.names("started")) == 2, "one step runs")
        first = self.names("started")[1]
        second = {"a": "b", "b": "a"}[first]
        time.sleep(2.5)
        self.until_started("other", first)
        self.end(first)
        self.until_started("other", first, second)
        self.end(second)
        said = "\n".join(self.said(call))
        self.assertIn(f"dev: {second}: waiting for a slot, position 1 in the queue", said)
        self.assertNotIn("without", said)
        self.end("other")
        self.said(other)
        # Without a step of the same call, the limit counts as always.
        self.prepare(group({"a": "shared", "quick": "light"}, text='[task.other]\nrun = "sh hold other"\n'), "slots = 1\nwait_shared_secs = 1\n")
        other = self.begin("other")
        self.until_started("other")
        call = self.begin("all")
        self.until(lambda: "a" in self.names("started"), "a runs without a slot")
        self.end("a", "quick", "other")
        self.assertIn("dev: a: waited 1s for a slot (wait_shared_secs), so this runs without one", self.said(call))

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-STREAMS
    def test_output_is_unchanged_in_blocks(self):
        self.prepare("""format = 1
[task.mixed]
run = ["sh mixed one", "sh mixed two"]
weight = "light"
[task.binary]
run = "cat data"
weight = "light"
[task.silent]
run = "true"
weight = "light"
[task.all]
needs = ["mixed", "binary", "silent"]
""")
        # The last line opens the stream again, which would empty a file.
        pathlib.Path("mixed").write_text('for i in 1 2 3; do echo "$1 out $i"; echo "$1 err $i" >&2; sleep .05; done; echo "$1 again" >/dev/stderr')
        data = os.urandom(3_000_000) + b"no line end"
        pathlib.Path("data").write_bytes(data)
        lines = [f"{name} {rest}" for name in ("one", "two") for rest in ("out 1", "err 1", "out 2", "err 2", "out 3", "err 3", "again")]
        ran = subprocess.run([self.dev, "all"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=self.environment, timeout=30).stdout
        self.assertIn(("dev: mixed: output:\n" + "\n".join(lines) + "\ndev: ").encode(), ran)
        self.assertIn(b"dev: binary: output:\n" + data + b"\ndev: ", ran)
        self.assertNotIn(b"silent: output", ran)
        # Two places get what the step wrote to each.
        ran = subprocess.run([self.dev, "all"], capture_output=True, env=self.environment, timeout=30)
        out = "".join(f"{line}\n" for line in lines if " out " in line).encode()
        self.assertIn(ran.stdout, (out + data, data + out))
        self.assertIn("\n".join(["dev: mixed: output:", *(line for line in lines if " out " not in line)]) + "\ndev: ", ran.stderr.decode())

    # @mara verifies REQ-PARALLEL-STEPS
    def test_large_output_blocks_no_step_and_fills_no_memory(self):
        size = 200_000_000
        text = f'[task.large]\nrun = "sh -c \'head -c {size} /dev/zero; echo large >>ended; until [ -e go ] || [ ! -e dev.toml ]; do sleep .02; done\'"\nweight = "light"\n'
        self.prepare(group({"a": "light"}, needs=["large"], text=text))
        # Nobody reads the output of `dev` until every step has written all of it.
        call = subprocess.Popen([self.dev, "all"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=self.environment, start_new_session=True)
        self.addCleanup(call.communicate)
        self.addCleanup(self.stop, call.pid)
        self.until(lambda: self.names("ended") == ["large"], "the large step is not blocked")
        used = 0
        for status in pathlib.Path("/proc").glob("[0-9]*/status"):
            try:
                if os.getpgid(int(status.parent.name)) != call.pid or not os.path.samefile(status.parent / "exe", self.dev):
                    continue
                used = max(used, *(int(line.split()[1]) for line in status.read_text().splitlines() if line.startswith("VmHWM:")))
            except OSError:
                continue
        self.assertGreater(used, 0)
        self.assertLess(used, 50_000)
        pathlib.Path("go").touch()
        self.end("a")
        self.assertEqual(len(call.communicate(timeout=60)[0]), size + len("output of a\n"))
        self.assertEqual(call.returncode, 0)

    # @mara verifies REQ-PARALLEL-STEPS
    def test_lost_output_fails_the_step(self):
        self.prepare('format = 1\n[task.a]\nrun = "head -c 3000000 /dev/zero"\nweight = "light"\n[task.b]\nrun = "true"\nweight = "light"\n[task.all]\nneeds = ["a", "b"]\n')
        # A limit for files stands for a full disk.
        limit = lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (1_000_000, 1_000_000))
        ran = subprocess.run([self.dev, "all"], capture_output=True, env=self.environment, preexec_fn=limit, timeout=30)
        self.assertEqual(ran.returncode, 1)
        self.assertIn(len(ran.stdout), range(900_000, 1_000_001))
        self.assertIn(b"dev: a: the end of its output is missing", ran.stderr)
        self.assertIn(b"dev: a: failed with status 1\ndev: b: passed\n", ran.stderr)
        with open("/dev/full", "w") as full:
            ran = subprocess.run([self.dev, "all"], stdout=full, stderr=subprocess.PIPE, env=self.environment, timeout=30)
        self.assertEqual(ran.returncode, 1)
        self.assertIn(b"dev: a: cannot print its output", ran.stderr)

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-STREAMS
    def test_lost_errors_do_not_take_the_output_along(self):
        self.prepare('format = 1\n[task.a]\nrun = "sh -c \'echo payload; echo warning >&2\'"\n[task.b]\nrun = "true"\n[task.all]\nneeds = ["a", "b"]\n')
        with open("/dev/full", "w") as full:
            ran = subprocess.run([self.dev, "all"], stdout=subprocess.PIPE, stderr=full, env=self.environment, timeout=30)
        self.assertEqual((ran.returncode, ran.stdout), (1, b"payload\n"))

    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-GROUP-FAILURE
    def test_signal_to_the_process_in_the_status_stops_what_needs_the_step(self):
        self.prepare("""format = 1
[task.build]
run = "sh handle"
[task.next]
run = "touch continued"
needs = ["build"]
""")
        pathlib.Path("handle").write_text("trap 'exit 0' TERM; echo build >>started; while :; do sleep .05; done")
        call = self.begin("next")
        self.until_started("build")
        shown = json.loads(subprocess.run([self.dev, "status", "--json"], env=self.environment, capture_output=True, check=True).stdout)
        os.kill(shown["running"][0]["pid"], signal.SIGTERM)
        said = self.said(call, 1)
        self.assertEqual(said[-2:], ["dev: build: failed with status 143", "dev: next: skipped"])
        self.assertFalse(os.path.exists("continued"))

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-GROUP-FAILURE
    def test_killed_step_does_not_keep_the_call(self):
        self.prepare("""format = 1
[task.build]
run = "sh leave"
[task.next]
run = "touch continued"
needs = ["build"]
[task.other]
run = "sh hold other"
[task.all]
needs = ["build", "next", "other"]
""")
        # Both the command and what it left running hold the output until the end of the test.
        pathlib.Path("leave").write_text("setsid sh -c 'until [ -e stop ] || [ ! -e dev.toml ]; do sleep .02; done' & echo text; echo build >>started; until [ -e stop ] || [ ! -e dev.toml ]; do sleep .02; done")
        self.addCleanup(lambda: pathlib.Path(self.root, "stop").touch())
        self.end("other")
        with open("shown", "w") as file:
            call = self.begin("all", stdout=file)
        self.until_started("build")
        shown = json.loads(subprocess.run([self.dev, "status", "--json"], env=self.environment, capture_output=True, check=True).stdout)
        os.kill(shown["running"][0]["pid"], signal.SIGKILL)
        self.assertEqual(call.wait(10), 1)
        shown = pathlib.Path("shown").read_text()
        self.assertIn("text\n", shown)
        self.assertTrue(shown.endswith("dev: build: failed with status 137\ndev: next: skipped\ndev: other: passed\n"), shown)

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-SIGNALS
    def test_unread_output_does_not_take_the_results_along(self):
        self.prepare('format = 1\n[task.a]\nrun = "head -c 1000000 /dev/zero"\nweight = "light"\n[task.b]\nrun = "sh hold b"\nweight = "light"\n[task.all]\nneeds = ["a", "b"]\n')
        errors = pathlib.Path("errors")
        with errors.open("w") as file:
            call = self.begin("all", stderr=file)
        self.until_started("b")
        self.until_full(call.stdout)
        call.send_signal(signal.SIGTERM)
        self.assertEqual(call.wait(20), 143)
        self.assertIn("dev: b: failed with status 143\n", errors.read_text())
        self.assertIn("dev: a: some of its output is missing, because it was not read in time\n", errors.read_text())

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-STREAMS
    def test_outputs_to_the_same_file_keep_everything(self):
        self.prepare("""format = 1
[task.a]
run = "sh -c 'echo one; echo two >&2; echo three'"
[task.b]
run = "echo four"
needs = ["a"]
""")
        expected = "dev: a: started\ndev: a: output:\none\ntwo\nthree\ndev: b: started\ndev: b: output:\nfour\ndev: a: passed\ndev: b: passed\n"
        for redirection in (">log 2>&1", ">log 2>log", ">>log 2>>log"):
            with self.subTest(redirection):
                pathlib.Path("log").unlink(missing_ok=True)
                ran = subprocess.run(["sh", "-c", f'"$0" b {redirection}', self.dev], env=self.environment, timeout=30)
                self.assertEqual((ran.returncode, scoped(pathlib.Path("log").read_text())), (0, expected))

    # @mara verifies REQ-PARALLEL-STEPS
    def test_outputs_to_the_same_terminal_keep_their_order(self):
        self.prepare("""format = 1
[task.a]
run = "sh -c 'echo one; echo two >&2; echo three'"
[task.b]
run = "true"
needs = ["a"]
""")
        # `/dev/tty` is a file of its own that leads to the same terminal.
        for redirection in ("", "2>/dev/tty", ">/dev/tty"):
            with self.subTest(redirection):
                shown = self.terminal(["sh", "-c", f'"$DEV" b {redirection}; sleep .1'], b"")[1]
                self.assertIn(b"one\r\ntwo\r\nthree\r\n", shown)

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-STREAMS
    def test_both_sides_of_a_terminal_are_two_places(self):
        self.prepare("""format = 1
[task.a]
run = "sh -c 'echo payload; echo warning >&2'"
[task.b]
run = "true"
needs = ["a"]
""")
        ends = [*os.openpty(), *os.openpty()]
        for end in ends:
            self.addCleanup(os.close, end)
        master, slave, other, other_slave = ends
        tty.setraw(slave)
        tty.setraw(other_slave)
        # What a program writes to the master arrives at the slave as input, and the other way round.
        for err, shown in ((slave, master), (other, other_slave)):
            with self.subTest(shown):
                subprocess.run([self.dev, "b"], stdout=master, stderr=err, env=self.environment, check=True, timeout=30)
                self.assertEqual(os.read(slave, 9999) if select.select([slave], [], [], 5)[0] else b"", b"payload\n")
                self.assertIn(b"warning\n", os.read(shown, 9999))

    # @mara verifies ADR-ONE-PRINTER
    # @mara verifies ADR-STEP-PROCESS
    def test_quiet_steps_cost_nothing(self):
        self.prepare('format = 1\n[task.a]\nrun = "sh leave"\n[task.b]\nrun = "sh hold b"\nneeds = ["a"]\n')
        pathlib.Path("leave").write_text("sh -c 'until [ -e stop ] || [ ! -e dev.toml ]; do sleep .02; done' & echo a >>started")
        self.addCleanup(lambda: pathlib.Path(self.root, "stop").touch())
        call = self.begin("b")
        self.until_started("a", "b")
        # `dev` itself, which also reads what `a` left running, and the worker of `b`.
        helpers = [pid for pid in map(int, filter(str.isdecimal, os.listdir("/proc"))) if self.is_helper(pid)]
        self.assertEqual(len(helpers), 2)
        # Every process that wrote a line is gone, also from the list of the system.
        children = [child for pid in helpers for child in map(int, pathlib.Path(f"/proc/{pid}/task/{pid}/children").read_text().split())]
        self.assertEqual([child for child in children if not alive(child)], [])
        before = [self.wakeups(pid) for pid in helpers]
        time.sleep(1)
        for pid, count in zip(helpers, before):
            self.assertLess(self.wakeups(pid) - count, 10, pathlib.Path(f"/proc/{pid}/stat").read_text())
        self.end("b")
        self.said(call)

    # @mara verifies REQ-LONG-RUNNING
    # @mara verifies REQ-STREAMS
    def test_server_and_steps_share_a_file(self):
        self.prepare("""format = 1
[task.build]
run = "echo a warning that must stay in the log"
[task.serve]
run = "sh -c 'seq 1 60; echo error >&2; echo last'"
weight = "long_running"
needs = ["build"]
""")
        lines = "".join(f"{number}\n" for number in range(1, 61))
        expected = f"a warning that must stay in the log\ndev: serve: started\n{lines}error\nlast\ndev: build: passed\ndev: serve: passed\n"
        for redirection in (">log 2>&1", ">log 2>log"):
            with self.subTest(redirection):
                ran = subprocess.run(["sh", "-c", f'"$0" serve {redirection}', self.dev], env=self.environment, timeout=30)
                self.assertEqual(ran.returncode, 0)
                self.assertTrue(scoped(pathlib.Path("log").read_text()).endswith(expected), pathlib.Path("log").read_text())

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-STREAMS
    def test_input_is_empty_except_for_a_server(self):
        self.prepare("""format = 1
[task.a]
run = "cat"
weight = "light"
[task.serve]
run = "sh -c 'echo ready; read x; echo got $x'"
weight = "long_running"
needs = ["a"]
""")
        # The server writes at once: the answer comes only after its first line.
        call = subprocess.Popen([self.dev, "serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=self.environment, text=True)
        self.addCleanup(call.communicate)
        self.addCleanup(call.kill)
        self.assertEqual(call.stdout.readline(), "ready\n")
        call.stdin.write("answer\n")
        call.stdin.flush()
        self.assertEqual(call.stdout.readline(), "got answer\n")
        self.assertEqual(call.wait(10), 0)

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-GROUP-FAILURE
    def test_failure_stops_no_other_step(self):
        text = '[task.bad]\nrun = "sh hold bad 4"\nweight = "shared"\n[task.after]\nrun = "sh hold after"\nneeds = ["bad"]\n'
        self.prepare(group({"a": "light", "b": "light"}, needs=["bad", "after"], text=text))
        call = self.begin("all")
        self.until_started("a", "b", "bad")
        self.end("bad")
        self.until(lambda: self.names("ended") == ["bad"], "bad ends")
        time.sleep(0.3)
        self.assertIsNone(call.poll())
        self.end("a", "b")
        said = self.said(call, 1)
        self.assertIn("output of bad", said)
        self.assertEqual(said[-4:], ["dev: a: passed", "dev: b: passed", "dev: bad: failed with status 4", "dev: after: skipped"])

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-SIGNALS
    def test_signal_reaches_every_step_once(self):
        tasks = "".join(f'[task.{name}]\nrun = "{shlex.quote(sys.executable)} count {name}"\nweight = "{weight}"\n' for name, weight in (("a", "light"), ("b", "light"), ("c", "shared")))
        for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            with self.subTest(number.name):
                self.prepare(f'format = 1\n{tasks}[task.last]\nrun = "sh hold last"\n[task.all]\nneeds = ["a", "b", "c", "last"]\n')
                call = self.begin("all")
                self.until_started("a", "b", "c")
                call.send_signal(number)
                # Ctrl-C ends `dev` itself, so that a calling script stops too.
                said = self.said(call, -number if number == signal.SIGINT else 128 + number)
                for name in ("a", "b", "c"):
                    self.assertIn(f"{name} [({int(number)}, 1)]", said)
                # Every step that ran handled the signal, but one never started.
                self.assertEqual(said[-1], "dev: last: skipped")
                self.assertEqual(sorted(self.names("started")), ["a", "b", "c"])

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-STOP-GROUP
    # @mara verifies ADR-STEP-PROCESS
    def test_signal_leaves_nothing_of_the_running_steps(self):
        self.prepare("""format = 1
[task.daemon]
run = "sh -c 'sleep 60 >/dev/null 2>&1 & echo $! >>pids'"
weight = "light"
[task.a]
run = "sh wait"
weight = "light"
needs = ["daemon"]
[task.b]
run = "sh wait"
weight = "light"
needs = ["daemon"]
[task.stubborn]
run = "sh -c 'trap : TERM; echo stubborn text; echo $$ >>pids; while :; do sleep .1; done'"
weight = "shared"
needs = ["daemon"]
[task.all]
needs = ["a", "b", "stubborn"]
""")
        # The second one lost its parent, so only the system knows to which step it belongs.
        pathlib.Path("wait").write_text("sleep 60 & echo $! >>pids; sh -c 'sleep 60 & echo $! >>pids'; echo $$ >>pids; echo text; wait")
        call = self.begin("all")
        self.until(lambda: len(self.names("pids")) == 8, "all run")
        started = [int(pid) for pid in self.names("pids")]
        self.addCleanup(lambda: [os.kill(pid, signal.SIGKILL) for pid in started if alive(pid)])
        since = time.monotonic()
        call.send_signal(signal.SIGTERM)
        said = self.said(call, 143)
        self.assertGreater(time.monotonic() - since, 9)
        self.assertLess(time.monotonic() - since, 15)
        self.assertEqual([pid for pid in started if alive(pid)], started[:1])
        self.assertEqual((said.count("text"), said.count("stubborn text")), (2, 1))
        self.assertEqual(said[-1], "dev: stubborn: failed with status 137")

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-EXIT-STATUS
    def test_ctrl_c_arrives_once_and_stops_the_calling_script(self):
        self.prepare("format = 1\n" + "".join(f'[task.{name}]\nrun = "{shlex.quote(sys.executable)} count {name}"\nweight = "light"\n' for name in "ab") + '[task.all]\nneeds = ["a", "b"]\n')
        ready = lambda: len(self.names("started")) == 2
        # The delay keeps a forwarded copy apart from the signal of the terminal.
        status, shown = self.terminal([self.dev, "all"], b"\x03", ready=ready, delay=0.1)
        # Both handle it and succeed, but the user cancelled the call.
        self.assertEqual(status, -signal.SIGINT)
        for name in (b"a", b"b"):
            self.assertIn(name + b" [(2, 1)]", shown)
        # Bash can miss Ctrl-C at the end of a short command, also without `dev`. So each step is one long command.
        waits = "".join(f"[task.{name}]\nrun = \"sh -c 'echo {name} >>started; exec sleep 20'\"\nweight = \"light\"\n" for name in "ab")
        self.prepare(f'format = 1\n{waits}[task.all]\nneeds = ["a", "b"]\n', None)
        shown = self.terminal(["bash", "-c", '"$DEV" all; echo CONTINUED'], b"\x03", ready=ready)[1]
        self.assertIn(b"dev: b: failed with status 130", shown)
        self.assertNotIn(b"CONTINUED", shown)

    # @mara verifies REQ-SIGNALS
    def test_ctrl_z_suspends_every_step_and_fg_resumes(self):
        self.prepare(group({"a": "light", "b": "light"}), None)
        script = '"$DEV" all; echo stopped $?; touch end-a end-b; sleep .3; cat ended; fg; echo fg $?'
        shown = self.terminal(["bash", "--norc", "-ic", script], b"\x1a", ready=lambda: len(self.names("started")) == 2)[1]
        self.assertIn(b"stopped 148", shown)
        self.assertIn(b"cat: ended: No such file", shown)
        self.assertIn(b"fg 0", shown)

    # @mara verifies REQ-SIGNALS
    def test_step_that_suspends_itself_returns_the_terminal(self):
        self.prepare('format = 1\n[task.a]\nrun = "sh -c \'kill -STOP $$; echo resumed\'"\nweight = "light"\n[task.b]\nrun = "true"\nweight = "light"\n[task.all]\nneeds = ["a", "b"]\n', None)
        shown = self.terminal(["bash", "--norc", "-ic", '"$DEV" all; echo stopped $?; fg; echo fg $?'], b"")[1]
        for text in (b"stopped 147", b"resumed", b"fg 0"):
            self.assertIn(text, shown)

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-SLOT-RELEASE
    def test_killed_dev_frees_the_slots_of_every_step(self):
        self.prepare(group({"a": "shared", "b": "shared", "c": "shared"}, text='[task.other]\nrun = "sh hold other"\nweight = "exclusive"\n'), "slots = 2\n")
        call = self.begin("all")
        self.until_started("a", "b")
        call.kill()
        self.begin("other")
        self.until_started("a", "b", "other")

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-STOP-GROUP
    # @mara verifies ADR-ONE-PRINTER
    def test_process_left_behind_can_write_on(self):
        self.prepare('format = 1\n[task.a]\nrun = "sh leave"\nweight = "light"\n[task.b]\nrun = "true"\nweight = "light"\n[task.all]\nneeds = ["a", "b"]\n')
        # It writes more than a pipe holds after `dev` has ended.
        pathlib.Path("leave").write_text("(until [ -e go ] || [ ! -e dev.toml ]; do sleep .02; done; head -c 300000 /dev/zero && echo wrote >>ended; until [ -e stop ] || [ ! -e dev.toml ]; do sleep .02; done) & echo first")
        self.addCleanup(lambda: pathlib.Path(self.root, "stop").touch())
        call = self.begin("all")
        # Nothing keeps the output of `dev` open, so its caller goes on.
        self.assertIn("first", self.said(call))
        self.assertEqual(self.names("ended"), [])
        pathlib.Path("go").touch()
        self.until(lambda: self.names("ended") == ["wrote"], "the process writes on")

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-TASK-SLOTS
    def test_reader_that_waits_for_a_slot_gets_the_output(self):
        # The output of `a` fills the pipe, and its reader starts only when `b` gives its slot back.
        text = '[task.other]\nrun = "sh hold other"\n[task.a]\nrun = "sh -c \'until [ -e go ] || [ ! -e dev.toml ]; do sleep .02; done; head -c 1000000 /dev/zero; echo a >>ended\'"\nweight = "light"\n'
        self.prepare(group({"b": "shared"}, needs=["a"], text=text), "slots = 1\nwait_shared_secs = 60\n")
        other = self.begin("other")
        self.until_started("other")
        call = self.begin("all")
        self.until(lambda: len(list(self.slots.glob("[0-9]*"))) == 2, "b waits")
        pathlib.Path("go").touch()
        self.until(lambda: "a" in self.names("ended"), "a ends")
        reader = subprocess.Popen([self.dev, "exec", "wc", "-c"], stdin=call.stdout, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=self.environment, start_new_session=True, text=True)
        self.addCleanup(reader.communicate)
        self.addCleanup(self.stop, reader.pid)
        self.until(lambda: len(list(self.slots.glob("[0-9]*"))) == 3, "the reader waits")
        self.end("other", "b")
        self.assertGreater(int(reader.communicate(timeout=20)[0]), 1_000_000)
        self.assertEqual(call.wait(10), 0)

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-STOP-GROUP
    # @mara verifies ADR-STEP-PROCESS
    def test_blocked_output_ends_after_a_signal_and_spares_a_daemon(self):
        self.prepare("""format = 1
[task.daemon]
run = "sh -c 'sleep 60 </dev/null >/dev/null 2>&1 & echo $! >>pids'"
weight = "light"
[task.b]
run = "sh -c 'head -c 1000000 /dev/zero; echo $$ >>pids; exec sleep 60'"
weight = "light"
needs = ["daemon"]
""")
        # Nobody reads what `dev` prints.
        call = self.begin("b")
        self.until(lambda: len(self.names("pids")) == 2, "both run")
        daemon, step = (int(pid) for pid in self.names("pids"))
        self.addCleanup(lambda: alive(daemon) and os.kill(daemon, signal.SIGKILL))
        call.send_signal(signal.SIGTERM)
        self.assertEqual(call.wait(20), 143)
        self.assertEqual((alive(daemon), alive(step)), (True, False))

    # @mara verifies REQ-PARALLEL-STEPS
    def test_slow_reader_does_not_delay_independent_steps(self):
        large = '[task.a]\nrun = "sh -c \'echo a >>started; head -c 1000000 /dev/zero\'"\n'
        self.prepare(group({"b": "shared", "c": "exclusive"}, needs=["a"], text=large).replace('["b", "c", "a"]', '["a", "b", "c"]'), None)
        self.end("b", "c")
        call = subprocess.Popen([self.dev, "all"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=self.environment, start_new_session=True)
        self.addCleanup(call.communicate)
        self.addCleanup(self.stop, call.pid)
        # Nobody has read anything yet.
        self.until(lambda: self.names("ended") == ["b", "c"], "b and c run")
        self.assertIn(b"dev: c: passed\n", call.communicate(timeout=10)[0])
        self.assertEqual(call.returncode, 0)

    # @mara verifies REQ-PARALLEL-STEPS
    def test_silent_step_does_not_wait_for_the_reader_of_another(self):
        silent = '[task.b]\nrun = "sh -c \'until [ -e end-b ] || [ ! -e dev.toml ]; do sleep .02; done\'"\nweight = "light"\n[task.c]\nrun = "sh hold c"\nweight = "light"\nneeds = ["b"]\n'
        large = '[task.a]\nrun = "sh -c \'until [ -e end-a ] || [ ! -e dev.toml ]; do sleep .02; done; head -c 1000000 /dev/zero; echo a >>ended\'"\nweight = "light"\n'
        self.prepare(f'format = 1\n{large}{silent}[task.all]\nneeds = ["a", "b", "c"]\n')
        errors = pathlib.Path("errors")
        with errors.open("w") as file:
            call = self.begin("all", stderr=file)
        self.until(lambda: errors.read_text().count(": started") == 2, "a and b start")
        self.end("a")
        # Nobody reads the output of `a`, which fills the pipe.
        self.until(lambda: "output:" in errors.read_text() or self.names("ended") == ["a"], "a ends")
        self.until_full(call.stdout)
        self.end("b", "c")
        self.until(lambda: self.names("ended") == ["a", "c"], "c runs")
        self.assertEqual(len(call.communicate(timeout=10)[0]), 1_000_000 + len("output of c\n"))
        self.assertEqual(call.returncode, 0)

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-STOP-GROUP
    def test_blocked_output_spares_what_the_step_left_running(self):
        leave = "import os, time\nif os.fork(): os.write(1, bytes(1000000)); os._exit(0)\nwhile os.path.exists('dev.toml') and not os.path.exists('go'): time.sleep(.02)\nos.write(1, b'daemon'); open('ended', 'w').write('wrote')"
        self.prepare('format = 1\n[task.a]\nrun = "python3 leave"\nweight = "light"\n[task.b]\nrun = "sh hold b"\nweight = "light"\n[task.all]\nneeds = ["a", "b"]\n')
        pathlib.Path("leave").write_text(leave)
        self.addCleanup(lambda: pathlib.Path(self.root, "go").touch())
        call = self.begin("all")
        self.until_started("b")
        self.until_full(call.stdout)
        call.send_signal(signal.SIGTERM)
        self.assertEqual(call.wait(20), 143)
        pathlib.Path("go").touch()
        self.until(lambda: self.names("ended") == ["wrote"], "the process writes on")

    # @mara verifies REQ-LONG-RUNNING
    # @mara verifies REQ-SIGNALS
    def test_unread_output_of_a_server_does_not_keep_dev_after_a_signal(self):
        # The last signal does not take back that the first one was SIGTERM.
        for numbers in ([signal.SIGTERM], [signal.SIGTERM, signal.SIGHUP]):
            with self.subTest(numbers):
                self.prepare("""format = 1
[task.a]
run = "true"
[task.server]
run = "python3 serve"
weight = "long_running"
needs = ["a"]
""")
                pathlib.Path("serve").write_text(f"""import os, signal
missing = {{int(number) for number in {[int(number) for number in numbers]}}}
def note(number, frame):
    missing.discard(number); open("ended", "a").write(f"{{number}}\\n")
    if not missing: os._exit(4)
for number in list(missing): signal.signal(number, note)
os.write(1, bytes(1000000))
while True: signal.pause()""")
                call = self.begin("server")
                self.until_full(call.stdout)
                for number in numbers:
                    call.send_signal(number)
                    self.until(lambda: str(int(number)) in self.names("ended"), "the server gets it")
                self.assertEqual(call.wait(20), 4)

    # @mara verifies REQ-LONG-RUNNING
    # @mara verifies REQ-SIGNALS
    def test_signal_while_dev_announces_a_server(self):
        # The line with this name does not fit into the pipe behind another one, and nobody reads.
        name = "s" * 4050
        self.prepare(f"""format = 1
[task.x.variant.bad]
run = "sh -c 'echo bad >>ended; exit 4'"
[task.x.variant.{name}]
run = "touch ready"
weight = "long_running"
""")
        call = self.begin("x", "--variant", f"bad,{name}", pipesize=4096)
        self.until(lambda: self.names("ended") == ["bad"], "bad ends")
        time.sleep(0.5)
        call.send_signal(signal.SIGTERM)
        self.assertEqual(call.wait(20), 143)
        self.assertFalse(os.path.exists("ready"))

    # @mara verifies REQ-LONG-RUNNING
    def test_lines_that_fit_into_the_pipe_need_no_reader(self):
        self.prepare('format = 1\n[task.a]\nrun = "true"\n[task.b]\nrun = "touch ready"\nweight = "long_running"\nneeds = ["a"]\n')
        call = self.begin("b", pipesize=4096)
        self.assertEqual(call.wait(10), 0)
        self.assertTrue(os.path.exists("ready"))

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-SLOT-RELEASE
    def test_unread_line_of_dev_does_not_stop_a_step(self):
        name = "a" * 4096
        run = "sh -c 'echo a >>started; head -c 1000000 /dev/zero; echo a >>ended'"
        self.prepare(f'format = 1\n[task.{name}]\nrun = "{run}"\n[task.b]\nrun = "sh hold b"\n[task.all]\nneeds = ["{name}", "b"]\n')
        self.end("b")
        call = self.begin("all", pipesize=4096)
        # The line about the start of the first step does not fit, and its slot is the only one.
        self.until(lambda: self.names("ended") == ["a", "b"], "both run")
        self.assertIn("dev: b: passed", call.communicate(timeout=10)[0])
        self.assertEqual(call.returncode, 0)

    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-GROUP-FAILURE
    def test_signal_does_not_count_for_a_step_that_already_failed(self):
        large = '[task.a]\nrun = "sh -c \'head -c 1000000 /dev/zero; exit 4\'"\n'
        self.prepare(group({"b": "shared"}, needs=["a"], text=large).replace('["b", "a"]', '["a", "b"]'), None)
        call = subprocess.Popen([self.dev, "all"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=self.environment, start_new_session=True)
        self.addCleanup(call.communicate)
        self.addCleanup(self.stop, call.pid)
        # The output of `a` still waits for a reader then.
        self.until_started("b")
        call.send_signal(signal.SIGTERM)
        self.assertIn(b"dev: a: failed with status 4\n", call.communicate(timeout=10)[0])
        self.assertEqual(call.returncode, 143)

    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-PARALLEL-STEPS
    def test_ctrl_c_cancels_a_call_that_only_prints(self):
        self.prepare("""format = 1
[task.a]
run = "sh -c 'seq 100000; echo a >>ended'"
[task.b]
run = "sh -c 'echo b >>ended'"
needs = []
[task.all]
needs = ["b", "a"]
""")
        pid, terminal = self.script('"$DEV" all && echo CONTINUED; echo AFTER')
        self.until(lambda: sorted(self.names("ended")) == ["a", "b"], "both end")
        # Nobody has read anything, so the output of `a` waits.
        time.sleep(0.5)
        os.write(terminal, b"\x03")
        time.sleep(0.1)
        self.assert_interrupted(pid, terminal)

    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-PARALLEL-STEPS
    def test_ctrl_c_just_after_the_end_of_a_command_cancels_the_call(self):
        for status in (0, 4):
            with self.subTest(status):
                self.prepare(f'format = 1\n[task.a]\nrun = "true"\n[task.b]\nrun = "sh last"\nneeds = ["a"]\n')
                pathlib.Path("last").write_text(f"echo $$ $PPID >>started; until [ -e go ] || [ ! -e dev.toml ]; do sleep .02; done; exit {status}")
                pid, terminal = self.script('"$DEV" b && echo CONTINUED; echo AFTER')
                self.until(lambda: len(self.names("started")) == 2, "b runs")
                command, worker = map(int, self.names("started"))
                # This stands for a worker that gets no CPU time for a moment.
                os.kill(worker, signal.SIGSTOP)
                pathlib.Path("go").touch()
                self.until(lambda: not alive(command), "the command ends")
                os.write(terminal, b"\x03")
                time.sleep(0.2)
                os.kill(worker, signal.SIGCONT)
                self.assert_interrupted(pid, terminal)

    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-LONG-RUNNING
    def test_ctrl_c_during_the_cleanup_cancels_the_call(self):
        steps = '[task.a]\nrun = "true"\n[task.b]\nrun = "python3 linger"\nneeds = ["a"]\n'
        cases = {
            "steps": (f"format = 1\n{steps}", "b", signal.SIGINT),
            "server": (f'format = 1\n{steps}weight = "long_running"\n', "b", signal.SIGTERM),
            # A single command that `dev` runs for itself.
            "version": ('format = 1\n[release]\ntag = "v{version}"\nread_version = "python3 linger"\nset_version = "true {version}"\npublish = "true"\n', "release plan", signal.SIGINT),
        }
        for name, (tasks, words, first) in cases.items():
            with self.subTest(name):
                self.prepare(tasks)
                pathlib.Path("linger").write_text(LINGER)
                if name == "version":
                    os.rmdir(".git")
                    git("init", "-q")
                    commit("feat: start")
                pid, terminal = self.script(f'"$DEV" {words} && echo CONTINUED; echo AFTER')
                self.until(lambda: self.names("started"), "the command runs")
                if first == signal.SIGINT:
                    os.write(terminal, b"\x03")
                else:
                    os.kill(int(self.names("started")[0]), first)
                self.until(lambda: self.names("asked"), "the cleanup runs")
                os.write(terminal, b"\x03")
                self.assert_interrupted(pid, terminal)

    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-PARALLEL-STEPS
    def test_second_ctrl_c_counts_whatever_dev_learns_first(self):
        self.prepare('format = 1\n[task.a]\nrun = "true"\n[task.b]\nrun = "python3 linger"\nneeds = ["a"]\n')
        pathlib.Path("linger").write_text(LINGER)
        pid, terminal = self.script('"$DEV" b && echo CONTINUED; echo AFTER')
        self.until(lambda: self.names("started"), "the command runs")
        worker = int(self.names("started")[0])
        call = int(pathlib.Path(f"/proc/{worker}/stat").read_text().rsplit(")", 1)[1].split()[1])
        os.write(terminal, b"\x03")
        self.until(lambda: self.names("asked"), "the cleanup runs")
        # This stands for a `dev` that gets no CPU time until the step has ended.
        os.kill(call, signal.SIGSTOP)
        self.until(lambda: not alive(worker), "the step ends")
        os.write(terminal, b"\x03")
        time.sleep(0.2)
        os.kill(call, signal.SIGCONT)
        self.assert_interrupted(pid, terminal)

    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-WAIT-SIGNALS
    def test_blocked_signal_changes_no_result(self):
        steps = '[task.a]\nrun = "true"\n[task.b]\nrun = "python3 linger"\nneeds = ["a"]\n'
        # The second signal of each case is blocked, and comes during the cleanup.
        for weight, first, status in (("shared", signal.SIGTERM, 143), ("long_running", signal.SIGTERM, 0)):
            with self.subTest(weight):
                self.prepare(f'format = 1\n{steps}weight = "{weight}"\n')
                pathlib.Path("linger").write_text(LINGER)
                call = self.begin("b", preexec_fn=lambda: signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGHUP]))
                self.until(lambda: self.names("started"), "the command runs")
                call.send_signal(first)
                self.until(lambda: self.names("asked"), "the cleanup runs")
                call.send_signal(signal.SIGHUP)
                self.assertIn("dev: b: passed", self.said(call, status))
        # It does not hide a later Ctrl-C either.
        self.prepare(f'format = 1\n{steps}weight = "long_running"\n')
        pathlib.Path("linger").write_text(LINGER)
        call = self.begin("b", preexec_fn=lambda: signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGQUIT]))
        self.until(lambda: self.names("started"), "the server runs")
        pathlib.Path("finish").touch()
        self.until(lambda: self.names("asked"), "the cleanup runs")
        call.send_signal(signal.SIGINT)
        call.send_signal(signal.SIGQUIT)
        self.said(call, -signal.SIGINT)
        # What needs a running step still starts after it.
        self.prepare('format = 1\n[task.a]\nrun = "python3 wait"\n[task.b]\nrun = "true"\nneeds = ["a"]\n')
        # Some shells let blocked signals through again, but Python does not.
        pathlib.Path("wait").write_text("import os, time\nopen('started', 'w').write('a')\nwhile os.path.exists('dev.toml') and not os.path.exists('end-a'): time.sleep(.02)")
        call = self.begin("b", preexec_fn=lambda: signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM]))
        self.until_started("a")
        call.send_signal(signal.SIGTERM)
        time.sleep(0.2)
        self.end("a")
        self.assertEqual(self.said(call)[-2:], ["dev: a: passed", "dev: b: passed"])
        # The same if `dev` only prints.
        self.prepare("""format = 1
[task.a]
run = "sh -c 'head -c 1000000 /dev/zero; echo a >>ended'"
[task.b]
run = "true"
needs = ["a"]
""")
        call = self.begin("b", preexec_fn=lambda: signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM]))
        self.until(lambda: self.names("ended") == ["a"], "a ends")
        self.until_full(call.stdout)
        call.send_signal(signal.SIGTERM)
        time.sleep(0.2)
        self.assertEqual(self.said(call)[-2:], ["dev: a: passed", "dev: b: passed"])

    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-WAIT-SIGNALS
    def test_blocked_signal_just_after_the_end_of_a_command_cancels_nothing(self):
        self.prepare('format = 1\n[task.a]\nrun = "true"\n[task.b]\nrun = "sh last"\nneeds = ["a"]\n')
        pathlib.Path("last").write_text("echo $$ $PPID >>started; until [ -e go ] || [ ! -e dev.toml ]; do sleep .02; done")
        call = self.begin("b", preexec_fn=lambda: signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM]))
        self.until(lambda: len(self.names("started")) == 2, "b runs")
        command, worker = map(int, self.names("started"))
        os.kill(worker, signal.SIGSTOP)
        pathlib.Path("go").touch()
        self.until(lambda: not alive(command), "the command ends")
        call.send_signal(signal.SIGTERM)
        time.sleep(0.2)
        os.kill(worker, signal.SIGCONT)
        self.assertIn("dev: b: passed", self.said(call))

    # @mara verifies REQ-PARALLEL-STEPS
    def test_more_steps_than_open_files(self):
        # The output does not fit into any pipe, so `dev` must read it while `a` runs.
        groups = "".join(f"[task.g{i}]\nneeds = [\"a\"]\n" for i in range(80))
        needs = json.dumps([*(f"g{i}" for i in range(80)), "a", "b"])
        self.prepare(f'format = 1\n[task.a]\nrun = "head -c 3000000 /dev/zero"\n[task.b]\nrun = "true"\n{groups}[task.all]\nneeds = {needs}\n')
        limit = lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
        ran = subprocess.run([self.dev, "all"], capture_output=True, env=self.environment, preexec_fn=limit, timeout=20)
        self.assertEqual((ran.returncode, len(ran.stdout)), (0, 3_000_000), ran.stderr)

    # @mara verifies REQ-LONG-RUNNING
    # @mara verifies REQ-SIGNALS
    def test_signal_ends_dev_when_nobody_reads_why_a_server_cannot_start(self):
        self.prepare("""format = 1
[task.a]
run = "true"
[task.server]
run = ["python3 fill", "missing-program"]
weight = "long_running"
needs = ["a"]
""")
        # The first command leaves no room in the pipe for the message.
        pathlib.Path("fill").write_text("""import array, fcntl, os, termios
count = array.array("i", [0])
while count[0] < 4090:
    os.write(2, b"x")
    fcntl.ioctl(2, termios.FIONREAD, count)
open("ended", "w").write("x")""")
        call = self.begin("server", pipesize=4096)
        self.until(lambda: self.names("ended") == ["x"], "the first command ends")
        self.until_full(call.stdout)
        call.send_signal(signal.SIGTERM)
        self.assertEqual(call.wait(15), 143)
        self.prepare('format = 1\n[task.a]\nrun = "true"\n[task.server]\nrun = "missing-program"\nweight = "long_running"\nneeds = ["a"]\n')
        self.assertIn("dev: cannot find the program missing-program", self.said(self.begin("server"), 1))

    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-PARALLEL-STEPS
    def test_signal_while_dev_only_prints_fails_the_call(self):
        for number in (signal.SIGTERM, signal.SIGHUP):
            with self.subTest(number):
                self.prepare('format = 1\n[task.a]\nrun = "sh -c \'head -c 1000000 /dev/zero; echo a >>ended\'"\n[task.b]\nrun = "true"\n[task.all]\nneeds = ["b", "a"]\n')
                pathlib.Path("ended").unlink(missing_ok=True)
                call = self.begin("all")
                self.until(lambda: self.names("ended") == ["a"], "a ends")
                self.until_full(call.stdout)
                call.send_signal(number)
                time.sleep(0.2)
                self.assertIn("dev: a: passed", self.said(call, 128 + number))

    # @mara verifies REQ-STOP-GROUP
    # @mara verifies REQ-PARALLEL-STEPS
    def test_no_process_left_to_print(self):
        self.prepare(group({"a": "light", "b": "light"}))
        call = self.begin("all")
        self.until_started("a", "b")
        # `dev` alone can start no process any more, as on a machine that is full of them.
        resource.prlimit(call.pid, resource.RLIMIT_NPROC, (0, 0))
        call.send_signal(signal.SIGTERM)
        self.assertEqual(call.wait(20), 143)

    # @mara verifies REQ-PARALLEL-STEPS
    def test_reason_for_missing_output_after_a_signal(self):
        self.prepare(group({"a": "light", "b": "light"}))
        pathlib.Path("hold").write_text("trap 'echo bye; exit 0' TERM; echo $1 >>started; while [ -e dev.toml ]; do sleep .05; done")
        call = self.begin("all")
        self.until_started("a", "b")
        hard = resource.prlimit(call.pid, resource.RLIMIT_NPROC)[1]
        resource.prlimit(call.pid, resource.RLIMIT_NPROC, (0, hard))
        call.send_signal(signal.SIGTERM)
        self.until_given_up(call)
        resource.prlimit(call.pid, resource.RLIMIT_NPROC, (hard, hard))
        self.assertIn("dev: a: some of its output is missing, because no process could start to print it", self.said(call, 1))

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies ADR-ONE-PRINTER
    def test_dev_goes_on_when_nothing_can_print(self):
        self.prepare(group({"a": "shared", "b": "shared"}))
        call = self.begin("all")
        self.until_started("a")
        hard = resource.prlimit(call.pid, resource.RLIMIT_NPROC)[1]
        resource.prlimit(call.pid, resource.RLIMIT_NPROC, (0, hard))
        self.end("a")
        # `dev` tries to print for 10 seconds, and then the user learns why something is missing.
        self.until_given_up(call)
        resource.prlimit(call.pid, resource.RLIMIT_NPROC, (hard, hard))
        said = self.said(call, 1)
        self.assertIn("dev: a: some of its output is missing, because no process could start to print it", said)
        self.assertIn("dev: a: failed with status 1", said)

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies ADR-ONE-PRINTER
    def test_dev_says_when_nothing_can_read_on(self):
        self.prepare('format = 1\n[task.a]\nrun = "sh leave"\n[task.b]\nrun = "sh silent"\nneeds = ["a"]\n')
        pathlib.Path("leave").write_text("sh -c 'until [ -e stop ] || [ ! -e dev.toml ]; do sleep .02; done' & echo a >>started")
        # With output of its own, `b` would only end when a process can print it.
        pathlib.Path("silent").write_text("echo b >>started; until [ -e end-b ] || [ ! -e dev.toml ]; do sleep .02; done; echo b >>ended")
        self.addCleanup(lambda: pathlib.Path(self.root, "stop").touch())
        call = self.begin("b")
        self.until_started("a", "b")
        hard = resource.prlimit(call.pid, resource.RLIMIT_NPROC)[1]
        resource.prlimit(call.pid, resource.RLIMIT_NPROC, (0, hard))
        self.end("b")
        self.until(lambda: self.names("ended") == ["b"], "b ends")
        time.sleep(0.5)
        resource.prlimit(call.pid, resource.RLIMIT_NPROC, (hard, hard))
        said = self.said(call)
        self.assertIn("dev: nothing can read what the steps left running, so it can fail when it writes", said)
        self.assertEqual(said[-1], "dev: b: passed")

    # @mara verifies REQ-PARALLEL-STEPS
    def test_lost_lines_of_dev_fail_no_step(self):
        self.prepare('format = 1\n[task.a]\nrun = "sh -c \'echo payload\'"\n[task.b]\nrun = "sh -c \'echo more\'"\nneeds = ["a"]\n')
        with open("/dev/full", "w") as full:
            ran = subprocess.run([self.dev, "b"], stdout=subprocess.PIPE, stderr=full, env=self.environment, timeout=30)
        self.assertEqual((ran.returncode, ran.stdout), (0, b"payload\nmore\n"))

    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-GROUP-FAILURE
    def test_step_that_failed_just_before_the_signal_does_not_count(self):
        self.prepare('format = 1\n[task.a]\nrun = "sh hold a 4"\nweight = "light"\n[task.b]\nrun = "sh hold b"\nweight = "light"\n[task.all]\nneeds = ["a", "b"]\n')
        call = self.begin("all")
        self.until_started("a", "b")
        # `dev` learns of the end of `a` and of the signal at once, as after `fg` in a shell.
        call.send_signal(signal.SIGSTOP)
        self.end("a")
        self.until(lambda: self.names("ended") == ["a"], "a ends")
        time.sleep(0.5)
        call.send_signal(signal.SIGTERM)
        call.send_signal(signal.SIGCONT)
        said = self.said(call, 143)
        self.assertEqual(said[-2:], ["dev: a: failed with status 4", "dev: b: failed with status 143"])

    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-GROUP-FAILURE
    def test_status_after_a_signal_to_one_step_and_then_to_the_call(self):
        self.prepare(group({"a": "shared", "b": "shared"}))
        call = self.begin("all")
        self.until_started("a")
        shown = json.loads(subprocess.run([self.dev, "status", "--json"], env=self.environment, capture_output=True, check=True).stdout)
        os.kill(shown["running"][0]["pid"], signal.SIGHUP)
        self.until_started("a", "b")
        call.send_signal(signal.SIGTERM)
        said = self.said(call, 143)
        self.assertEqual(said[-2:], ["dev: a: failed with status 129", "dev: b: failed with status 143"])

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-QUEUE-FAILURE
    def test_wait_limit_goes_on_after_a_step_of_the_same_call(self):
        tasks = "".join(f'[task.{name}]\nrun = "sh hold {name}"\nweight = "{weight}"\n' for name, weight in (("one", "shared"), ("two", "shared"), ("alone", "exclusive")))
        self.prepare(group({"a": "shared", "b": "shared"}, text=tasks), "slots = 2\nwait_shared_secs = 4\nwait_exclusive_secs = 60\n")
        self.begin("one")
        self.begin("two")
        self.until_started("one", "two")
        self.begin("all")
        time.sleep(3)
        self.end("one")
        self.until(lambda: len(self.names("started")) == 3, "one step runs")
        first = self.names("started")[2]
        # This keeps the other step from the next free slot.
        self.begin("alone")
        self.until(lambda: len(list(self.slots.glob("[0-9]*"))) == 4, "alone waits")
        self.end(first)
        self.until(lambda: first in self.names("ended"), "the step ends")
        since = time.monotonic()
        self.until(lambda: len(self.names("started")) == 4, "the other step runs without a slot")
        self.assertLess(time.monotonic() - since, 2.5)

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies ADR-ONE-PRINTER
    def test_detached_process_can_write_after_ctrl_c(self):
        self.prepare("""format = 1
[task.a]
run = "setsid -f sh later"
weight = "light"
[task.b]
run = "sh -c 'echo b >>started; exec sleep 20'"
weight = "light"
needs = ["a"]
""", None)
        # `b` is one long command, because Bash can miss Ctrl-C at the end of a short one.
        pathlib.Path("later").write_text("until [ -e go ] || [ ! -e dev.toml ]; do sleep .02; done; echo text && echo wrote >>ended")
        script = '"$DEV" b; echo prompt; read x; touch go; until [ -e ended ] || [ $((i += 1)) = 100 ]; do sleep .05; done; cat ended; exit'
        # The first key is Ctrl-C for `dev`. The line after it is for the shell.
        shown = self.terminal(["bash", "--norc", "-ic", "trap : INT; " + script], b"\x03\n", ready=lambda: self.names("started") == ["b"], limit=20)[1]
        self.assertIn(b"prompt", shown)
        self.assertIn(b"wrote", shown)

    # @mara verifies REQ-PARALLEL-STEPS
    # @mara verifies REQ-WAIT-SIGNALS
    def test_blocked_signal_does_not_end_the_wait(self):
        self.prepare(group({"a": "shared", "b": "light"}, text='[task.other]\nrun = "sh hold other"\n'))
        self.end("a", "b")
        other = self.begin("other")
        self.until_started("other")
        call = self.begin("all", preexec_fn=lambda: signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM]))
        self.until(lambda: "b" in self.names("ended") and len(list(self.slots.glob("[0-9]*"))) == 2, "a waits")
        call.send_signal(signal.SIGTERM)
        time.sleep(0.5)
        self.assertEqual(len(list(self.slots.glob("[0-9]*"))), 2)
        self.end("other")
        self.assertIn("dev: a: passed", self.said(call))
        self.said(other)

    # @mara verifies REQ-PLAN
    # @mara verifies REQ-PARALLEL-STEPS
    def test_plan_does_not_depend_on_the_machine(self):
        self.prepare(group({"a": "shared", "b": "light", "c": "exclusive"}), "slots = 1\n")
        for words in (["all", "--plan"], ["all", "--plan", "--json"]):
            plans = set()
            for settings in ("slots = 1\n", "slots = 4\n"):
                self.environment = queue_environment(self.root, settings)
                plans.add(subprocess.run([self.dev, *words], env=self.environment, capture_output=True, text=True, check=True).stdout)
            self.assertEqual(len(plans), 1)
        self.assertEqual([step["task"] for step in json.loads(plans.pop())["steps"]], ["a", "b", "c", "all"])

    # @mara verifies REQ-PARALLEL-STEPS
    def test_closed_streams(self):
        self.prepare(group({"a": "light", "b": "light"}))
        self.end("a", "b")
        for close in (">&-", "2>&-", "<&-", "<&- >&- 2>&-"):
            with self.subTest(close):
                ran = subprocess.run(["bash", "-c", f'"$DEV" all {close}'], env=self.environment, capture_output=True, text=True, timeout=20)
                self.assertEqual(ran.returncode, 0, ran.stderr)
