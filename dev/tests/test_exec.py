"""Checks `dev exec`, which runs any command in the queue of the machine."""
import json
import os
import pathlib
import signal
import subprocess
import sys
import time

from support import DevTest, alive, queue_environment, scoped

# Prints its arguments and its directory as JSON.
SHOW = "import json, os, sys; print(json.dumps([sys.argv[1:], os.getcwd()]))"

# Says that it runs, and ends when the file `end-NAME` exists.
HOLD = 'echo "$0" >>started; until [ -e "end-$0" ]; do sleep .02; done'


class Exec(DevTest):
    """Uses a queue and settings of its own, and a directory without a repository."""

    def setUp(self):
        self.root = os.path.realpath(self.dir.name)
        os.chdir(self.root)
        self.slots = pathlib.Path(self.root, "runtime", "queue")
        self.configure("slots = 1\n")

    def configure(self, text):
        self.environment = queue_environment(self.root, text)

    def exec(self, *words, cwd=None, **more):
        ran = self.call("exec", *words, cwd=cwd, env={**self.environment, **more})
        ran.stderr = scoped(ran.stderr)
        return ran

    def begin(self, name, *flags):
        """Starts a command that runs until `finish`."""
        process = subprocess.Popen([self.dev, "exec", *flags, "sh", "-c", HOLD, name], env=self.environment, start_new_session=True, stderr=subprocess.PIPE, text=True)
        self.addCleanup(process.communicate)
        self.addCleanup(self.stop, process.pid)
        return process

    @staticmethod
    def stop(group):
        try:
            os.killpg(group, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def finish(self, process, name):
        pathlib.Path(f"end-{name}").touch()
        self.assertEqual(process.wait(10), 0)

    def until(self, found, what):
        end = time.monotonic() + 10
        while not found():
            self.assertLess(time.monotonic(), end, what)
            time.sleep(0.01)

    def until_started(self, *names):
        file = pathlib.Path("started")
        self.until(lambda: file.exists() and file.read_text().split() == list(names), f"started: {names}")

    def until_queued(self, count):
        self.until(lambda: len(list(self.slots.glob("[0-9]*"))) == count, f"{count} tickets")

    # @mara verifies REQ-EXEC
    def test_relative_program_waits_too(self):
        self.configure("slots = 1\nwait_exclusive_secs = 0\n")
        os.makedirs("tools", exist_ok=True)
        os.symlink("/bin/sh", "tools/tool")
        pathlib.Path("tools/broken").write_text("#!/no/such/interpreter\n")
        pathlib.Path("tools/broken").chmod(0o755)
        first = self.begin("relative")
        self.until_started("relative")
        for program, path in (("./tools/tool", os.environ["PATH"]), ("tool", f"tools:{os.environ['PATH']}")):
            with self.subTest(program):
                ran = self.exec("--exclusive", program, "-c", "echo ran", PATH=path)
                self.assertEqual((ran.returncode, ran.stdout), (75, ""))
        self.finish(first, "relative")
        ran = self.exec("./tools/broken")
        self.assertEqual(ran.returncode, 126)
        self.assertIn("interpreter", ran.stderr)

    # @mara verifies REQ-EXEC
    def test_words_from_the_command_on_are_passed_unchanged(self):
        words = ["--help", "--exclusive", "a b", "", "--", "--plan", "--variant", "x", "{args}", "$HOME", "*"]
        show = [sys.executable, "-c", SHOW]
        for before in ([], ["--"], ["--exclusive"], ["--exclusive", "--"]):
            with self.subTest(before):
                ran = self.exec(*before, *show, *words)
                self.assertEqual((ran.returncode, ran.stderr), (0, ""))
                self.assertEqual(json.loads(ran.stdout), [words, self.root])
        # After --, a flag of dev is the name of a program.
        ran = self.exec("--", "--exclusive")
        self.assertEqual((ran.returncode, ran.stderr), (127, "dev: cannot find the program --exclusive\n"))

    # @mara verifies REQ-EXEC
    def test_wrong_call_shows_an_example(self):
        for words in ([], ["--"], ["--exclusive"], ["--exclusive", "--"], [""], ["--plan", "true"], ["-x"], ["--exclusive=1", "true"]):
            with self.subTest(words):
                ran = self.exec(*words)
                self.assertEqual((ran.returncode, ran.stdout), (2, ""))
                self.assertIn("for example: dev exec ", ran.stderr)
        self.assertFalse(self.slots.exists())

    # @mara verifies REQ-EXEC
    # @mara verifies REQ-HELP
    def test_help(self):
        for words in (["--help"], ["--exclusive", "--help"], ["--help", "true"]):
            with self.subTest(words):
                ran = self.exec(*words)
                self.assertEqual((ran.returncode, ran.stderr), (0, ""))
                self.assertIn("Usage: dev exec [--exclusive] [--] COMMAND", ran.stdout)
                self.assertIn("dev exec --exclusive cargo bench", ran.stdout)
        for text in (ran.stdout, self.call("--help").stdout):
            self.assertIn("Use the task if the repository has one", text)
            self.assertIn("dev exec npm test runs npm in the queue, while dev npm starts the extension dev-npm.", text)

    # @mara verifies REQ-EXEC
    def test_directory_and_environment_are_those_of_the_caller(self):
        self.configure('slots = 1\n[env]\nDEV_TEST_A = "machine"\nDEV_TEST_B = "machine"\n')
        real = pathlib.Path(self.root, "repository", "sub")
        real.mkdir(parents=True)
        link = pathlib.Path(self.root, "link")
        link.symlink_to(real)
        command = ["sh", "-c", 'echo "$DEV_TEST_A $DEV_TEST_B $DEV_TEST_C"; printenv PWD; pwd -P']
        # A broken dev.toml does not matter, nor do the variables of a valid one.
        for text in ("broken", 'format = 1\n[env]\nDEV_TEST_A = "repository"\nDEV_TEST_C = "repository"\n'):
            with self.subTest(text):
                real.parent.joinpath("dev.toml").write_text(text)
                ran = self.exec(*command, cwd=link, PWD=str(link), DEV_TEST_B="caller", DEV_TEST_C="caller")
                self.assertEqual((ran.returncode, ran.stderr), (0, ""))
                self.assertEqual(ran.stdout.splitlines(), ["machine machine caller", str(link), str(real)])
        real.joinpath("tool").write_text("#!/bin/sh\necho tool\n")
        real.joinpath("tool").chmod(0o755)
        self.assertEqual(self.exec("./tool", cwd=real).stdout, "tool\n")

    # @mara verifies REQ-EXEC
    # @mara verifies REQ-STATUS
    def test_commands_take_turns_and_an_exclusive_one_goes_first(self):
        first = self.begin("first")
        self.until_started("first")
        second = self.begin("second")
        self.until_queued(2)
        alone = self.begin("alone", "--exclusive")
        self.until_queued(3)
        shown = json.loads(self.call("status", "--json", env=self.environment).stdout)
        jobs = [(job["pid"], job["mode"], job["task"], job["checkout"]) for job in shown["running"] + shown["waiting"]]
        self.assertEqual(jobs, [(process.pid, mode, "exec", self.root) for process, mode in ((first, "shared"), (alone, "exclusive"), (second, "shared"))])
        self.assertTrue(shown["running"][0]["command"].startswith("sh -c "))
        self.finish(first, "first")
        self.until_started("first", "alone")
        self.finish(alone, "alone")
        self.until_started("first", "alone", "second")
        self.finish(second, "second")

    # @mara verifies REQ-EXEC
    # @mara verifies REQ-QUEUE-FAILURE
    def test_wait_limits(self):
        self.configure("slots = 1\nwait_shared_secs = 0\nwait_exclusive_secs = 0\n")
        self.begin("first")
        self.until_started("first")
        ran = self.exec("echo", "ran")
        self.assertEqual((ran.returncode, ran.stdout), (0, "ran\n"))
        self.assertIn("runs without one", ran.stderr)
        ran = self.exec("--exclusive", "echo", "ran")
        self.assertEqual((ran.returncode, ran.stdout), (75, ""))
        self.assertIn("the machine is busy", ran.stderr)

    # @mara verifies REQ-EXEC
    # @mara verifies REQ-NESTED-SLOT
    def test_nested_calls_use_the_slot_above(self):
        slot = ["sh", "-c", 'echo "$DEV_SLOT"']
        ran = self.exec("sh", "-c", 'echo "$DEV_SLOT"; "$0" exec "$@"', self.dev, *slot)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        above, below = ran.stdout.splitlines()
        self.assertRegex(above, r"^\d+-\d+$")
        self.assertEqual(above, below)
        ran = self.exec(self.dev, "exec", "--exclusive", "echo", "ran")
        self.assertEqual((ran.returncode, ran.stdout), (0, "ran\n"))
        self.assertIn("not alone", ran.stderr)

    # @mara verifies REQ-EXEC
    # @mara verifies REQ-WAIT-SIGNALS
    def test_signal_ends_the_wait_or_the_command(self):
        first = self.begin("first")
        self.until_started("first")
        waiting = self.begin("waiting")
        self.until_queued(2)
        waiting.send_signal(signal.SIGTERM)
        self.assertIn(waiting.wait(5), (-signal.SIGTERM, 128 + signal.SIGTERM))
        self.until_queued(1)
        self.finish(first, "first")
        running = subprocess.Popen([self.dev, "exec", "sh", "-c", "echo $$ >pid; exec sleep 30"], env=self.environment)
        self.addCleanup(running.wait)
        self.addCleanup(running.kill)
        self.until(lambda: pathlib.Path("pid").exists() and pathlib.Path("pid").read_text().strip(), "the command runs")
        running.send_signal(signal.SIGTERM)
        self.assertIn(running.wait(15), (-signal.SIGTERM, 128 + signal.SIGTERM))
        self.assertFalse(alive(int(pathlib.Path("pid").read_text())))
        self.assertEqual(pathlib.Path("started").read_text(), "first\n")

    # @mara verifies REQ-EXEC
    # @mara verifies REQ-EXIT-STATUS
    def test_status_is_that_of_the_command(self):
        self.assertEqual(self.exec("sh", "-c", "exit 42").returncode, 42)
        self.assertEqual(self.exec("no-such-program").returncode, 127)

    # @mara verifies REQ-EXEC
    # @mara verifies REQ-NO-QUEUE
    def test_without_settings_the_command_runs_directly(self):
        pathlib.Path(self.environment["XDG_CONFIG_HOME"], "dev/config.toml").unlink()
        for flags in ([], ["--exclusive"]):
            with self.subTest(flags):
                ran = self.exec(*flags, "sh", "-c", 'echo "ran $DEV_SLOT"')
                self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "ran \n", ""))
        self.assertFalse(self.slots.exists())
