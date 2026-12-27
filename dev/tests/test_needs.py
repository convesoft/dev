"""Checks the order of steps, groups and their results."""
import os
import pathlib

from support import DevTest

# Every task writes its name to the file `log`, so the order is visible.
TASKS = """format = 1

[task]
base = "sh say base"
bad = "sh say bad 4"

[task.left]
run = "sh say left"
needs = ["base"]

[task.right]
run = "sh say right"
needs = ["base", { task = "gen", variant = "x" }]

[task.gen]
run = "sh say gen"

[task.gen.variant.x]
args = ["x"]

[task.gen.variant.y]
args = ["y"]

[task.top]
run = "sh say top"
needs = ["left", "right"]

[task.top.variant.y]
args = ["y"]

[task.after]
run = "sh say after"
needs = ["bad"]

[task.checks]
needs = ["bad", "after", "inner", "base"]

[task.inner]
needs = ["left", "after"]

[task.last]
run = "sh say last"
needs = ["inner"]

[task.good]
needs = ["left", { task = "gen", variant = "y" }]

[task.choice]
run = "sh say choice"
needs = ["base"]

[task.choice.variant.alone]
needs = []

[task.handles]
run = "sh handle"

[task.signalled]
needs = ["bad", "handles"]

[task.both]
needs = [{ task = "gen", variant = "x" }, { task = "gen", variant = "y" }, "gen"]

[task.one]
needs = ["bad"]
"""

SAY = """echo "$@" >>log
case $1 in bad) exit "$2";; esac"""


