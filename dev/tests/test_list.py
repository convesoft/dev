"""Checks what `dev` says about a repository and about itself."""
import json
import os
import pathlib
import subprocess

from support import DevTest

TASKS = """format = 1

[task]
short = "cargo fmt 'two words'"

[task.build]
run = "cargo build"
args = ["--locked"]
weight = "exclusive"

[task.build.variant.release]
args = ["--release"]
needs = ["short"]

[task.build.variant.wasm32]
run = ["cargo build --target wasm32", "wasm-opt {args} out.wasm"]
args = ["-O"]
weight = "light"

[task.only.variant."a$b"]
run = "true"

[task.checks]
needs = ["short", { task = "build", variant = "release" }]
"""


def step(run, needs=(), weight="shared", affected=()):
    return {"run": run, "affected": [list(command) for command in affected], "needs": [{"task": task, "variant": variant} for task, variant in needs], "weight": weight, "env": {}, "cwd": None}


EXPECTED = [
    {"name": "short", **step([["cargo", "fmt", "two words"]]), "variants": []},
    {
        "name": "build",
        **step([["cargo", "build", "--locked"]], weight="exclusive"),
        "variants": [
            {"name": "release", **step([["cargo", "build", "--locked", "--release"]], [("short", None)], "exclusive")},
            {
                "name": "wasm32",
                **step([["cargo", "build", "--target", "wasm32"], ["wasm-opt", "-O", "{args}", "out.wasm"]], weight="light"),
            },
        ],
    },
    {"name": "only", **step([], weight=None), "variants": [{"name": "a$b", **step([["true"]])}]},
    {"name": "checks", **step([], [("short", None), ("build", "release")], None), "variants": []},
]

TEXT = """short
  run: cargo fmt 'two words'
  weight: shared
build
  run: cargo build --locked
  weight: exclusive
  --variant release
    needs: short
    run: cargo build --locked --release
    weight: exclusive
  --variant wasm32
    run: cargo build --target wasm32
    run: wasm-opt -O {args} out.wasm
    weight: light
only
  --variant 'a$b'
    run: true
    weight: shared
checks
  needs: short, build --variant release
"""


