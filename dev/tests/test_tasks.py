"""Checks how `dev` runs one task: arguments, environment, directory and errors."""
import json
import os
import pathlib
import shlex
import subprocess
import sys

from support import DevTest

# Prints its arguments, directory and two variables as JSON.
SHOW = """import json, os, sys
keys = ("DEV_TEST", "PWD")
print(json.dumps([sys.argv[1:], os.getcwd(), {key: os.environ.get(key) for key in keys}]))"""

TASKS = """format = 1

[task]
short = "python3 show.py short"

[task.show]
run = "python3 show.py 'a b' $HOME *.py"

[task.place]
run = "python3 show.py first {args} last"

[task.declared]
run = "python3 show.py"
args = ["--one"]

[task.env]
run = "python3 show.py"
env = { DEV_TEST = "from dev.toml" }

[task.tool]
run = "tool"
env = { PATH = "PLACEHOLDER/tools" }

[task.tools]
run = "tool"

[task.bytes]
run = "printenv DEV_BYTES"

[task.empty]
run = ["touch one", "{args}"]

[task.pwd]
run = "python3 ../show.py"
cwd = "sub"

[task.closed]
run = "true"
cwd = "closed"

[task.script]
run = "./script"

[task.cwd]
run = "python3 ../show.py"
cwd = "sub"

[task.plain]
run = "./show.py"

[task.gone]
run = "true"
cwd = "missing"

[task.steps]
run = ["touch one", "sh -c 'exit 3'", "touch two"]

[task.listed]
run = ["true", "python3 show.py {args}"]
"""