class Needs(DevTest):
    def setUp(self):
        self.repository(self.dir.name, TASKS)
        pathlib.Path("say").write_text(SAY)
        pathlib.Path("handle").write_text("trap 'exit 0' TERM; read -r _ _ _ dev _ </proc/$PPID/stat; kill -TERM $dev; while :; do sleep .05; done")

    def order(self, *words, status=0):
        """Runs `dev` and returns what ran, in order, and the lines about results. Without a settings file, one step runs at a time."""
        pathlib.Path("log").write_text("")
        ran = self.call(*words)
        self.assertEqual((ran.returncode, ran.stdout), (status, ""), ran.stderr)
        results = [line for line in ran.stderr.splitlines() if not line.endswith(": started")]
        return pathlib.Path("log").read_text().splitlines(), results

    def assert_top_order(self, ran, top):
        """Each step ran once and after what it needs. `gen x` needs nothing, so it can run before or after `left`."""
        self.assertEqual(sorted(ran), sorted(["base", "left", "gen x", "right", top]))
        for first, then in (("base", "left"), ("base", "right"), ("gen x", "right"), ("left", top), ("right", top)):
            self.assertLess(ran.index(first), ran.index(then), ran)

    # @mara verifies REQ-NEEDS
    # @mara verifies REQ-NEEDS-ONCE
    def test_needs_run_first_and_once(self):
        ran, results = self.order("top")
        self.assert_top_order(ran, "top")
        self.assertEqual(results[2], "dev: gen --variant x: passed")
        self.assertEqual(len(results), 5)
        self.assertEqual(self.order("both")[0], ["gen x", "gen y", "gen"])

    # @mara verifies REQ-VARIANT-LOCAL
    # @mara verifies REQ-ARGUMENTS-ONE-STEP
    def test_variant_and_arguments_reach_only_the_called_task(self):
        ran, _ = self.order("top", "--variant", "y", "arg")
        self.assert_top_order(ran, "top y arg")
        self.assertEqual(self.order("choice")[0], ["base", "choice"])
        self.assertEqual(self.order("choice", "--variant", "alone")[0], ["choice"])

    # @mara verifies REQ-GROUP-FAILURE
    def test_failure_skips_only_what_needs_it(self):
        ran, results = self.order("checks", status=1)
        self.assertEqual(ran, ["bad 4", "base", "left"])
        self.assertEqual(
            results,
            ["dev: bad: failed with status 4", "dev: after: skipped", "dev: base: passed", "dev: left: passed"],
        )
        ran, results = self.order("last", status=1)
        self.assertEqual(results[-1], "dev: last: skipped")
        self.assertEqual(len(self.order("good")[1]), 3)
        self.assertEqual(self.order("one", status=4), (["bad 4"], []))

    # @mara verifies REQ-GROUP-FAILURE
    # @mara verifies REQ-SIGNALS
    def test_handled_signal_does_not_hide_a_failure(self):
        ran, results = self.order("signalled", status=143)
        self.assertEqual(results, ["dev: bad: failed with status 4", "dev: handles: passed"])

    # @mara verifies REQ-GROUP-ARGUMENTS
    # @mara verifies REQ-ARGUMENTS-ONE-STEP
    def test_group_refuses_arguments(self):
        ran = self.call("good", "x")
        self.assertEqual((ran.returncode, ran.stdout), (2, ""))
        self.assertIn("dev left, dev gen --variant y", ran.stderr)
        self.assertFalse(os.path.exists("log"))

    # @mara verifies REQ-CONFIG-VALID
    def test_needs_that_cannot_run_make_the_file_invalid(self):
        cases = {
            '[task.a]\nneeds = ["b"]': "a needs b",
            '[task.a]\nneeds = [{ task = "gen", variant = "z" }]': "gen --variant z",
            '[task.a]\nneeds = ["c"]\n[task.c.variant.v]\nrun = "true"': 'variant = "v"',
            '[task.a]\nneeds = ["b"]\n[task.b]\nneeds = ["a"]': "a, which needs b, which needs a",
            '[task.a]\nrun = "true"\n[task.a.variant.v]\nneeds = [{ task = "a", variant = "v" }]': "cycle",
        }
        # The first name is only spelled like a step that exists.
        cases['[task.a]\nneeds = ["gen --variant x"]'] = "no such task"
        chain = [f'[task.t{i}]\nneeds = ["t{i + 1}"]' for i in range(9000)]
        for name, tasks in (("down", chain), ("up", chain[::-1])):
            cases["\n".join([*tasks, "[task.t9000]", f'run = "echo {name}"'])] = "more than 100"
        cases["\n".join([*chain, "[task.t9000]", 'needs = ["t0"]'])] = "more than 100"
        for text, expected in cases.items():
            with self.subTest(expected):
                pathlib.Path("dev.toml").write_text(TASKS + text + "\n")
                ran = self.call("base")
                self.assertEqual(ran.returncode, 2)
                self.assertIn(expected, ran.stderr)
                self.assertFalse(os.path.exists("log"))

    # @mara verifies REQ-LONG-RUNNING
    def test_needs_refuse_a_long_running_task(self):
        serve = '[task.serve]\nrun = "sh say serve"\nweight = "long_running"\nneeds = ["base"]\n'
        watch = '[task.gen.variant.watch]\nweight = "long_running"\n'
        quick = '[task.serve.variant.quick]\nweight = "light"\n[task.serve.variant.other]\nargs = ["x"]\n'
        cases = {
            # The file can declare the task before or after the one that needs it.
            serve + '[task.a]\nneeds = ["serve"]': "a needs serve, which is long_running",
            '[task.a]\nneeds = ["serve"]\n' + serve: "a needs serve, which is long_running",
            watch + '[task.a]\nneeds = [{ task = "gen", variant = "watch" }]': "a needs gen --variant watch, which is long_running",
            # A variant keeps the weight of its task.
            serve + quick + '[task.a]\nneeds = [{ task = "serve", variant = "other" }]': "a needs serve --variant other, which",
            serve + '[task.a]\nrun = "true"\nvariant.v.needs = ["serve"]': "a --variant v needs serve, which",
        }
        for text, expected in cases.items():
            with self.subTest(text):
                pathlib.Path("dev.toml").write_text(TASKS + text + "\n")
                ran = self.call("base")
                self.assertEqual(ran.returncode, 2)
                self.assertIn(expected, ran.stderr)
                self.assertIn("Remove it from needs", ran.stderr)
                self.assertFalse(os.path.exists("log"))
        # The task itself can have needs, and a variant with another weight can be one.
        pathlib.Path("dev.toml").write_text(TASKS + serve + quick + '[task.a]\nneeds = [{ task = "serve", variant = "quick" }]\n')
        self.assertEqual(self.order("serve")[0], ["base", "serve"])
        self.assertEqual(self.order("a")[0], ["base", "serve"])
