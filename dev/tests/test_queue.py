"""Checks how tasks share the machine."""
import fcntl
import json
import os
import pathlib
import shlex
import signal
import subprocess
import time
import unittest.mock

from support import DevTest, alive, queue_environment, scoped

TASKS = """format = 1

[task.held]
run = "sh hold"

[task.measure]
run = "sh hold"
weight = "exclusive"

[task.two]
run = ["sh hold", "sh hold"]

[task.stubborn]
run = "sh stubborn"

[task.nested-stubborn]
run = "PROGRAM stubborn"
weight = "light"

[task.env]
run = "sh -c 'echo $A $B; echo slot $DEV_SLOT'"
env = { B = "task" }

[task.env.variant.light]
weight = "light"

[task.tool]
run = "tool"

[task.outer]
run = "PROGRAM env"

[task.outer-measure]
run = "PROGRAM measure-now"

[task.measure-now]
run = "echo measured"
weight = "exclusive"

[task.now]
run = "echo ran"

[task.light]
run = "PROGRAM status --json"
weight = "light"

[task.shared]
run = ["PROGRAM status --json", "PROGRAM status --json"]
weight = "shared"

[task.standard]
run = "PROGRAM status --json"

[task.exclusive]
run = "PROGRAM status --json"
weight = "exclusive"

[task.exclusive.variant.quick]
weight = "light"

[task.exclusive.variant.serve]
weight = "long_running"

[task.group]
needs = ["light", "standard"]
weight = "exclusive"

[task.fails]
run = "sh -c 'exit 75'"

[task.text]
run = "./text"

[task.waits]
run = "sh -c 'sleep 30 & echo $$ $! >pids; wait'"

[task.talks]
run = "sh -c 'echo ready; sleep 5'"

[task.daemon]
run = "sh -c 'sleep 30 >/dev/null 2>&1 & echo $! >daemon'"

[task.missing]
run = "no-such-program"

[task.nowhere]
run = "echo ran"
cwd = "gone"

[task.stays]
run = ["sh leave", "sh hold"]

[task.masked]
run = "python3 masked"
"""

# Says that it runs, and ends when the file `end-NAME` exists.
HOLD = """echo "$NAME" >>started
until [ -e "end-$NAME" ]; do sleep .02; done
echo "$NAME" >>ended"""

# Leaves a process behind that calls `dev` when the next command of the list runs.
LEAVE = """(until [ -e started ]; do sleep .02; done
PROGRAM measure-now >late 2>&1; echo $? >status) </dev/null >/dev/null 2>&1 &"""

# Says which signals wait for it. A shell cannot do that, because some clear the signal mask.
MASKED = """import signal, time
open("started", "a").write("masked\\n")
end = time.monotonic() + 5
while not signal.sigpending() and time.monotonic() < end:
    time.sleep(0.01)
print(*(int(number) for number in signal.sigpending()), file=open("pending", "w"))
"""