class List(DevTest):
    def setUp(self):
        self.repository(self.dir.name, TASKS)

    def shown(self, *words, **options):
        ran = self.call(*words, **options)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        return ran.stdout

    # @mara verifies REQ-LIST
    def test_list_holds_every_task_and_variant(self):
        self.assertEqual(json.loads(self.shown("list", "--json")), {"tasks": EXPECTED})
        self.assertEqual(self.shown("list"), TEXT)
        pathlib.Path("dev.toml").write_text("format = 1\n")
        self.assertEqual(json.loads(self.shown("list", "--json")), {"tasks": []})
        self.assertIn("no tasks", self.shown("list"))

    # @mara verifies REQ-LONG-RUNNING
    def test_list_shows_a_long_running_task_and_variant(self):
        pathlib.Path("dev.toml").write_text("""format = 1
[task.serve]
run = "a"
weight = "long_running"
[task.build]
run = "b"
variant.watch.weight = "long_running"
""")
        serve, build = json.loads(self.shown("list", "--json"))["tasks"]
        weights = (serve["weight"], build["weight"], build["variants"][0]["weight"])
        self.assertEqual(weights, ("long_running", "shared", "long_running"))

    # @mara verifies REQ-LIST
    def test_list_shows_the_variables_and_the_directory_of_each_command(self):
        pathlib.Path("dev.toml").write_text("""format = 1
[task.x]
run = "echo {args} {args}x"
cwd = "a dir"
env = { MODE = "fast", FLAGS = "it's", EMPTY = "" }
[task.x.variant.same]
args = ["1"]
[task.x.variant.other]
cwd = "web/app"
env = { MODE = "slow", MORE = "1" }
[task.only]
cwd = "sub"
env = { A = "1" }
[task.only.variant.v]
run = "true"
env = { B = "2" }
[task.group]
needs = ["x"]
cwd = "sub"
env = { A = "1" }
""")
        env = {"MODE": "fast", "FLAGS": "it's", "EMPTY": ""}
        shown = {}
        for task in json.loads(self.shown("list", "--json"))["tasks"]:
            shown[task["name"]] = (task["env"], task["cwd"])
            for variant in task["variants"]:
                shown[task["name"], variant["name"]] = (variant["env"], variant["cwd"])
        self.assertEqual(shown, {
            "x": (env, "a dir"),
            ("x", "same"): (env, "a dir"),
            ("x", "other"): ({**env, "MODE": "slow", "MORE": "1"}, "web/app"),
            # Without a command, nothing gets the variables or runs in the directory.
            "only": ({}, None),
            ("only", "v"): ({"A": "1", "B": "2"}, "sub"),
            "group": ({}, None),
        })
        text = r"""x
  run: echo {args} '{args}x'
  weight: shared
  cwd: 'a dir'
  env: MODE=fast
  env: FLAGS='it'\''s'
  env: EMPTY=''
  --variant same
    run: echo 1 {args} '{args}x'
    weight: shared
    cwd: 'a dir'
    env: MODE=fast
    env: FLAGS='it'\''s'
    env: EMPTY=''
  --variant other
    run: echo {args} '{args}x'
    weight: shared
    cwd: web/app
    env: MODE=slow
    env: FLAGS='it'\''s'
    env: EMPTY=''
    env: MORE=1
"""
        self.assertIn(text, self.shown("x", "--help"))
        self.assertEqual(self.shown("list"), text + """only
  --variant v
    run: true
    weight: shared
    cwd: sub
    env: A=1
    env: B=2
group
  needs: x
""")

    # @mara verifies REQ-SHARED-ENV
    def test_list_combines_the_shared_variables(self):
        pathlib.Path("dev.toml").write_text("""format = 1
[env]
A = "shared"
B = "shared"
C = "shared"
[task]
plain = "true"
[task.x]
run = "true"
env = { B = "task", C = "task" }
[task.x.variant.v]
env = { C = "variant" }
[task.group]
needs = ["x"]
""")
        plain, x, group = json.loads(self.shown("list", "--json"))["tasks"]
        self.assertEqual(plain["env"], {"A": "shared", "B": "shared", "C": "shared"})
        self.assertEqual(x["env"], {"A": "shared", "B": "task", "C": "task"})
        self.assertEqual(x["variants"][0]["env"], {"A": "shared", "B": "task", "C": "variant"})
        self.assertEqual(group["env"], {})
        self.assertIn("    env: A=shared\n    env: B=task\n    env: C=variant\n", self.shown("list"))

    # @mara verifies REQ-LIST
    # @mara verifies REQ-AFFECTED-COMMAND
    def test_list_shows_the_affected_command(self):
        pathlib.Path("dev.toml").write_text("""format = 1
[task.x]
run = "all"
affected = ["some --base={base}", "more {args} 'a b'"]
args = ["1"]
[task.x.variant.same]
args = ["2"]
[task.x.variant.own]
affected = "own"
[task.x.variant.other]
run = "other"
""")
        x, = json.loads(self.shown("list", "--json"))["tasks"]
        self.assertEqual([x["affected"], *(variant["affected"] for variant in x["variants"])], [
            [["some", "--base={base}"], ["more", "1", "{args}", "a b"]],
            [["some", "--base={base}"], ["more", "1", "2", "{args}", "a b"]],
            [["own", "1"]],
            [],
        ])
        text = self.shown("list")
        self.assertIn("x\n  run: all 1\n  affected: some '--base={base}'\n  affected: more 1 {args} 'a b'\n  weight: shared\n", text)
        self.assertIn("  --variant other\n    run: other\n    weight: shared\n", text)

    # @mara verifies REQ-LIST
    def test_list_refuses_other_words(self):
        for words in (["build"], ["--json", "x"], ["--variant", "release"]):
            with self.subTest(words):
                ran = self.call("list", *words)
                self.assertEqual((ran.returncode, ran.stdout), (2, ""))
                self.assertIn("dev list --json", ran.stderr)

    # @mara verifies REQ-HELP
    def test_help(self):
        general = self.shown("--help")
        self.assertIn("Example", general)
        self.assertEqual(self.shown(), general)
        self.assertIn("  dev cleanup\n", general)
        self.assertIn("  dev doctor\n", general)
        for words, example in (
            (["setup"], "Example: git worktree add"),
            (["cleanup"], "Example: dev cleanup"),
            (["doctor"], "Example: dev doctor"),
            (["list"], "Example: dev list --json"),
            (["short"], "Example: dev short\n"),
            (["build"], "Example: dev build --variant release\n"),
            (["only"], "Example: dev only --variant 'a$b'\n"),
        ):
            with self.subTest(words):
                text = self.shown(*words, "--help")
                self.assertRegex(text, "Usage:\\s+dev " + words[0])
                self.assertIn(example, text)
        self.assertEqual(self.call("gone", "--help").returncode, 2)
        self.assertEqual(self.call("--version", "x").returncode, 2)

    # @mara verifies REQ-HELP
    def test_help_shows_every_call_that_works_and_no_other(self):
        light = 'weight = "light"\n'
        several = 'run = ["echo a", "echo b"]\n' + light
        cases = {
            '[task.x]\nrun = "echo one"\n' + light: ["x [ARGUMENT...]"],
            "[task.x]\n" + several: ["x"],
            '[task.x]\nrun = "{args}"\n' + light: ["x ARGUMENT..."],
            '[task.x]\nneeds = ["y"]\n[task.y]\n' + several: ["x"],
            '[task.x.variant.a]\nrun = "echo a"\n' + light: ["x --variant a [ARGUMENT...]"],
            "[task.x]\n" + several + '[task.x.variant.a]\nrun = "echo a"\n': ["x", "x --variant a [ARGUMENT...]"],
            '[task.x]\nrun = "echo x"\n' + light + '[task.x.variant.a]\nargs = ["1"]\n[task.x.variant.b]\nargs = ["2"]\n': [
                "x [ARGUMENT...]", "x --variant a [ARGUMENT...]", "x --variant b [ARGUMENT...]", "x --variant a,b",
            ],
            "".join(f'[task.x.variant.{name}]\nrun = "{{args}}"\n{light}' for name in "ab"): ["x --variant a ARGUMENT...", "x --variant b ARGUMENT..."],
            # A needed task gets no arguments, so this variant can never run.
            '[task.y]\nrun = "{args}"\n[task.x]\nrun = "echo x"\n' + light + '[task.x.variant.a]\nneeds = ["y"]\n': ["x [ARGUMENT...]"],
        }
        for tasks, usage in cases.items():
            with self.subTest(tasks):
                pathlib.Path("dev.toml").write_text("format = 1\n" + tasks)
                text = self.shown("x", "--help")
                self.assertEqual(text.split("\n\n")[0].splitlines(), ["Usage:", *("  dev " + call for call in usage)])
                example = text.splitlines()[-1].removeprefix("Example: dev ")
                self.assertIn(example, [call.replace("[ARGUMENT...]", "").replace("...", "").strip() for call in usage])
                for call in usage:
                    without, arguments, _ = call.partition("[ARGUMENT...]")
                    self.assertEqual(self.call(*without.replace("ARGUMENT...", "true").split()).returncode, 0)
                    # Arguments work exactly where the help shows them.
                    if "ARGUMENT" not in call or arguments:
                        self.assertEqual(self.call(*without.split(), "true").returncode, 0 if arguments else 2)

    # @mara verifies REQ-HELP
    def test_help_of_a_task_that_cannot_run_says_why(self):
        for run in ("", 'run = "{args}"\n', 'run = "echo x"\n', 'run = ["echo a", "echo b"]\n'):
            for table in ("[task.x]", "[task.x.variant.a]"):
                with self.subTest(run=run, table=table):
                    pathlib.Path("dev.toml").write_text(f'format = 1\n[task]\ny = "{{args}}"\n{table}\n{run}needs = ["y"]\n')
                    self.assertIn("No call of this task works: y needs arguments", self.shown("x", "--help"))
        pathlib.Path("dev.toml").write_text('format = 1\n[task.x]\nrun = "{args}"\nargs = [""]\n')
        self.assertIn('No call of this task works: x cannot run "{args}": the argument that names the program is empty', self.shown("x", "--help"))

    # @mara verifies REQ-HELP
    def test_help_works_outside_a_repository(self):
        os.unlink("dev.toml")
        self.assertIn("Example", self.shown("--help"))
        self.assertIn("Example", self.shown("list", "--help"))
        self.assertIn("Example", self.shown("cleanup", "--help"))
        self.assertIn("Example", self.shown("doctor", "--help"))

    # @mara verifies REQ-HELP
    def test_help_after_two_dashes_belongs_to_the_task(self):
        # Not every machine has a program that prints --help instead of its own help.
        pathlib.Path("dev.toml").write_text("""format = 1\n[task.say]\nrun = '''sh -c 'echo "$1"' sh'''\nweight = 'light'\n""")
        self.assertEqual(self.shown("say", "--", "--help"), "--help\n")

    # @mara verifies REQ-NO-PROMPTS
    def test_nothing_reads_the_input(self):
        pathlib.Path("answers").write_text("y\n" * 100)
        for words, status in (([], 0), (["list"], 0), (["build", "--help"], 0), (["only"], 2), (["gone"], 2), (["checks", "x"], 2), (["--variant"], 2)):
            with self.subTest(words), open("answers", "rb", buffering=0) as answers:
                ran = subprocess.run([self.dev, *words], stdin=answers, capture_output=True, timeout=10)
                self.assertEqual((ran.returncode, answers.tell()), (status, 0))

    # @mara verifies REQ-LIST
    def test_output_that_cannot_be_written_is_an_error(self):
        with open("/dev/full", "w") as full:
            ran = subprocess.run([self.dev, "list"], stdout=full, stderr=subprocess.PIPE)
        self.assertEqual(ran.returncode, 1)
        self.assertIn(b"cannot write", ran.stderr)
