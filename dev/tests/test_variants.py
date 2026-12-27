"""Checks how `dev` combines and selects variants."""
import json
import os
import pathlib
import signal
import subprocess
import time

from support import DevTest

SHOW = """import json, os, sys
print(json.dumps([sys.argv[1:], {key: os.environ.get(key) for key in "ABC"}, os.path.basename(os.getcwd())]))"""

TASKS = """format = 1

[task.build]
run = "python3 'ROOT/show.py' build"
args = ["--locked"]
env = { A = "task", B = "task" }
cwd = "sub"

[task.build.variant.release]
args = ["--release"]
env = { B = "variant", C = "variant" }

[task.build.variant.other]
run = "python3 'ROOT/show.py' other"
args = ["--own"]
cwd = "."

[task.only.variant.one]
run = "touch one"

[task.only.variant.bad]
run = "sh -c 'exit 5'"

[task.only.variant.two]
run = "touch two"

[task.only.variant.wait]
run = "sh -c 'trap \\"exit 0\\" TERM; touch waiting; while :; do sleep .05; done'"

[task.plain]
run = "true"
"""


class Variants(DevTest):
    def setUp(self):
        self.root = os.path.realpath(self.dir.name)
        self.repository(self.root, TASKS.replace("ROOT", self.root))
        pathlib.Path("show.py").write_text(SHOW)
        os.makedirs("sub", exist_ok=True)

    def shown(self, *words):
        ran = self.call(*words)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        return json.loads(ran.stdout)

    def refused(self, *words):
        ran = self.call(*words)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""))
        self.assertFalse(os.path.exists("one"))
        return ran.stderr

    # @mara verifies REQ-VARIANT-KEYS
    def test_variant_is_combined_with_its_task(self):
        plain = [["build", "--locked"], {"A": "task", "B": "task", "C": None}, "sub"]
        release = [["build", "--locked", "--release", "x"], {"A": "task", "B": "variant", "C": "variant"}, "sub"]
        other = [["other", "--own"], {"A": "task", "B": "task", "C": None}, os.path.basename(self.root)]
        self.assertEqual(self.shown("build"), plain)
        self.assertEqual(self.shown("build", "--variant", "release", "x"), release)
        self.assertEqual(self.shown("build", "x", "--variant=release"), release)
        self.assertEqual(self.shown("build", "--variant", "other"), other)

    # @mara verifies REQ-VARIANT-SELECT
    def test_several_variants_run_in_turn(self):
        ran = self.call("only", "--variant", "one,bad,two,one")
        self.assertEqual(ran.returncode, 1)
        self.assertTrue(os.path.exists("one") and os.path.exists("two"))
        lines = ran.stderr.splitlines()
        self.assertEqual([line.split(": ")[1] for line in lines], [f"only --variant {name}" for name in ("one", "bad", "two")])
        self.assertIn("5", lines[1])
        self.assertEqual(self.call("only", "--variant", "one,two").returncode, 0)
        self.assertEqual(self.call("only", "--variant", "bad").returncode, 5)

    # @mara verifies REQ-VARIANT-SELECT
    def test_unknown_variant_lists_the_known_ones(self):
        error = self.refused("only", "--variant", "one,tow")
        self.assertIn("tow", error)
        self.assertIn("one, bad, two", error)
        self.assertIn("no variants", self.refused("plain", "--variant", "one"))
        for words in (["--variant"], ["--variant", ""], ["--variant="], ["--variant", "one,"], ["--variant", "--", "--opt"]):
            self.assertIn("needs a name", self.refused("only", *words))

    # @mara verifies REQ-VARIANT-ONLY
    def test_task_with_only_variants_needs_one(self):
        self.assertIn("one, bad, two", self.refused("only"))

    # @mara verifies REQ-TASK-ARGUMENTS
    def test_suggested_call_keeps_the_variant(self):
        error = self.refused("build", "--fast", "--variant", "release", "x")
        self.assertIn("dev build --variant release -- --fast x", error)

    # @mara verifies REQ-ARGUMENTS-ONE-STEP
    def test_arguments_need_one_variant(self):
        self.assertIn("release, other", self.refused("build", "--variant", "release,other", "x"))

    # @mara verifies REQ-SIGNALS
    def test_no_variant_starts_after_a_signal(self):
        process = subprocess.Popen([self.dev, "only", "--variant", "wait,two"], stderr=subprocess.DEVNULL)
        self.addCleanup(process.kill)
        end = time.time() + 10
        while not os.path.exists("waiting") and time.time() < end:
            time.sleep(0.01)
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.wait(20), 128 + signal.SIGTERM)
        self.assertFalse(os.path.exists("two"))
