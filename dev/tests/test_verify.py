"""Checks `dev verify`: its verification sets, plans, arguments and failures."""
import json
import os
import pathlib
import shlex

from support import DevTest, git

# Each step logs this token, so execution can be compared with a plan without relying on order.
TOKENS = {
    (None, "prep", None): "root-prep",
    (None, "lint", None): "root-lint",
    (None, "suite", "unit"): "suite-unit",
    (None, "suite", "e2e"): "suite-e2e",
    ("server", "api", None): "server-api",
    ("server", "test", None): "server-test",
    ("server", "test", "slow"): "server-test-slow",
    ("web", "test", None): "web-test",
}
STANDARD = {
    (None, "prep", None),
    (None, "lint", None),
    (None, "suite", "unit"),
    ("server", "api", None),
    ("server", "test", None),
}
FULL = STANDARD | {
    (None, "suite", "e2e"),
    ("server", "test", "slow"),
    ("web", "test", None),
}


class Verify(DevTest):
    def setUp(self):
        self.root = os.path.realpath(os.path.join(self.dir.name, self._testMethodName))
        os.makedirs(self.root, exist_ok=True)
        git("init", "-q", cwd=self.root)
        os.chdir(self.root)
        self.log = os.path.join(self.root, "log")
        self.say = os.path.join(self.root, "say")
        pathlib.Path(self.say).write_text(
            "#!/bin/sh\n"
            f"printf '%s\\n' \"$1\" >> {shlex.quote(self.log)}\n"
            "if [ $# -gt 1 ]; then exit \"$2\"; fi\n"
            "exit 0\n"
        )

    def command(self, token, status=None):
        words = ["sh", shlex.quote(self.say), token]
        if status is not None:
            words.append(str(status))
        return " ".join(words)

    def write_root(self, body):
        pathlib.Path(self.root, "dev.toml").write_text("format = 1\n\n" + body)

    def write_project(self, name, body):
        folder = pathlib.Path(self.root, name)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "dev.toml").write_text("format = 1\n\n" + body)

    def reset_log(self):
        if os.path.exists(self.log):
            os.unlink(self.log)

    def ran(self):
        if not os.path.exists(self.log):
            return []
        return pathlib.Path(self.log).read_text().splitlines()

    def assert_refused(self, *words, **options):
        self.reset_log()
        ran = self.call(*words, **options)
        self.assertEqual(ran.returncode, 2, f"{words}: {ran.stderr}")
        self.assertFalse(os.path.exists(self.log), f"{words} started commands")
        self.assertTrue(ran.stderr.strip(), f"{words} printed no error")
        return ran.stderr

    def basic_fixture(self, verify=""):
        body = (
            f'[task.one]\nrun = "{self.command("one")}"\n\n'
            f'[task.two]\nrun = "{self.command("two")}"\n'
        )
        if verify:
            body += "\n" + verify
        self.write_root(body)

    def grouped_fixture(self, additional="full"):
        verify = (
            '[verify]\n'
            'checks = ["lint", { task = "suite", variant = "unit" }, { project = "server", task = "test" }]\n'
        )
        if additional == "full":
            verify += (
                'additional = [{ task = "suite", variant = "e2e" }, '
                '{ project = "server", task = "test", variant = "slow" }, '
                '{ project = "web", task = "test" }]\n'
            )
        elif additional == "empty":
            verify += "additional = []\n"
        self.write_root(f'''
[task.prep]
run = "{self.command("root-prep")}"

[task.lint]
run = "{self.command("root-lint")}"
needs = ["prep"]

[task.suite]
run = "{self.command("suite")}"
needs = ["prep"]

[task.suite.variant.unit]
run = "{self.command("suite-unit")}"

[task.suite.variant.e2e]
run = "{self.command("suite-e2e")}"

{verify}''')
        self.write_project("server", f'''
[task.api]
run = "{self.command("server-api")}"

[task.test]
run = "{self.command("server-test")}"
needs = ["api", {{ root = true, task = "prep" }}]

[task.test.variant.slow]
run = "{self.command("server-test-slow")}"
''')
        self.write_project("web", f'''
[task.test]
run = "{self.command("web-test")}"
needs = [{{ root = true, task = "prep" }}]
''')

    def plan_text(self, *words):
        self.reset_log()
        ran = self.call(*words, "--plan")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertFalse(os.path.exists(self.log), "a plan started a command")
        return ran.stdout

    def plan_steps(self, *words):
        self.reset_log()
        ran = self.call(*words, "--plan", "--json")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertFalse(os.path.exists(self.log), "a plan started a command")
        plan = json.loads(ran.stdout)
        self.assertIn("steps", plan)
        return plan["steps"]

    @staticmethod
    def command_steps(steps):
        return [step for step in steps if step.get("run")]

    def identities(self, steps):
        return [(step.get("project"), step["task"], step.get("variant")) for step in self.command_steps(steps)]

    def plan_tokens(self, steps):
        return [step["run"][-1][-1] for step in self.command_steps(steps)]

    def assert_plan(self, steps, expected):
        identities = self.identities(steps)
        self.assertEqual(len(identities), len(set(identities)), f"duplicate steps: {identities}")
        self.assertEqual(set(identities), set(expected), f"steps: {identities}")
        tokens = self.plan_tokens(steps)
        self.assertCountEqual(tokens, [TOKENS[ident] for ident in expected])
        self.assertEqual(len(tokens), len(set(tokens)), f"duplicate commands: {tokens}")

    def assert_dependencies(self, steps, edges):
        places = {(step.get("project"), step["task"], step.get("variant")): index for index, step in enumerate(steps)}
        for index, step in enumerate(steps):
            for after in step.get("after", []):
                self.assertLess(after, index, f"{step} depends on a later step")
        for before, after in edges:
            self.assertIn(before, places)
            self.assertIn(after, places)
            self.assertIn(places[before], steps[places[after]].get("after", []), f"{after} does not depend on {before}")

    def assert_plan_text(self, text, expected):
        for ident in expected:
            self.assertIn(TOKENS[ident], text)
        for ident in set(TOKENS) - set(expected):
            self.assertNotIn(TOKENS[ident], text)
        self.assertIn("needs:", text)

    def run_verify(self, *words, env=None):
        self.reset_log()
        ran = self.call("verify", *words, env=env)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return sorted(self.ran())

    # @mara verifies REQ-VERIFY
    def test_help_works_outside_a_repository(self):
        outside = os.path.join(self.dir.name, "outside-" + self._testMethodName)
        os.makedirs(outside, exist_ok=True)
        general = self.call("--help", cwd=outside)
        self.assertEqual(general.returncode, 0, general.stderr)
        self.assertIn("dev verify", general.stdout)
        shown = self.call("verify", "--help", cwd=outside)
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn("verify", shown.stdout)
        self.assertIn("Usage:", shown.stdout)
        self.assertIn("--full", shown.stdout)

    # @mara verifies REQ-VERIFY-PLAN
    def test_refuses_missing_or_invalid_verify_sets(self):
        cases = (
            ("missing section", "", ("verify",)),
            ("absent checks", "[verify]\n", ("verify",)),
            ("empty checks", "[verify]\nchecks = []\n", ("verify",)),
            ("unknown field", '[verify]\nchecks = ["one"]\nextra = []\n', ("verify",)),
            ("unknown variant", '[verify]\nchecks = [{task = "one", variant = "bad"}]\n', ("verify",)),
            ("unknown check", '[verify]\nchecks = ["missing"]\n', ("verify",)),
            ("unknown check in plan", '[verify]\nchecks = ["missing"]\n', ("verify", "--plan")),
            ("unknown additional on standard", '[verify]\nchecks = ["one"]\nadditional = ["missing"]\n', ("verify",)),
        )
        for name, section, words in cases:
            with self.subTest(name):
                self.basic_fixture(section)
                self.assert_refused(*words)
        with self.subTest("project-local [verify]"):
            self.basic_fixture('[verify]\nchecks = ["one"]\n')
            self.write_project("server", f'[task.local]\nrun = "{self.command("local")}"\n\n[verify]\nchecks = ["local"]\n')
            self.assert_refused("verify")

    # @mara verifies REQ-VERIFY
    def test_refuses_bad_verify_arguments(self):
        self.basic_fixture('[verify]\nchecks = ["one"]\n')
        cases = (
            ("json without plan", ("verify", "--json")),
            ("full json without plan", ("verify", "--full", "--json")),
            ("unknown switch", ("verify", "--nope")),
            ("positional", ("verify", "one")),
            ("positional after dashes", ("verify", "--", "one")),
            ("repeated flag", ("verify", "--full", "--full")),
            ("repeated fresh", ("verify", "--fresh", "--fresh")),
            ("fresh json without plan", ("verify", "--fresh", "--json")),
            ("variant switch", ("verify", "--variant", "x")),
        )
        for name, words in cases:
            with self.subTest(name):
                self.assert_refused(*words)

    # @mara verifies REQ-RELEASE-PUBLISH-TASKS
    # @mara verifies REQ-VERIFY-PLAN
    def test_refuses_a_release_publish_task_before_running_its_prerequisite(self):
        self.basic_fixture("""
[release]
tag = "v{version}"
version = { file = "VERSION", line = "{version}" }
publish = { task = "ship" }

[task.ship]
needs = ["one"]
run = "echo ship"

[verify]
checks = ["ship"]
""")
        path = pathlib.Path(self.root, "dev.toml")
        config = path.read_text()
        for targets in ('checks = ["ship"]', 'checks = ["two"]\nadditional = ["ship"]'):
            path.write_text(config.replace('checks = ["ship"]', targets))
            for flags in ((), ("--plan",), ("--full",), ("--full", "--plan", "--json")):
                with self.subTest(targets=targets, flags=flags):
                    self.assertIn("only as part of a release", self.assert_refused("verify", *flags))

    # @mara verifies REQ-RESERVED-NAMES
    def test_refuses_task_named_verify(self):
        sections = (
            f'[task]\nverify = "{self.command("verify-task")}"\none = "{self.command("one")}"\n\n[verify]\nchecks = ["one"]\n',
            f'[task.verify]\nrun = "{self.command("verify-task")}"\n\n[task.one]\nrun = "{self.command("one")}"\n\n[verify]\nchecks = ["one"]\n',
        )
        for index, body in enumerate(sections):
            for words in (("list",), ("verify",)):
                with self.subTest(section=index, words=words):
                    self.write_root(body)
                    self.assert_refused(*words)

    # @mara verifies REQ-VERIFY
    # @mara verifies REQ-VERIFY-PLAN
    def test_plans_and_runs_grouped_checks_with_shared_prerequisites(self):
        self.grouped_fixture("full")
        standard_edges = (
            ((None, "prep", None), (None, "lint", None)),
            ((None, "prep", None), (None, "suite", "unit")),
            (("server", "api", None), ("server", "test", None)),
            ((None, "prep", None), ("server", "test", None)),
        )
        full_edges = standard_edges + (
            ((None, "prep", None), (None, "suite", "e2e")),
            (("server", "api", None), ("server", "test", "slow")),
            ((None, "prep", None), ("server", "test", "slow")),
            ((None, "prep", None), ("web", "test", None)),
        )
        plans = {}
        cases = (
            ("standard", ("verify",), STANDARD, standard_edges),
            ("full", ("verify", "--full"), FULL, full_edges),
        )
        for name, words, expected, edges in cases:
            with self.subTest(name=name, kind="text"):
                self.assert_plan_text(self.plan_text(*words), expected)
            with self.subTest(name=name, kind="json"):
                steps = self.plan_steps(*words)
                self.assert_plan(steps, expected)
                self.assert_dependencies(steps, edges)
                plans[name] = steps

        with self.subTest(run="standard with CI"):
            ran = self.run_verify(env={**os.environ, "CI": "true"})
            self.assertEqual(ran, sorted(self.plan_tokens(plans["standard"])))
            self.assertEqual(ran, sorted(TOKENS[ident] for ident in STANDARD))
            self.assertEqual(len(ran), len(set(ran)))
            for ident in FULL - STANDARD:
                self.assertNotIn(TOKENS[ident], ran)

        with self.subTest(run="full without CI"):
            env = {name: value for name, value in os.environ.items() if name != "CI"}
            ran = self.run_verify("--full", env=env)
            self.assertEqual(ran, sorted(self.plan_tokens(plans["full"])))
            self.assertEqual(ran, sorted(TOKENS[ident] for ident in FULL))
            self.assertEqual(len(ran), len(set(ran)))

    # @mara verifies REQ-VERIFY-PLAN
    def test_shared_group_and_direct_reference_run_the_same_command_once(self):
        self.basic_fixture('[task.group]\nneeds = ["one", "two"]\n[verify]\nchecks = ["group", "one"]\n')
        self.assertEqual(self.run_verify(), ["one", "two"])
        self.assertEqual(self.plan_steps("verify", "--full"), self.plan_steps("verify"))

    # @mara verifies REQ-VERIFY
    def test_without_additional_standard_and_full_match(self):
        for variant in ("absent", "empty"):
            with self.subTest(variant):
                self.grouped_fixture(variant)
                self.assertEqual(self.plan_text("verify"), self.plan_text("verify", "--full"))
                steps = self.plan_steps("verify")
                self.assertEqual(steps, self.plan_steps("verify", "--full"))
                self.assert_plan(steps, STANDARD)
                first = self.run_verify()
                second = self.run_verify("--full")
                self.assertEqual(first, second)
                self.assertEqual(first, sorted(TOKENS[ident] for ident in STANDARD))
                self.assertEqual(len(first), len(set(first)))

    # @mara verifies REQ-VERIFY-PLAN
    def test_failure_status_propagates_and_skips_dependents(self):
        self.write_root(f'''
[task.fail]
run = "{self.command("fail", 7)}"

[task.dependent]
run = "{self.command("dependent")}"
needs = ["fail"]

[verify]
checks = ["dependent"]
''')
        self.reset_log()
        ran = self.call("verify")
        self.assertEqual(ran.returncode, 1, ran.stderr)
        self.assertIn("fail: failed with status 7", ran.stderr)
        self.assertIn("dependent: skipped", ran.stderr)
        self.assertEqual(self.ran(), ["fail"])
