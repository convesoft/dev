"""What `dev verify` reuses, what its plan says about that, and `--fresh`."""
import json
import os
import shutil
import signal
import subprocess
import time

from cache_support import CacheTest
from support import commit

SECRET = "value-that-nobody-may-print"


class VerifyCacheTest(CacheTest):
    def setUp(self):
        super().setUp()
        # build promises a file, pack consumes it, and full is only in the additional set.
        (self.repo / "dev.toml").write_text('''format = 1
[task]
plain = "sh -c 'echo plain >> \\"$RUNS\\"'"
[task.build]
extension = "fixture"
weight = "light"
[task.pack]
extension = "fixture"
weight = "light"
needs = ["build"]
[task.full]
extension = "fixture"
weight = "light"
[verify]
checks = ["pack"]
additional = ["full"]
''')
        (self.repo / ".gitignore").write_text("out/\n")
        self.origin = commit("feat: tasks", cwd=self.repo)
        self.env["MODE"] = SECRET
        self.built = self.repo / "out/build"
        self.task('''import pathlib
name = sys.argv[1]
if name == "pack":
    assert pathlib.Path("out/build").read_text() == "build"
pathlib.Path("out").mkdir(exist_ok=True)
pathlib.Path("out", name).write_text(name)
''')
        self.script(self.program, self.program.read_text().split("\n", 1)[1].replace(
            'f.write("run\\n")', 'f.write(sys.argv[1] + "\\n")'))
        self.script(self.helper, '''import json, sys
name = json.load(sys.stdin)["task"]
consumes = ["out/build"] if name == "pack" else []
print(json.dumps(dict(version=1, inputs=dict(files=["dev.toml"], trees=["src"], env=["MODE"],
    tools=["compiler 1"], consumes=consumes, outputs=["out/" + name]))))
''')

    def names(self):
        """The tasks that ran since the last call."""
        found = self.log.read_text().split() if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return sorted(found)

    def verify(self, *flags, env=None):
        ran = self.call("verify", *flags, cwd=self.repo, env=env or self.env)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertNotIn(SECRET, ran.stdout + ran.stderr)
        return ran

    def snapshot(self):
        found = {}
        for folder, _, files in os.walk(self.repo):
            for name in files:
                path = os.path.join(folder, name)
                stat = os.lstat(path)
                found[path] = (stat.st_mtime_ns, stat.st_ino, stat.st_size)
            found[folder] = os.lstat(folder).st_mtime_ns
        return found

    def plan(self, *flags, env=None):
        """What the plan says about each task, after a check that it started and changed nothing."""
        before, ran = self.snapshot(), self.names()
        text = self.verify("--plan", *flags, env=env).stdout
        steps = json.loads(self.verify("--plan", "--json", *flags, env=env).stdout)["steps"]
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.names(), [], f"a plan started a task after {ran}")
        found = {}
        for step in steps:
            if "cache" not in step:
                self.assertEqual(step["run"], [])
                continue
            cache = step["cache"]
            if cache["action"] == "reuse":
                line = f"reuse the pass from {cache['origin']}"
            elif cache["action"] == "run":
                line = f"run, because {cache['why']}"
            else:
                line = f"decide after {steps[cache['after']]['task']}"
            self.assertIn(f"  cache: {line}", text)
            found[step["task"]] = line
        return found

    # @mara verifies REQ-VERIFY-PLAN
    # @mara verifies REQ-VERIFY-FRESH
    def test_every_combination_of_flags_plans_what_it_runs(self):
        reuse, fresh = f"reuse the pass from {self.origin}", "run, because --fresh was given"
        absent = "run, because no stored pass has these inputs"
        self.assertEqual(self.plan(), {"build": absent, "pack": "decide after build"})
        self.assertEqual(self.plan("--full"), {"build": absent, "pack": "decide after build", "full": absent})
        cold = self.verify("--full")
        self.assertEqual(self.names(), ["build", "full", "pack"])
        self.assertIn("running, because no stored pass has these inputs", cold.stderr)
        for flags, line, tasks in (
            ((), reuse, ["build", "pack"]),
            (("--full",), reuse, ["build", "full", "pack"]),
            (("--fresh",), fresh, ["build", "pack"]),
            (("--full", "--fresh"), fresh, ["build", "full", "pack"]),
        ):
            with self.subTest(flags):
                self.assertEqual(self.plan(*flags), dict.fromkeys(tasks, line))
                ran = self.verify(*flags)
                self.assertEqual(self.names(), tasks if line == fresh else [])
                said = "running, because --fresh was given" if line == fresh else f"reused pass from {self.origin}"
                for task in tasks:
                    self.assertIn(f"{task}: {said}", ran.stderr)

    # @mara verifies REQ-VERIFY-FRESH
    def test_fresh_run_replaces_the_stored_pass(self):
        self.verify()
        (self.repo / "other").write_text("unrelated")
        newer = commit("docs: unrelated", cwd=self.repo)
        self.assertEqual(self.plan()["build"], f"reuse the pass from {self.origin}")
        self.verify("--fresh")
        self.assertEqual(self.plan(), dict.fromkeys(["build", "pack"], f"reuse the pass from {newer}"))

    # @mara verifies REQ-VERIFY-PLAN
    def test_plan_names_the_reason_for_each_rerun(self):
        self.verify()
        self.names()
        absent = "run, because no stored pass has these inputs"
        later = "decide after build"
        with self.subTest("changed input"):
            (self.repo / "src/input").write_text("two")
            self.assertEqual(self.plan(), {"build": absent, "pack": later})
            (self.repo / "src/input").write_text("one")
        with self.subTest("changed variable"):
            self.assertEqual(self.plan(env={**self.env, "MODE": SECRET + "2"}), {"build": absent, "pack": later})
        with self.subTest("missing output that a run restores"):
            shutil.rmtree(self.repo / "out")
            self.assertEqual(self.plan(), {"build": f"reuse the pass from {self.origin}", "pack": later})
            self.verify()
            self.assertEqual(self.names(), [])
        with self.subTest("damaged copy"):
            self.built.unlink()
            for path in (self.repo / ".git/dev-outputs-v1").iterdir():
                if path.read_text() == "build":
                    path.write_text("bad")
            self.assertEqual(self.plan()["build"], "run, because a promised file could not be restored")
            ran = self.verify()
            self.assertEqual(self.names(), ["build"])
            self.assertIn("build: running, because a promised file could not be restored", ran.stderr)
        for name, env in (("opt-out", {"DEV_CACHE": "0"}), ("CI", {"CI": "true"})):
            with self.subTest(name):
                self.assertEqual(self.plan(env={**self.env, **env}),
                                 dict.fromkeys(["build", "pack"], "run, because reuse is off for this call"))
        with self.subTest("missing input"):
            shutil.move(self.repo / "src", self.base / "src")
            self.assertEqual(self.plan()["build"], "run, because an input is missing or cannot be read")
            shutil.move(self.base / "src", self.repo / "src")
        with self.subTest("stale entry"):
            for path in (self.repo / ".git/dev-passes-v1").iterdir():
                path.write_text("{")
            self.assertEqual(self.plan()["build"], absent)
        with self.subTest("invalid description"):
            self.script(self.helper, f"print({SECRET!r})\n")
            self.assertEqual(self.plan()["build"], "run, because its extension gave an invalid input description")
        with self.subTest("no description"):
            self.helper.unlink()
            self.assertEqual(self.plan(), dict.fromkeys(["build", "pack"], "run, because its inputs are not known"))

    # @mara verifies REQ-VERIFY-PLAN
    def test_ordinary_task_always_runs_and_delays_the_decision(self):
        path = self.repo / "dev.toml"
        path.write_text(path.read_text().replace('needs = ["build"]', 'needs = ["build", "plain"]'))
        self.verify()
        self.names()
        self.assertEqual(self.plan(), {"build": f"reuse the pass from {self.origin}",
                                       "plain": "run, because its inputs are not known",
                                       "pack": "decide after plain"})
        self.verify()
        self.assertEqual(self.names(), ["plain"])

    # @mara verifies REQ-VERIFY-PLAN
    def test_run_decides_again_after_the_plan(self):
        self.verify()
        self.names()
        self.assertIn("reuse", self.plan()["build"])
        shutil.rmtree(self.repo / ".git/dev-passes-v1")
        ran = self.verify()
        self.assertEqual(self.names(), ["build", "pack"])
        self.assertIn("build: running, because no stored pass has these inputs", ran.stderr)

    # @mara verifies REQ-VERIFY-PLAN
    def test_plan_knows_when_files_cannot_be_restored(self):
        if os.geteuid() == 0:
            self.fail("root can write everywhere, so run this test as another user")
        out, lost = self.repo / "out", "a promised file could not be restored"
        copies = self.repo / ".git/dev-outputs-v1"

        def missing():
            self.built.unlink()
            return out, lost

        def changed():
            self.built.write_text("old")
            return out, lost

        def other_mode():
            self.built.chmod(0o755)
            return out, lost

        def no_folder():
            shutil.rmtree(out)
            return self.repo, lost

        def no_copies():
            shutil.rmtree(copies)
            return None, lost

        def no_entry():
            shutil.rmtree(self.repo / ".git/dev-running-v1")
            return self.repo / ".git", "its promised files cannot be tracked"

        for spoil in (missing, changed, other_mode, no_folder, no_copies, no_entry):
            with self.subTest(spoil.__name__):
                self.verify()
                self.names()
                folder, why = spoil()
                if folder:
                    folder.chmod(0o555)
                try:
                    self.assertEqual(self.plan()["build"], f"run, because {why}")
                    # The task itself can fail in such a folder.
                    ran = self.call("verify", cwd=self.repo, env=self.env)
                finally:
                    if folder:
                        folder.chmod(0o755)
                self.assertIn(f"build: running, because {why}", ran.stderr)
                self.assertIn("build", self.names())

    # @mara verifies REQ-VERIFY-PLAN
    # @mara verifies REQ-SIGNALS
    def test_signal_ends_a_plan_and_ctrl_c_also_its_script(self):
        ready = self.base / "ready"
        self.script(self.helper, f"import time\nopen({str(ready)!r}, 'w').close()\ntime.sleep(20)\n")
        direct = [self.dev, "verify", "--plan"]
        script = ["bash", "-c", '"$1" verify --plan; echo continued', "bash", self.dev]
        for words, number, status in ((direct, signal.SIGINT, -signal.SIGINT), (script, signal.SIGINT, -signal.SIGINT),
                                      (direct, signal.SIGTERM, 128 + signal.SIGTERM)):
            with self.subTest(words=words[0], number=number):
                ready.unlink(missing_ok=True)
                proc = subprocess.Popen(words, cwd=self.repo, env=self.env, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, start_new_session=True)
                try:
                    end = time.monotonic() + 10
                    while not ready.exists():
                        self.assertLess(time.monotonic(), end)
                        time.sleep(0.01)
                    # As a terminal does it, to the whole group.
                    os.killpg(proc.pid, number)
                    out, _ = proc.communicate(timeout=10)
                finally:
                    if proc.poll() is None:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.communicate()
                self.assertEqual((proc.returncode, out), (status, ""))
