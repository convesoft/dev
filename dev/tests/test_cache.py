"""Checks trusted reuse of successful checks across linked worktrees and its fingerprint."""
import json
import pathlib
import shutil
import subprocess

from cache_support import CacheTest
from support import commit, git

TASK_OUTPUT = "task-stdout-sentinel"
SECRET = "mode-secret-sentinel"


class CacheReuseTest(CacheTest):
    def setUp(self):
        super().setUp()
        # `MODE` is declared by the fixture description; keep it unset unless a case sets it.
        self.env.pop("MODE", None)
        self.task(f'\nprint("{TASK_OUTPUT}")\n')

    def env_with(self, **changes):
        env = dict(self.env)
        for name, value in changes.items():
            if value is None:
                env.pop(name, None)
            else:
                env[name] = value
        return env

    def pass_files(self, repo=None):
        return sorted(pathlib.Path(repo or self.repo, ".git", "dev-passes-v1").glob("*.json"))

    def reset_store(self):
        shutil.rmtree(self.repo / ".git" / "dev-passes-v1", ignore_errors=True)
        self.log.unlink(missing_ok=True)

    def miss(self, *args, cwd=None, env=None, status=0):
        before = self.runs()
        result = self.check(*args, cwd=cwd, env=env, status=status)
        self.assertEqual(self.runs(), before + 1, result.stderr)
        self.assertIn("running", result.stderr)
        self.assertNotIn("reused pass", result.stderr)
        return result

    def hit(self, *args, cwd=None, env=None):
        before = self.runs()
        result = self.check(*args, cwd=cwd, env=env)
        self.assertEqual(self.runs(), before, result.stderr)
        self.assertIn("reused pass", result.stderr)
        self.assertIn(self.origin[:7], result.stderr)
        self.assertEqual(result.stdout, "")
        return result

    def miss_then_hit(self, *args, cwd=None, env=None):
        self.miss(*args, cwd=cwd, env=env)
        self.hit(*args, cwd=cwd, env=env)

    # @mara verifies REQ-CACHE-PASS
    def test_shared_main_and_disposable_linked_worktree_reuse_and_clone_is_cold(self):
        first = self.miss()
        self.assertIn(TASK_OUTPUT, first.stdout)
        self.assertEqual(self.runs(), 1)

        linked_one = self.base / "linked-one"
        git("worktree", "add", "-q", "-b", "linked-one", str(linked_one), cwd=self.repo)
        reused = self.hit(cwd=linked_one)
        self.assertNotIn(TASK_OUTPUT, reused.stdout)
        self.assertEqual(self.runs(), 1)

        (linked_one / "src/input").write_text("two")
        changed = self.miss(cwd=linked_one)
        self.assertIn(TASK_OUTPUT, changed.stdout)
        self.assertEqual(self.runs(), 2)
        self.hit(cwd=linked_one)
        self.assertEqual(self.runs(), 2)

        git("worktree", "remove", "--force", str(linked_one), cwd=self.repo)
        linked_two = self.base / "linked-two"
        git("worktree", "add", "-q", "-b", "linked-two", str(linked_two), cwd=self.repo)
        self.hit(cwd=linked_two)
        self.assertEqual(self.runs(), 2)

        clone = self.base / "clone"
        git("clone", "-q", str(self.repo), str(clone), cwd=self.base)
        cold = self.miss(cwd=clone)
        self.assertIn(TASK_OUTPUT, cold.stdout)
        self.assertNotIn("reused pass", cold.stderr)
        self.assertEqual(self.runs(), 3)
        self.hit(cwd=clone)

    # @mara verifies REQ-CACHE-PASS
    def test_opted_out_caller_ci_and_pull_request_neither_supply_nor_read(self):
        disabled_cases = [
            ("DEV_CACHE=0", {"DEV_CACHE": "0"}),
            ("empty DEV_CACHE", {"DEV_CACHE": ""}),
            ("unknown DEV_CACHE", {"DEV_CACHE": "off"}),
            ("CI=true", {"CI": "true"}),
            ("GITHUB_EVENT_NAME=pull_request", {"GITHUB_EVENT_NAME": "pull_request"}),
        ]
        for name, changes in disabled_cases:
            with self.subTest(name):
                self.reset_store()
                disabled = self.env_with(**changes)

                cold = self.check(env=disabled)
                self.assertEqual(self.runs(), 1, cold.stderr)
                self.assertNotIn("reused pass", cold.stderr)
                self.assertEqual(self.pass_files(), [])

                self.miss()
                self.hit()
                cached = len(self.pass_files())
                self.assertGreater(cached, 0)

                before = self.runs()
                ignored = self.check(env=disabled)
                self.assertEqual(self.runs(), before + 1, ignored.stderr)
                self.assertNotIn("reused pass", ignored.stderr)
                self.assertEqual(len(self.pass_files()), cached)

    # @mara verifies REQ-CACHE-PASS
    def test_local_caller_reuses_by_default_and_when_asked(self):
        for name, value in (("unset", None), ("1", "1")):
            with self.subTest(name):
                self.reset_store()
                env = self.env_with(DEV_CACHE=value)
                before = self.runs()
                self.assertIn("running", self.check(env=env).stderr)
                self.assertIn("reused pass", self.check(env=env).stderr)
                self.assertEqual(self.runs(), before + 1)

    # @mara verifies REQ-CACHE-PASS
    def test_task_env_cannot_undo_the_callers_opt_out(self):
        self.repo.joinpath("dev.toml").write_text(
            'format = 1\n[task.check]\nextension = "fixture"\nweight = "light"\nenv = { DEV_CACHE = "1" }\n'
        )
        self.origin = commit("feat: task env sets DEV_CACHE", cwd=self.repo)
        observed = self.base / "task-env"
        self.task("\n" + f'open({str(observed)!r}, "w").write(os.environ.get("DEV_CACHE", "<unset>"))\n')

        # Prove this checkout can cache when the caller enables it.
        self.miss_then_hit()
        self.assertGreater(len(self.pass_files()), 0)

        self.reset_store()
        caller_without = self.env_with(DEV_CACHE="0")
        before = self.runs()
        first = self.check(env=caller_without)
        second = self.check(env=caller_without)
        self.assertEqual(self.runs(), before + 2, first.stderr + second.stderr)
        self.assertEqual(observed.read_text(), "1")
        self.assertNotIn("reused pass", first.stderr)
        self.assertNotIn("reused pass", second.stderr)
        self.assertEqual(self.pass_files(), [])

    # @mara verifies REQ-CACHE-KEY
    def test_full_check_and_focused_arguments_keep_boundaries_in_the_key(self):
        self.miss_then_hit()
        self.miss_then_hit("--", "--focused")
        self.miss_then_hit("--", "a b")
        self.miss_then_hit("--", "a", "b")
        self.miss_then_hit("--", "a:b")
        self.miss_then_hit("--", "ab", "c")
        self.miss_then_hit("--", "a", "bc")
        self.assertEqual(self.runs(), 7)

    # @mara verifies REQ-CACHE-KEY
    def test_mode_unset_empty_and_value_each_miss_then_hit(self):
        for name, value in (("unset", None), ("empty", ""), ("value", SECRET)):
            with self.subTest(name):
                self.miss_then_hit(env=self.env_with(MODE=value))

    # @mara verifies REQ-CACHE-KEY
    def test_tools_list_change_misses_then_hits(self):
        self.describe(tools=["compiler 1"])
        self.miss_then_hit()
        self.describe(tools=["compiler 2"])
        self.miss_then_hit()

    # @mara verifies REQ-CACHE-KEY
    # @mara verifies REQ-CACHE-PASS
    def test_pass_record_has_version_key_origin_duration_and_no_raw_data(self):
        args = ("--", "focused-arg-sentinel")
        env = self.env_with(MODE=SECRET)
        first = self.miss(*args, env=env)
        self.assertNotIn(SECRET, first.stderr)
        second = self.hit(*args, env=env)
        self.assertNotIn(SECRET, second.stderr)

        files = self.pass_files()
        self.assertTrue(files)
        for path in files:
            raw = path.read_text()
            record = json.loads(raw)
            self.assertEqual(set(record), {"version", "key", "origin", "duration_ns"})
            self.assertEqual(record["version"], 1)
            self.assertIsInstance(record["key"], str)
            self.assertTrue(record["key"])
            self.assertIsInstance(record["origin"], str)
            self.assertGreaterEqual(len(record["origin"]), 7)
            self.assertTrue(self.origin.startswith(record["origin"]), record["origin"])
            self.assertIsInstance(record["duration_ns"], int)
            self.assertNotIsInstance(record["duration_ns"], bool)
            self.assertGreaterEqual(record["duration_ns"], 0)
            for forbidden in (SECRET, TASK_OUTPUT, "dev-fixture", "focused-arg-sentinel"):
                self.assertNotIn(forbidden, raw)

    # @mara verifies REQ-CACHE-KEY
    def test_extension_or_helper_byte_change_invalidates(self):
        self.miss_then_hit()

        with self.program.open("a") as file:
            file.write("\n# extension changed\n")
        self.miss_then_hit()

        with self.helper.open("a") as file:
            file.write("\n# helper changed\n")
        self.miss_then_hit()

    # @mara verifies REQ-CACHE-PASS
    def test_failure_is_never_cached(self):
        self.miss_then_hit()
        self.reset_store()
        self.task("\nsys.exit(7)\n")
        before = self.runs()
        first = self.check(status=7)
        second = self.check(status=7)
        self.assertEqual(self.runs(), before + 2, first.stderr + second.stderr)
        self.assertNotIn("reused pass", first.stderr)
        self.assertNotIn("reused pass", second.stderr)
        self.assertEqual(self.pass_files(), [])

    # @mara verifies REQ-CACHE-PASS
    def test_null_and_invalid_descriptions_are_never_cached(self):
        self.miss_then_hit()
        cases = [
            ("null", json.dumps({"version": 1, "inputs": None})),
            ("invalid", "{not json"),
        ]
        for name, reply in cases:
            with self.subTest(name):
                self.reset_store()
                self.reply.write_text(reply)
                before = self.runs()
                first = self.check()
                second = self.check()
                self.assertEqual(self.runs(), before + 2, first.stderr + second.stderr)
                self.assertNotIn("reused pass", first.stderr)
                self.assertNotIn("reused pass", second.stderr)
                self.assertEqual(self.pass_files(), [])

    # @mara verifies REQ-CACHE-PASS
    def test_promised_outputs_are_never_cached(self):
        self.miss_then_hit()
        self.reset_store()
        self.describe(outputs=["out/result"])
        self.task(
            "\n"
            "import pathlib\n"
            "pathlib.Path('out').mkdir(exist_ok=True)\n"
            "pathlib.Path('out/result').write_text('built')\n"
        )
        before = self.runs()
        first = self.check()
        second = self.check()
        self.assertEqual(self.runs(), before + 2, first.stderr + second.stderr)
        self.assertNotIn("reused pass", first.stderr)
        self.assertNotIn("reused pass", second.stderr)
        self.assertEqual(self.pass_files(), [])
        self.assertEqual((self.repo / "out/result").read_text(), "built")

    # @mara verifies REQ-CACHE-PASS
    def test_group_reuses_both_checks_only_after_their_shared_prerequisite_succeeds(self):
        (self.repo / "dev.toml").write_text("""format = 1
[task.prep]
run = "prepare"
weight = "light"
[task.check]
extension = "fixture"
weight = "light"
needs = ["prep"]
[task.lint]
extension = "fixture"
weight = "light"
needs = ["prep"]
[verify]
checks = ["check", "lint"]
""")
        self.script(self.tools / "prepare", """import os, sys
with open(os.environ["PREPS"], "a") as out:
    out.write("prepared\\n")
sys.exit(int(os.environ["PREP_STATUS"]))
""")
        preps = self.base / "preps"

        def verify(status):
            return self.call("verify", cwd=self.repo, env=self.env_with(PREPS=str(preps), PREP_STATUS=str(status)))

        first = verify(0)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(self.runs(), 2)
        self.assertEqual(len(self.pass_files()), 2)
        failed = verify(1)
        self.assertNotEqual(failed.returncode, 0)
        self.assertNotIn("reused pass", failed.stderr)
        self.assertEqual(self.runs(), 2)
        reused = verify(0)
        self.assertEqual(reused.returncode, 0, reused.stderr)
        self.assertEqual(reused.stderr.count("reused pass"), 2, reused.stderr)
        self.assertEqual(self.runs(), 2)
        self.assertEqual(preps.read_text().splitlines(), ["prepared"] * 3)

    # @mara verifies REQ-CACHE-PASS
    def test_setup_cleanup_and_publication_always_run(self):
        for task in ("setup", "clean", "cleanup", "publish"):
            with self.subTest(task=task):
                if task in ("setup", "cleanup"):
                    config = '[setup]\nrun = "dev-fixture setup"\ncleanup = "dev-fixture cleanup"\n'
                else:
                    config = f'[task.{task}]\nextension = "fixture"\nweight = "light"\n'
                (self.repo / "dev.toml").write_text("format = 1\n" + config)
                before = self.runs()
                for _ in range(2):
                    ran = self.call(task, cwd=self.repo, env=self.env)
                    self.assertEqual(ran.returncode, 0, ran.stderr)
                    self.assertNotIn("reused pass", ran.stderr)
                self.assertEqual(self.runs(), before + 2)
                self.assertEqual(self.pass_files(), [])

    # @mara verifies REQ-CACHE-PASS
    def test_group_only_publishes_a_pass_after_delivering_the_checks_output(self):
        with (self.repo / "dev.toml").open("a") as config:
            config.write('[task.after]\nrun = "echo dependent"\nneeds = ["check"]\nweight = "light"\n')
        with open("/dev/full", "w") as full:
            failed = subprocess.run([self.dev, "after"], stdout=full, stderr=subprocess.PIPE,
                                    text=True, env=self.env, cwd=self.repo, timeout=30)
        self.assertEqual(failed.returncode, 1, failed.stderr)
        self.assertIn("cannot print its output", failed.stderr)
        self.assertIn("after: skipped", failed.stderr)
        self.assertEqual(self.runs(), 1)
        self.assertEqual(self.pass_files(), [])
        retry = self.call("after", cwd=self.repo, env=self.env)
        self.assertEqual(retry.returncode, 0, retry.stderr)
        self.assertIn(TASK_OUTPUT, retry.stdout)
        self.assertIn("dependent", retry.stdout)
        self.assertEqual(self.runs(), 2)
        self.hit()

    # @mara verifies REQ-CACHE-KEY
    def test_variant_and_relative_working_directory_distinguish_identical_commands(self):
        # The fixture promises that the task reads only src. A change to dev.toml
        # can therefore only affect the key via the resolved invocation.
        self.describe(files=[])
        config = self.repo / "dev.toml"
        settings = config.read_text()
        config.write_text(settings + '[task.check.variant.unit]\nweight = "light"\n')
        self.miss_then_hit()
        self.miss_then_hit("--variant", "unit")
        config.write_text(settings + 'cwd = "src"\n')
        self.miss_then_hit()
        self.assertEqual(self.runs(), 3)