class Tasks(DevTest):
    def setUp(self):
        self.root = os.path.realpath(self.dir.name)
        os.environ.pop("DEV_TEST", None)
        self.repository(self.root, TASKS.replace("PLACEHOLDER", self.root))
        pathlib.Path("show.py").write_text(SHOW)
        for folder in ("sub/deep", "tools"):
            os.makedirs(folder, exist_ok=True)
        pathlib.Path("tools/tool").write_text("#!/bin/sh\necho found\n")
        os.chmod("tools/tool", 0o755)

    def shown(self, *words, **options):
        ran = self.call(*words, **options)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        return json.loads(ran.stdout)

    def refused(self, *words):
        """Checks that `dev` refuses a call, prints nothing to standard output and starts nothing."""
        ran = self.call(*words)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""))
        self.assertFalse(os.path.exists("one"))
        return ran.stderr

    # @mara verifies REQ-RUN-TASK
    def test_runs_the_named_task(self):
        self.assertEqual(self.shown("short")[0], ["short"])
        self.assertIn("lst", error := self.refused("lst"))
        self.assertIn("steps", error)

    # @mara verifies REQ-COMMAND-WORDS
    def test_no_shell_reads_the_command(self):
        self.assertEqual(self.shown("show")[0], ["a b", "$HOME", "*.py"])

    # @mara verifies REQ-TASK-ARGUMENTS
    def test_arguments(self):
        words = ["x y", "", "-", "*", "$HOME"]
        self.assertEqual(self.shown("short", *words)[0], ["short", *words])
        after = ["--variant", "--", "-x", "--help"]
        self.assertEqual(self.shown("short", "a", "--", *after)[0], ["short", "a", *after])

    # @mara verifies REQ-TASK-ARGUMENTS
    def test_unknown_flag_shows_a_call_that_works(self):
        error = self.refused("short", "a b", "--fast", "it's")
        suggested = error.strip().split("task: ")[1]
        self.assertTrue(suggested.startswith("dev short "))
        ran = subprocess.run(shlex.quote(self.dev) + suggested[3:], shell=True, capture_output=True, text=True)
        self.assertEqual(json.loads(ran.stdout)[0], ["short", "a b", "--fast", "it's"])
        self.assertIn("dev short -- -x -- -z", self.refused("short", "-x", "--", "--", "-z"))

    # @mara verifies REQ-TASK-ARGUMENTS
    def test_argument_that_is_not_text_is_refused(self):
        self.assertIn("argument 2", self.refused("short", b"file-\xff"))

    # @mara verifies REQ-ARGUMENT-PLACE
    def test_place_of_arguments(self):
        self.assertEqual(self.shown("place", "x", "y z")[0], ["first", "x", "y z", "last"])
        self.assertEqual(self.shown("place")[0], ["first", "last"])
        self.assertEqual(self.shown("declared", "two")[0], ["--one", "two"])
        self.assertEqual(self.shown("listed", "x")[0], ["x"])
        self.assertIn("{args}", self.refused("steps", "x"))
        self.assertIn("needs arguments", self.refused("empty"))

    # @mara verifies REQ-COMMAND-LIST
    def test_list_stops_at_the_first_failure(self):
        self.assertEqual(self.call("steps").returncode, 3)
        self.assertTrue(os.path.exists("one"))
        self.assertFalse(os.path.exists("two"))

    # @mara verifies REQ-TASK-ENV
    def test_environment(self):
        outer = {**os.environ, "DEV_TEST": "from the caller"}
        self.assertEqual(self.shown("short", env=outer)[2]["DEV_TEST"], "from the caller")
        self.assertEqual(self.shown("env", env=outer)[2]["DEV_TEST"], "from dev.toml")
        self.assertEqual(self.call("tool").stdout, "found\n")
        self.assertEqual(self.shown("pwd", env={**os.environ, "PWD": "wrong"})[1:], [os.path.join(self.root, "sub"), {"DEV_TEST": None, "PWD": os.path.join(self.root, "sub")}])

    # @mara verifies REQ-SHARED-ENV
    def test_shared_environment(self):
        show = "run = '''sh -c 'echo $0 $A $B $C' {}'''\n"
        # The place of [env] in the file does not matter.
        pathlib.Path("dev.toml").write_text(
            "format = 1\n[task.needed]\n" + show.format("needed")
            + "[task.x]\n" + show.format("x") + 'needs = ["needed"]\nenv = { B = "task", C = "task" }\n'
            + '[task.x.variant.v]\nenv = { C = "variant" }\n'
            + f'[task.tool]\nrun = "tool"\n[env]\nA = "shared"\nB = "shared"\nC = "shared"\nPATH = "{self.root}/tools:{os.environ["PATH"]}"\n'
        )
        outer = {**os.environ, "A": "caller"}
        self.assertEqual(self.call("x", env=outer).stdout, "needed shared shared shared\nx shared task task\n")
        self.assertEqual(self.call("x", "--variant", "v", env=outer).stdout, "needed shared shared shared\nx shared task variant\n")
        self.assertEqual(self.call("tool").stdout, "found\n")

    # @mara verifies REQ-TASK-ENV
    def test_inherited_environment_keeps_every_byte(self):
        outer = {**os.environb, b"DEV_BYTES": b"a\xffb"}
        ran = subprocess.run([self.dev, "bytes"], env=outer, capture_output=True)
        self.assertEqual(ran.stdout, b"a\xffb\n")
        # The program of the next command is found on the PATH of `dev` again.
        self.assertEqual(self.call("tools").returncode, 127)

    # @mara verifies REQ-TASK-CWD
    def test_directory(self):
        for start in (".", "sub/deep"):
            with self.subTest(start):
                self.assertEqual(self.shown("short", cwd=start)[1:], [self.root, {"DEV_TEST": None, "PWD": self.root}])
                self.assertEqual(self.shown("cwd", cwd=start)[1], os.path.join(self.root, "sub"))

    # @mara verifies REQ-EXIT-STATUS
    def test_command_that_cannot_start(self):
        os.makedirs("closed", mode=0, exist_ok=True)
        self.addCleanup(os.chmod, "closed", 0o700)
        pathlib.Path("script").write_text("#!/no/such/interpreter\n")
        os.chmod("script", 0o755)
        cases = (("gone", 127, "missing"), ("plain", 126, "show.py"), ("closed", 126, "closed"), ("script", 126, "interpreter"))
        for task, status, name in cases:
            ran = self.call(task)
            self.assertEqual(ran.returncode, status)
            self.assertIn(name, ran.stderr)

    # @mara verifies REQ-EXIT-STATUS
    def test_missing_program_is_not_taken_for_a_missing_interpreter(self):
        os.symlink("nowhere", "script")
        self.addCleanup(os.unlink, "script")
        self.assertEqual(self.call("script").returncode, 127)
        # The system does not look in the current directory without a PATH, nor in a directory named by other bytes.
        pathlib.Path("tool").write_text("")
        self.addCleanup(os.unlink, "tool")
        for path in ({}, {b"PATH": b"bad\xff"}):
            ran = subprocess.run([self.dev, "tools"], env=path, capture_output=True)
            self.assertEqual((ran.returncode, b"cannot find the program" in ran.stderr), (127, True))

    # @mara verifies REQ-CONFIG-VALID
    def test_invalid_file_starts_nothing(self):
        text = pathlib.Path("dev.toml").read_text()
        pathlib.Path("dev.toml").write_text(text + "\n[task.last]\nrun = 'true'\ncolour = 'red'\n")
        self.assertIn("colour", self.refused("steps"))

    # @mara verifies REQ-CONFIG-VALID
    def test_pipe_is_not_read(self):
        os.unlink("dev.toml")
        os.symlink("/dev/stdin", "dev.toml")
        ran = subprocess.run([self.dev, "steps"], input=TASKS, capture_output=True, text=True, timeout=10)
        self.assertEqual(ran.returncode, 2)
        self.assertIn("not a regular file", ran.stderr)