class Queue(DevTest):
    """Uses a queue and settings of its own, so nothing else on the machine takes part."""

    def setUp(self):
        self.root = os.path.join(os.path.realpath(self.dir.name), "repository")
        self.repository(self.root, TASKS.replace("PROGRAM", shlex.quote(self.dev)))
        pathlib.Path("hold").write_text(HOLD)
        pathlib.Path("stubborn").write_text("trap '' TERM; echo stubborn >>started; echo $$ >pids; while :; do sleep .1; done")
        pathlib.Path("leave").write_text(LEAVE.replace("PROGRAM", shlex.quote(self.dev)))
        pathlib.Path("masked").write_text(MASKED)
        pathlib.Path("text").write_text("echo text\n")
        self.slots = pathlib.Path(self.root, "runtime", "queue")
        self.configure("slots = 1\n")

    def configure(self, text):
        self.environment = queue_environment(self.root, text)

    def run_dev(self, *words, **more):
        ran = self.call(*words, env={**self.environment, **more})
        ran.stderr = scoped(ran.stderr)
        return ran

    def begin(self, name, *command, **options):
        """Starts `command`, or the task `held`. In the files `started` and `ended`, it is `name`."""
        command = command or (self.dev, "held")
        environment = {**self.environment, "NAME": name}
        process = subprocess.Popen(command, env=environment, start_new_session=True, text=True, **{"stderr": subprocess.PIPE, **options})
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
        end = time.monotonic() + 10
        while not found():
            self.assertLess(time.monotonic(), end, what)
            time.sleep(0.01)

    def names(self, file):
        path = pathlib.Path(self.root, file)
        return path.read_text().split() if path.exists() else []

    def until_started(self, *names):
        self.until(lambda: self.names("started") == list(names), f"started: {names}")

    def tickets(self):
        """The state and the weight of each ticket, in the order of arrival."""
        found = sorted(self.slots.glob("[0-9]*"), key=lambda file: int(file.name.split("-")[0]))
        return [file.read_text()[:3] for file in found]

    def until_queued(self, count):
        self.until(lambda: len(self.tickets()) == count, f"{count} tickets")

    def finish(self, process, name, status=0):
        pathlib.Path(self.root, f"end-{name}").touch()
        self.assertEqual(process.wait(10), status)

    # @mara verifies REQ-QUEUE-ORDER
    # @mara verifies REQ-TASK-SLOTS
    def test_tasks_take_turns_and_a_measurement_goes_first(self):
        first = self.begin("first")
        self.until_started("first")
        second = self.begin("second")
        self.until_queued(2)
        said = pathlib.Path(self.root, "said")
        with said.open("w") as file:
            third = self.begin("third", stderr=file)
        self.until_queued(3)
        alone = self.begin("alone", self.dev, "measure")
        self.until_queued(4)
        # A waiting call looks at the queue only now and then, and could miss a state that ends at once.
        behind = "dev: waiting for a slot, position 3 in the queue, behind an exclusive command"
        self.until(lambda: behind in said.read_text().splitlines(), "the third call does not say its new place")
        self.assertEqual(self.tickets(), ["R S", "W S", "W S", "W X"])
        self.finish(first, "first")
        self.until_started("first", "alone")
        self.finish(alone, "alone")
        self.until_started("first", "alone", "second")
        self.finish(second, "second")
        self.until_started("first", "alone", "second", "third")
        self.finish(third, "third")
        self.assertEqual(self.tickets(), [])
        self.assertEqual(scoped(alone.stderr.read()), "dev: exclusive: waiting for 1 running command to finish\n")
        self.assertEqual(said.read_text().splitlines()[0], "dev: waiting for a slot, position 2 in the queue")

    # @mara verifies REQ-QUEUE-ORDER
    # @mara verifies REQ-MACHINE-LIMITS
    def test_as_many_shared_tasks_run_as_there_are_slots(self):
        self.configure("slots = 2\n")
        running = [self.begin(name) for name in ("a", "b")]
        self.until(lambda: sorted(self.names("started")) == ["a", "b"], "both run")
        self.begin("c")
        self.until_queued(3)
        time.sleep(0.3)
        self.assertEqual(self.tickets()[2][0], "W")
        self.finish(running[0], "a")
        self.until(lambda: "c" in self.names("started"), "the third runs")

    # @mara verifies REQ-TASK-SLOTS
    def test_each_command_takes_a_slot_of_its_own(self):
        two = self.begin("two", self.dev, "two")
        self.until_started("two")
        other = self.begin("other")
        self.until_queued(2)
        pathlib.Path("end-two").touch()
        # The other call came before the second command.
        self.until_started("two", "other")
        self.finish(other, "other")
        self.assertEqual(two.wait(10), 0)
        self.assertEqual(self.names("started"), ["two", "other", "two"])

    # @mara verifies REQ-QUEUE-FAILURE
    def test_wait_limits(self):
        self.configure("slots = 1\nwait_shared_secs = 1\nwait_exclusive_secs = 1\n")
        self.begin("first")
        self.until_started("first")
        ran = self.run_dev("measure-now")
        self.assertEqual((ran.returncode, ran.stdout), (75, ""))
        self.assertIn("the machine is busy", ran.stderr)
        late = self.begin("late")
        self.until_started("first", "late")
        self.assertEqual([ticket[0] for ticket in self.tickets()], ["R", "O"])
        # A measurement also waits for the one without a slot.
        os.killpg(self.pid_of("R"), signal.SIGKILL)
        self.assertEqual(self.run_dev("measure-now").returncode, 75)
        self.finish(late, "late")
        self.assertIn("waited 1s for a slot (wait_shared_secs), so this runs without one", late.stderr.read())

    def pid_of(self, state):
        return next(int(file.name.split("-")[1]) for file in self.slots.glob("[0-9]*") if file.read_text()[0] == state)

    # @mara verifies REQ-SLOT-RELEASE
    def test_killed_dev_frees_its_slot_and_its_place(self):
        first = self.begin("first")
        self.until_started("first")
        waiting = self.begin("waiting")
        self.until_queued(2)
        last = self.begin("last")
        self.until_queued(3)
        waiting.kill()
        # The command of the killed call goes on, but holds nothing.
        first.kill()
        self.until_started("first", "last")
        self.assertEqual(self.names("ended"), [])
        self.assertEqual(len(self.tickets()), 1)
        self.finish(last, "last")

    # @mara verifies REQ-SLOT-RELEASE
    def test_process_left_behind_holds_no_slot(self):
        self.assertEqual(self.run_dev("daemon").returncode, 0)
        daemon = int(pathlib.Path("daemon").read_text())
        self.addCleanup(os.kill, daemon, signal.SIGKILL)
        self.assertTrue(alive(daemon))
        ran = self.run_dev("measure-now")
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "measured\n", ""))

    # @mara verifies REQ-NESTED-SLOT
    def test_nested_call_uses_the_slot_above(self):
        ran = self.run_dev("outer")
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        self.assertRegex(ran.stdout, r"slot \d+-\d+\n")
        ran = self.run_dev("outer-measure")
        self.assertEqual((ran.returncode, ran.stdout), (0, "measured\n"))
        self.assertIn("not alone", ran.stderr)

    # @mara verifies REQ-NESTED-SLOT
    def test_stale_or_waiting_ticket_gives_no_access(self):
        self.configure("slots = 1\nwait_exclusive_secs = 0\n")
        self.begin("first")
        self.until_started("first")
        self.begin("second")
        self.until_queued(2)
        running, waiting = sorted((file.name for file in self.slots.glob("[0-9]*")), key=lambda name: int(name.split("-")[0]))
        self.assertEqual(self.run_dev("measure-now", DEV_SLOT=running).returncode, 0)
        # The last file has no lock, like that of a process that was killed.
        self.slots.joinpath("1-99").write_text('R S {"checkout":"/","task":"dead","command":"dead"}\n')
        for name in (waiting, "7-7", "", f"../queue/{running}", "1-99"):
            with self.subTest(name):
                self.assertEqual(self.run_dev("measure-now", DEV_SLOT=name).returncode, 75)
        self.assertFalse(self.slots.joinpath("1-99").exists())

    # @mara verifies REQ-NESTED-SLOT
    def test_process_left_behind_does_not_use_the_slot_of_the_next_command(self):
        self.configure("slots = 1\nwait_exclusive_secs = 0\n")
        stays = self.begin("next", self.dev, "stays", cwd=self.root)
        self.until(lambda: self.names("status"), "the process left behind called dev")
        self.assertEqual((self.names("status"), self.tickets()), (["75"], ["R S"]))
        self.assertNotIn("measured", self.names("late"))
        self.finish(stays, "next")

    # @mara verifies REQ-NESTED-SLOT
    def test_dead_ticket_does_not_raise_the_numbers(self):
        self.slots.mkdir(parents=True)
        # Left from before a restart, when the clock was ahead. The second number is the highest possible.
        for number in (10**18, 2**64 - 1):
            self.slots.joinpath(f"{number}-99").write_text('R S {"checkout":"/","task":"dead","command":"dead"}\n')
        first = self.begin("first")
        self.until_started("first")
        names = [file.name for file in self.slots.glob("[0-9]*")]
        self.assertEqual(len(names), 1, names)
        self.assertLess(int(names[0].split("-")[0]), 10**18)
        self.finish(first, "first")

    # @mara verifies REQ-QUEUE-FAILURE
    def test_umask_of_one_call_does_not_lock_out_the_next(self):
        ran = subprocess.run([self.dev, "now"], env=self.environment, umask=0o277, capture_output=True, text=True, timeout=30)
        self.assertEqual((ran.stdout, scoped(ran.stderr)), ("ran\n", ""))
        ran = self.run_dev("measure-now")
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "measured\n", ""))

    # @mara verifies REQ-WAIT-SIGNALS
    def test_signal_ends_the_wait(self):
        first = self.begin("first")
        self.until_started("first")
        for number in (signal.SIGHUP, signal.SIGINT, signal.SIGQUIT, signal.SIGTERM):
            with self.subTest(number.name):
                waiting = self.begin("waiting")
                self.until_queued(2)
                waiting.send_signal(number)
                self.assertIn(waiting.wait(5), (-number, 128 + number))
                self.assertEqual(len(self.tickets()), 1)
        self.finish(first, "first")
        self.assertEqual(self.names("started"), ["first"])

    # @mara verifies REQ-WAIT-SIGNALS
    def test_ctrl_c_ends_the_wait_and_the_calling_script(self):
        self.begin("first")
        self.until_started("first")
        script = f"{shlex.quote(self.dev)} now; echo CONTINUED"
        with unittest.mock.patch.dict(os.environ, self.environment):
            shown = self.terminal(["bash", "-c", script], b"\x03", when=b"position 1")[1]
        self.assertNotIn(b"CONTINUED", shown)
        self.assertEqual(len(self.tickets()), 1)

    # @mara verifies REQ-WAIT-SIGNALS
    # @mara verifies REQ-SIGNALS
    def test_ignored_or_blocked_signal_does_not_end_the_wait(self):
        ignored = lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN)
        blocked = lambda: signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGHUP])
        for name, task, prepare in (("ignored", "held", ignored), ("blocked", "masked", blocked)):
            with self.subTest(name):
                first = self.begin(f"before-{name}")
                self.until(lambda: f"before-{name}" in self.names("started"), "the first runs")
                waiting = self.begin(name, self.dev, task, preexec_fn=prepare)
                self.until_queued(2)
                waiting.send_signal(signal.SIGHUP)
                time.sleep(0.3)
                self.assertEqual([ticket[0] for ticket in self.tickets()], ["R", "W"])
                self.finish(first, f"before-{name}")
                self.finish(waiting, name)
        # The blocked signal went on to the command, which inherits the block. What it does then is its own choice.
        self.assertEqual(self.names("pending"), [str(int(signal.SIGHUP))])
        self.assertIn("ignored", self.names("ended"))

    def check_stubborn(self, task, slot=True):
        """After SIGTERM, the command of `task` is killed in time, and never runs without its slot."""
        process = self.begin("", self.dev, task)
        self.until(lambda: self.names("pids"), "the command runs")
        command = int(self.names("pids")[0])
        since = time.monotonic()
        process.send_signal(signal.SIGTERM)
        while process.poll() is None and time.monotonic() - since < 25:
            # The command can end between the two looks, but not come back.
            held, runs = self.tickets() == ["R S"], alive(command)
            self.assertTrue(held or not runs or not slot, "the command runs without its slot")
            time.sleep(0.01 if time.monotonic() - since > 9.5 else 0.5)
        self.assertEqual(process.wait(1), 128 + signal.SIGKILL)
        self.assertTrue(9.5 < time.monotonic() - since < 12)
        self.assertFalse(alive(command))

    # @mara verifies REQ-STOP-GROUP
    # @mara verifies REQ-WEIGHT
    def test_stubborn_command_keeps_its_slot_until_it_is_killed(self):
        self.check_stubborn("stubborn")

    # @mara verifies REQ-STOP-GROUP
    # @mara verifies REQ-TASK-SLOTS
    def test_stubborn_command_of_a_nested_call_keeps_its_slot(self):
        self.check_stubborn("nested-stubborn")

    # @mara verifies REQ-STOP-GROUP
    def test_stubborn_command_without_a_slot_is_killed_in_time(self):
        self.configure("slots = 0\n")
        self.check_stubborn("stubborn", slot=False)

    # @mara verifies REQ-WEIGHT
    # @mara verifies REQ-LONG-RUNNING
    def test_weight_selects_the_queue(self):
        cases = {
            ("light",): [[]],
            ("standard",): [["shared"]],
            ("shared",): [["shared"], ["shared"]],
            ("exclusive",): [["exclusive"]],
            ("exclusive", "--variant", "quick"): [[]],
            ("exclusive", "--variant", "serve"): [[]],
        }
        for words, modes in cases.items():
            with self.subTest(words):
                ran = self.run_dev(*words)
                self.assertEqual(ran.returncode, 0)
                seen = [[job["mode"] for job in json.loads(line)["running"]] for line in ran.stdout.splitlines()]
                self.assertEqual(seen, modes)
        # The group itself takes no slot. Its light step can see the shared one beside it.
        ran = self.run_dev("group")
        self.assertEqual(ran.returncode, 0)
        self.assertEqual({(job["task"], job["mode"]) for line in ran.stdout.splitlines() for job in json.loads(line)["running"]}, {("standard", "shared")})

    # @mara verifies REQ-WEIGHT
    # @mara verifies REQ-LONG-RUNNING
    def test_light_and_long_running_tasks_start_while_the_queue_is_full(self):
        self.begin("first", self.dev, "measure")
        self.until_started("first")
        for words in (("light",), ("exclusive", "--variant", "serve")):
            with self.subTest(words):
                ran = self.run_dev(*words)
                self.assertEqual((ran.returncode, ran.stderr), (0, ""))

    # @mara verifies REQ-EXIT-STATUS
    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-STOP-GROUP
    def test_status_and_signals_survive_the_queue(self):
        self.assertEqual(self.run_dev("fails").returncode, 75)
        for number in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(number.name):
                pathlib.Path("pids").unlink(missing_ok=True)
                process = self.begin("", self.dev, "waits")
                self.until(lambda: len(self.names("pids")) == 2, "the command runs")
                process.send_signal(number)
                self.assertIn(process.wait(25), (-number, 128 + number))
                self.assertEqual([pid for pid in self.names("pids") if alive(pid)], [])
                self.assertEqual(self.tickets(), [])

    # @mara verifies REQ-SIGNALS
    def test_ctrl_c_stops_the_calling_script(self):
        script = f"{shlex.quote(self.dev)} talks; echo CONTINUED"
        with unittest.mock.patch.dict(os.environ, self.environment):
            shown = self.terminal(["bash", "-c", script], b"\x03")[1]
        self.assertNotIn(b"CONTINUED", shown)

    # @mara verifies REQ-QUEUE-FAILURE
    def test_unusable_settings_or_queue(self):
        file = pathlib.Path(self.root, "file")
        file.write_text("")
        cases = {
            "slot = 1\n": ({}, 'config.toml: the top level has the unknown key "slot"'),
            "slots = 0\n": ({}, "config.toml: slots is 0"),
            "slots = 1\n": ({"DEV_RUNTIME_DIR": str(file)}, "cannot create"),
            "slots = 2\n": ({"DEV_RUNTIME_DIR": "relative"}, "not an absolute path"),
        }
        for text, (more, problem) in cases.items():
            with self.subTest(text):
                self.configure(text)
                ran = self.run_dev("now", **more)
                self.assertEqual((ran.returncode, ran.stdout), (0, "ran\n"))
                self.assertIn(problem, ran.stderr)
                ran = self.run_dev("measure-now", **more)
                self.assertEqual((ran.returncode, ran.stdout), (75, ""))
                self.assertIn(problem, ran.stderr)

    # @mara verifies REQ-QUEUE-FAILURE
    def test_queue_that_stays_locked(self):
        self.slots.mkdir(parents=True)
        with open(self.slots / "lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            ran = self.run_dev("now")
        self.assertEqual((ran.returncode, ran.stdout), (0, "ran\n"))
        self.assertIn("stayed locked for 3s", ran.stderr)

    # @mara verifies REQ-QUEUE-FAILURE
    def test_unreadable_ticket_stops_only_a_measurement(self):
        self.slots.mkdir(parents=True)
        with open(self.slots / "1-1", "w") as ticket:
            ticket.write("?")
            ticket.flush()
            fcntl.flock(ticket, fcntl.LOCK_EX)
            self.assertEqual(self.run_dev("now").stderr, "")
            ran = self.run_dev("measure-now")
        self.assertEqual((ran.returncode, ran.stdout), (75, ""))
        self.assertIn("cannot read", ran.stderr)

    # @mara verifies REQ-WEIGHT
    # @mara verifies REQ-EXIT-STATUS
    def test_command_that_cannot_start_does_not_wait(self):
        self.begin("first")
        self.until_started("first")
        for task, status in (("missing", 127), ("nowhere", 127), ("text", 126)):
            with self.subTest(task):
                ran = self.run_dev(task)
                self.assertEqual(ran.returncode, status)
                self.assertNotIn("waiting", ran.stderr)

    # @mara verifies REQ-MACHINE-LIMITS
    def test_variables_of_the_machine_reach_queued_commands(self):
        tool = pathlib.Path(self.root, "tools/tool")
        tool.parent.mkdir(exist_ok=True)
        tool.write_text("#!/bin/sh\necho found\n")
        tool.chmod(0o755)
        path = f"{tool.parent}:{os.environ['PATH']}"
        self.configure(f'[env]\nA = "machine"\nB = "machine"\nPATH = "{path}"\n')
        self.assertRegex(self.run_dev("env").stdout, r"^machine task\nslot \d+-\d+\n$")
        self.assertRegex(self.run_dev("outer").stdout, r"^machine task\n")
        self.assertEqual(self.run_dev("env", "--variant", "light").stdout, "task\nslot\n")
        self.assertEqual(self.run_dev("tool").stdout, "found\n")
        # `dev doctor` looks where these commands do.
        with open("dev.toml", "a") as file:
            file.write('[doctor]\nprograms = ["tool"]\n')
        ran = self.run_dev("doctor")
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        # The PATH of dev.toml wins, as it does for a task.
        text = pathlib.Path("dev.toml").read_text()
        pathlib.Path("dev.toml").write_text(text.replace("format = 1\n", 'format = 1\nenv.PATH = "/bin"\n'))
        self.assertEqual(self.run_dev("doctor").returncode, 1)

    # @mara verifies REQ-DOCTOR
    def test_doctor_reports_invalid_settings(self):
        self.assertEqual(self.run_dev("doctor").returncode, 0)
        self.configure("slots = 'many'\n")
        ran = self.run_dev("doctor")
        self.assertEqual((ran.returncode, ran.stdout), (1, ""))
        self.assertIn("config.toml: slots must be a whole number", ran.stderr)

    # @mara verifies REQ-STATUS
    def test_status(self):
        self.assertEqual(self.run_dev("status").stdout, "slots: 0 of 1 in use\nrunning: none\nwaiting: none\n")
        first = self.begin("first")
        self.until_started("first")
        # Another checkout, called from a directory below its root.
        other = pathlib.Path(self.root, "other")
        other.joinpath("sub").mkdir(parents=True)
        other.joinpath(".git").mkdir()
        other.joinpath("dev.toml").write_text(TASKS)
        waiting = self.begin("waiting", cwd=other / "sub")
        self.until_queued(2)
        shown = json.loads(self.run_dev("status", "--json").stdout)
        for job in shown["running"] + shown["waiting"]:
            self.assertIn(job.pop("seconds"), range(10))
        job = {"mode": "shared", "task": "held", "command": "sh hold"}
        expected = {
            "slots": 1,
            "running": [{"pid": first.pid, **job, "checkout": self.root}],
            "waiting": [{"pid": waiting.pid, **job, "checkout": str(other)}],
            "merges": [],
        }
        self.assertEqual(shown, expected)
        text = self.run_dev("status").stdout
        self.assertIn("slots: 1 of 1 in use\nrunning:\n  held: sh hold\n    shared, for ", text)
        self.assertIn(f"process {waiting.pid}, in {other}\n", text)
        # Without valid settings, only the number of slots is unknown.
        self.configure("slots = 0\n")
        ran = self.run_dev("status", "--json")
        self.assertIn("slots is 0", ran.stderr)
        shown = json.loads(ran.stdout)
        self.assertEqual((ran.returncode, shown["slots"], len(shown["running"])), (0, None, 1))

    # @mara verifies REQ-STATUS
    def test_status_needs_a_queue(self):
        environment = {name: value for name, value in self.environment.items() if name not in ("DEV_RUNTIME_DIR", "XDG_RUNTIME_DIR")}
        ran = self.call("status", env=environment)
        self.assertEqual((ran.returncode, ran.stdout), (1, ""))
        self.assertIn("neither DEV_RUNTIME_DIR nor XDG_RUNTIME_DIR is set", ran.stderr)
        self.assertEqual(self.run_dev("status", "now").returncode, 2)

    # @mara verifies REQ-NO-QUEUE
    def test_only_the_settings_file_turns_the_queue_on(self):
        pathlib.Path(self.environment["XDG_CONFIG_HOME"], "dev/config.toml").unlink()
        for task, shown in (("now", "ran\n"), ("measure-now", "measured\n"), ("env", "task\nslot\n")):
            with self.subTest(task):
                ran = self.run_dev(task)
                self.assertEqual((ran.returncode, ran.stdout.lstrip(), ran.stderr), (0, shown, ""))
        self.assertFalse(self.slots.exists())
        ran = self.run_dev("status")
        self.assertEqual((ran.returncode, ran.stdout), (0, "running: none\nwaiting: none\n"))
        self.assertIn("no settings file", ran.stderr)
