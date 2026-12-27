"""Checks what `--plan` shows of a call, and that it starts nothing."""
import json
import os
import pathlib
import shlex
import subprocess

from support import DevTest

TASKS = """format = 1

[task.show]
run = "printf '%s\\\\n' 'a b' {args} last"

[task.leaves]
run = ["touch one", "touch two"]

[task.build]
run = "touch built"
env = { A = "task", B = "it's here" }
cwd = "sub"
weight = "light"

[task.build.variant.release]
args = ["--release"]
env = { A = "last value" }
needs = ["leaves"]
weight = "exclusive"

[task.build.variant.other]
cwd = "two words"

[task.both]
needs = ["leaves", { task = "build", variant = "release" }]

[task.all]
run = "echo all"
needs = ["both", "show"]
"""


class Plan(DevTest):
    def setUp(self):
        self.root = os.path.realpath(self.dir.name)
        self.repository(self.root, TASKS)
        os.makedirs("sub", exist_ok=True)

    def shown(self, *words, **options):
        ran = self.call(*words, **options)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        return ran.stdout

    def steps(self, *words):
        shown = self.shown(*words, "--plan", "--json")
        self.assertEqual(shown.count("\n"), 1)
        plan = json.loads(shown)
        self.assertEqual(list(plan), ["steps"])
        return plan["steps"]

    def step(self, task, run, variant=None, env=None, cwd=None, weight="shared", after=()):
        folder = os.path.join(self.root, cwd) if cwd else self.root
        return {"task": task, "variant": variant, "run": run, "env": env or {}, "cwd": folder, "weight": weight, "after": list(after)}

    def refused(self, *words):
        ran = self.call(*words)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""))
        return ran.stderr

    # @mara verifies REQ-PLAN
    def test_plan_keeps_the_exact_words(self):
        words = ["x y", "", "it's", "$HOME", "ü"]
        self.assertEqual(self.steps("show", *words), [self.step("show", [["printf", "%s\\n", "a b", *words, "last"]])])
        lines = self.shown("show", "--plan", *words).splitlines()
        self.assertEqual([lines[0], lines[1], lines[3]], ["show", f"  cwd: {shlex.quote(self.root)}", "  weight: shared"])
        command = lines[2].removeprefix("  run: ")
        self.assertEqual(shlex.split(command), ["printf", "%s\\n", "a b", *words, "last"])
        copied = subprocess.run(command, shell=True, capture_output=True, text=True).stdout
        self.assertEqual(copied, self.shown("show", *words))

    # @mara verifies REQ-PLAN
    def test_plan_holds_needs_and_groups(self):
        leaves = self.step("leaves", [["touch", "one"], ["touch", "two"]])
        env = {"A": "last value", "B": "it's here"}
        release = self.step("build", [["touch", "built", "--release"]], "release", env, "sub", "exclusive", [0])
        self.assertEqual(self.steps("all"), [
            leaves,
            release,
            self.step("both", [], weight=None, after=[0, 1]),
            self.step("show", [["printf", "%s\\n", "a b", "last"]]),
            self.step("all", [["echo", "all"]], after=[2, 3]),
        ])
        self.assertEqual(self.shown("all", "--plan"), f"""leaves
  cwd: {shlex.quote(self.root)}
  run: touch one
  run: touch two
  weight: shared
build --variant release
  needs: leaves
  cwd: {shlex.quote(self.root + "/sub")}
  env: A='last value'
  env: B='it'\\''s here'
  run: touch built --release
  weight: exclusive
show
  cwd: {shlex.quote(self.root)}
  run: printf '%s\\n' 'a b' last
  weight: shared
all
  needs: both, show
  cwd: {shlex.quote(self.root)}
  run: echo all
  weight: shared
""")

    # @mara verifies REQ-PLAN
    def test_plan_of_several_variants(self):
        found = self.steps("build", "--variant", "other,release")
        self.assertEqual([(step["task"], step["variant"], step["after"]) for step in found], [
            ("build", "other", []), ("leaves", None, []), ("build", "release", [1]),
        ])

    # @mara verifies REQ-PLAN
    def test_plan_shows_variables_and_directory(self):
        self.assertEqual(self.steps("build"), [self.step("build", [["touch", "built"]], env={"A": "task", "B": "it's here"}, cwd="sub", weight="light")])
        # The directory is that of a run, wherever the call starts.
        self.assertIn(f"  cwd: {shlex.quote(self.root + '/sub')}\n", self.shown("build", "--plan", cwd="sub"))
        self.assertIn(f"  cwd: {shlex.quote(self.root + '/two words')}\n", self.shown("build", "--variant", "other", "--plan"))

    # @mara verifies REQ-PLAN
    def test_plan_starts_nothing(self):
        berth = pathlib.Path("bin/berth")
        berth.parent.mkdir()
        berth.write_text(f"#!/bin/sh\ntouch {shlex.quote(self.root)}/queued\n")
        berth.chmod(0o755)
        environment = {**os.environ, "PATH": f"{self.root}/bin:{os.environ['PATH']}"}
        before = sorted(pathlib.Path().rglob("*"))
        for flags in (["--plan"], ["--plan", "--json"]):
            with self.subTest(flags):
                self.assertIn("touch", self.shown("both", *flags, env=environment))
                self.assertEqual(sorted(pathlib.Path().rglob("*")), before)
        # The same call without the flag does start Berth.
        self.shown("leaves", env=environment)
        self.assertTrue(os.path.exists("queued"))

    # @mara verifies REQ-PLAN
    def test_refused_call_has_no_plan(self):
        for words in (["gone"], ["both", "x"], ["leaves", "x"], ["build", "--variant", "gone"], ["build", "--variant", "other,release", "x"]):
            with self.subTest(words):
                error = self.refused(*words)
                self.assertEqual(self.refused(*words, "--plan"), error)
                self.assertEqual(self.refused(*words, "--json", "--plan"), error)
        for command in ("setup", "list"):
            self.assertIn(f"Call: dev {command}", self.refused(command, "--plan"))

    # @mara verifies REQ-PLAN
    def test_unknown_flag_keeps_the_flags_of_the_plan(self):
        def suggested(*words):
            error = self.refused(*words).strip()
            call = error.split("task: dev ")[1]
            return error.split(".")[0], call, json.loads(self.shown(*shlex.split(call))) if "--plan --json" in call else self.shown(*shlex.split(call))

        # Without --plan, --json is no flag of dev.
        self.assertEqual(suggested("show", "--json", "x"), ("dev: unknown flag --json", "show -- --json x", "a b\n--json\nx\nlast\n"))
        self.assertEqual(suggested("show", "--json", "--", "--plan")[1], "show -- --json --plan")
        flag, call, plan = suggested("show", "--json", "--fast", "--plan")
        self.assertEqual((flag, call), ("dev: unknown flag --fast", "show --plan --json -- --fast"))
        self.assertEqual(plan["steps"][0]["run"], [["printf", "%s\\n", "a b", "--fast", "last"]])
        self.assertEqual(suggested("build", "--fast", "--plan", "--variant=other")[1], "build --variant other --plan -- --fast")

    # @mara verifies REQ-PLAN
    def test_flags_after_two_dashes_belong_to_the_task(self):
        self.assertEqual(self.shown("show", "--", "--plan", "--json"), "a b\n--plan\n--json\nlast\n")
        shown = self.shown("show", "--plan", "--", "--json", "--plan")
        self.assertIn("  run: printf '%s\\n' 'a b' --json --plan last\n", shown)

    # @mara verifies REQ-PLAN
    def test_help_describes_the_plan(self):
        shown = self.shown("--help")
        self.assertIn("dev TASK --plan [--json]", shown)
        self.assertIn("  dev build --variant release --plan\n", shown)
