"""Checks that dev-blood describes Blood tasks like the compiler and runs each action once."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

from support import DevTest, commit, git, path_without

WORKSPACE = """Workspace {
    members: ["app", "lib"]
    toolchain: "0.0.28"
}
"""

APP_PACKAGE = """Package {
    name: "app"
    version: "0.1.0"
    entry: "app.main"
    deps: [Dep { name: "lib" }]
}
"""

LIB_PACKAGE = """Package {
    name: "lib"
    version: "0.1.0"
}
"""

APP_MAIN = """namespace app

pub fn greet() -> str {
    lib.greet()
}

pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    std.sys.Stdio.write_out(greet())?
}
"""

APP_TESTS = """namespace app

test "focused alpha" {
    assert greet() == "hello from lib\\n"
}

test "focused beta" {
    assert greet() == "hello from lib\\n"
}
"""

LIB = """namespace lib

pub fn greet() -> str {
    "hello from lib\\n"
}
"""

LOCK = """Lock {
  deps: []
}
"""

TASKS = """format = 1

[task.build]
extension = "blood"
args = ["app.main", "-o", "dist/app"]

[task.check]
extension = "blood"

[task.test]
extension = "blood"
"""

WRAPPER = """#!%(python)s
import json
import os
import sys

with open(%(log)r, "a") as out:
    out.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd()}) + "\\n")
os.execv(%(blood)r, [%(blood)r, *sys.argv[1:]])
"""


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


class BloodExtensionTest(DevTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        found = shutil.which("blood")
        if not found:
            raise RuntimeError("test_blood_extension needs the pinned blood compiler on PATH")
        cls.real_blood = os.path.abspath(found)
        version = subprocess.run([cls.real_blood, "--version"], capture_output=True, text=True, check=True).stdout
        match = re.search(r"\d+\.\d+\.\d+", version)
        if not match:
            raise RuntimeError(f"cannot read the blood version from {version!r}")
        cls.version_token = match.group(0)

    @staticmethod
    def program(path, text):
        path.write_text(text)
        path.chmod(0o755)

    def fixture(self):
        base = pathlib.Path(self.dir.name, self._testMethodName)
        root = base / "repo"
        tools = base / "tools"
        control = base / "control"
        for folder in (root, tools, control):
            folder.mkdir(parents=True, exist_ok=True)
        root = root.resolve()
        tools = tools.resolve()
        control = control.resolve()

        write(root / "dev.toml", TASKS)
        write(root / "workspace.blood", WORKSPACE.replace("0.0.28", self.version_token))
        write(root / "package.lock", LOCK)
        write(root / "app/package.blood", APP_PACKAGE)
        write(root / "app/main.blood", APP_MAIN)
        write(root / "app/app_tests.blood", APP_TESTS)
        write(root / "lib/package.blood", LIB_PACKAGE)
        write(root / "lib/lib.blood", LIB)

        log = control / "blood.log"
        self.program(tools / "blood", WRAPPER % {"python": sys.executable, "log": str(log), "blood": self.real_blood})
        dev_blood = os.environ["DEV_BLOOD"]
        if not os.path.isabs(dev_blood):
            raise RuntimeError("DEV_BLOOD must be an absolute path")
        helper = dev_blood + ".inputs-v1"
        if not os.path.exists(helper):
            raise RuntimeError(f"missing {helper} beside DEV_BLOOD")
        os.symlink(dev_blood, tools / "dev-blood")
        os.symlink(helper, tools / "dev-blood.inputs-v1")

        git("init", "-q", cwd=root)
        commit("fixture", cwd=root)
        os.chdir(root)
        env = {**os.environ, "PATH": f"{tools}{os.pathsep}{path_without('dev-blood')}"}
        env = {name: value for name, value in env.items() if not name.startswith("BLOOD_")}
        return root, tools, log, env

    @staticmethod
    def request(root, task, argv):
        return {
            "version": 1,
            "root": str(root),
            "cwd": str(root),
            "project": None,
            "task": task,
            "variant": None,
            "argv": argv,
        }

    def helper(self, root, tools, env, request):
        ran = subprocess.run(
            [str(tools / "dev-blood.inputs-v1")],
            input=json.dumps(request),
            capture_output=True,
            text=True,
            cwd=root,
            env=env,
            timeout=15,
        )
        self.assertEqual(ran.returncode, 0, ran.stderr)
        reply = json.loads(ran.stdout)
        self.assertEqual(set(reply), {"version", "inputs"}, reply)
        self.assertEqual(reply["version"], 1)
        return reply, ran

    def described(self, reply, ran, marker=None):
        inputs = reply["inputs"]
        self.assertIsNotNone(inputs)
        self.assertEqual(set(inputs), {"files", "trees", "tools", "env", "consumes", "outputs"})
        for key, values in inputs.items():
            self.assertIsInstance(values, list, key)
            for value in values:
                self.assertIsInstance(value, str, key)
        if marker is not None:
            self.assertNotIn(marker, ran.stdout + ran.stderr)
            self.assertNotIn(marker, json.dumps(inputs))
        return inputs

    @staticmethod
    def covered(inputs, path):
        if path in inputs["files"]:
            return True
        for tree in inputs["trees"]:
            tree = tree.rstrip("/")
            if tree == "." or tree == path.rstrip("/") or path.startswith(tree + "/"):
                return True
        return False

    @staticmethod
    def calls(log):
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text().splitlines()]

    @staticmethod
    def action(argv):
        """The Blood verb of an invocation, skipping global flags that take a value."""
        valued = {"--db", "--slot", "--store-branch", "--color", "--format", "--self-profile-trace"}
        index = 0
        while index < len(argv):
            word = argv[index]
            if word in valued:
                index += 2
                continue
            if word.startswith("-"):
                index += 1
                continue
            return index, word
        return None, None

    def actions(self, log, verbs=("build", "check", "test")):
        found = []
        for entry in self.calls(log):
            argv = entry["argv"]
            index, verb = self.action(argv)
            if verb in verbs:
                found.append((verb, argv[index + 1:], entry["cwd"]))
        return found

    # @mara verifies REQ-BLOOD-INPUTS
    def test_helper_describes_build_and_check_without_running_them(self):
        root, tools, log, env = self.fixture()
        marker = "secret-cpu-value-2f9e1c"
        marked = {**env, "BLOOD_CPU": marker}

        reply, ran = self.helper(
            root,
            tools,
            marked,
            self.request(root, "build", ["dev-blood", "build", "app.main", "-o", "dist/app"]),
        )
        inputs = self.described(reply, ran, marker)
        trees = {tree.rstrip("/") for tree in inputs["trees"]}
        self.assertTrue({"app", "lib"} <= trees, inputs["trees"])
        self.assertTrue(self.covered(inputs, "workspace.blood"), inputs)
        self.assertTrue(self.covered(inputs, "package.lock"), inputs)
        self.assertEqual(inputs["outputs"], ["dist/app"])
        self.assertEqual(inputs["consumes"], [])
        self.assertIn("BLOOD_CPU", inputs["env"])
        self.assertTrue(inputs["tools"])
        self.assertIn(self.version_token, " ".join(inputs["tools"]))
        self.assertEqual(self.actions(log), [])
        self.assertFalse((root / "dist/app").exists())

        reply, ran = self.helper(
            root,
            tools,
            marked,
            self.request(
                root,
                "build",
                ["dev-blood", "build", "app.main", "-o", "dist/app", "--target", "aarch64-unknown-linux-gnu"],
            ),
        )
        targeted = self.described(reply, ran, marker)
        self.assertIn("aarch64-unknown-linux-gnu", " ".join(targeted["tools"]))
        self.assertEqual(targeted["outputs"], ["dist/app"])
        self.assertEqual(self.actions(log), [])

        reply, ran = self.helper(root, tools, marked, self.request(root, "check", ["dev-blood", "check"]))
        inputs = self.described(reply, ran, marker)
        self.assertEqual(inputs["outputs"], [], inputs)
        for path in ("workspace.blood", "package.lock", "app/main.blood", "lib/lib.blood"):
            self.assertTrue(self.covered(inputs, path), (path, inputs))
        self.assertIn("BLOOD_CPU", inputs["env"])
        self.assertIn(self.version_token, " ".join(inputs["tools"]))
        self.assertEqual(self.actions(log), [])

    # @mara verifies REQ-BLOOD-INPUTS
    # @mara verifies REQ-CACHE-RESTORE
    def test_a_built_program_runs_in_another_worktree_without_a_second_build(self):
        root, _, log, env = self.fixture()
        env = {name: value for name, value in env.items()
               if name not in ("CI", "DEV_CACHE") and not name.startswith(("GITHUB_", "GITLAB_"))}
        linked = root.parent / "linked"
        git("worktree", "add", "-q", "--detach", str(linked), cwd=root)
        for folder in (root, linked):
            ran = self.call("build", cwd=folder, env=env)
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertIn("with 1 file", ran.stderr)
        self.assertEqual([verb for verb, _, _ in self.actions(log)], ["build"])
        self.assertEqual((linked / "dist/app").read_bytes(), (root / "dist/app").read_bytes())
        self.assertEqual((linked / "dist/app").stat().st_mode, (root / "dist/app").stat().st_mode)
        made = subprocess.run([str(linked / "dist/app")], capture_output=True, text=True, timeout=15)
        self.assertEqual((made.returncode, made.stdout), (0, "hello from lib\n"))

        write(linked / "lib/new.blood", "namespace lib\n")
        ran = self.call("build", cwd=linked, env=env)
        self.assertIn("running", ran.stderr)
        self.assertEqual([verb for verb, _, _ in self.actions(log)], ["build", "build"])

    # @mara verifies REQ-BLOOD-INPUTS
    def test_tests_that_read_undeclared_inputs_run_again_while_a_check_is_reused(self):
        root, _, log, env = self.fixture()
        env = {name: value for name, value in env.items()
               if name not in ("CI", "DEV_CACHE") and not name.startswith(("GITHUB_", "GITLAB_"))}
        write(root / "app/app_tests.blood", """namespace app

test "reads a file outside every member" {
    provide { std.sys.Host } {
        let text: str = std.sys.Fs.read_text("fixtures/value") ?? ""
        assert text == "good"
    }
}
""")
        write(root / "fixtures/value", "good")
        commit("read a fixture", cwd=root)
        self.assertEqual(self.call("test", cwd=root, env=env).returncode, 0)
        write(root / "fixtures/value", "bad")
        ran = self.call("test", cwd=root, env=env)
        self.assertNotIn("reused pass", ran.stderr)
        self.assertEqual([verb for verb, _, _ in self.actions(log)], ["test", "test"])
        self.assertNotEqual(ran.returncode, 0, ran.stdout + ran.stderr)

        log.unlink()
        for expected in ("running", "reused pass"):
            ran = self.call("check", cwd=root, env=env)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertIn(expected, ran.stderr)
        self.assertEqual([verb for verb, _, _ in self.actions(log)], ["check"])

    # @mara verifies REQ-BLOOD-TASK
    # @mara verifies REQ-BLOOD-INPUTS
    def test_dev_cli_runs_each_blood_action_once_and_preserves_arguments(self):
        root, tools, log, env = self.fixture()

        ran = self.call("build", cwd=root, env=env)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertNotIn("ignoring", ran.stderr)
        actions = self.actions(log)
        self.assertEqual([(verb, args) for verb, args, _ in actions], [("build", ["app.main", "-o", "dist/app"])])
        for _, _, cwd in actions:
            self.assertEqual(os.path.realpath(cwd), str(root))

        binary = root / "dist/app"
        self.assertTrue(binary.is_file())
        dev_run = subprocess.run([str(binary)], capture_output=True, text=True, cwd=root, timeout=15)
        direct = subprocess.run(
            [self.real_blood, "build", "app.main", "-o", "dist/direct"],
            capture_output=True,
            text=True,
            cwd=root,
            env=env,
            timeout=60,
        )
        self.assertEqual(direct.returncode, 0, direct.stdout + direct.stderr)
        direct_run = subprocess.run([str(root / "dist/direct")], capture_output=True, text=True, cwd=root, timeout=15)
        self.assertEqual((dev_run.returncode, dev_run.stdout, dev_run.stderr), (0, "hello from lib\n", ""))
        self.assertEqual(
            (dev_run.returncode, dev_run.stdout, dev_run.stderr),
            (direct_run.returncode, direct_run.stdout, direct_run.stderr),
        )

        log.unlink(missing_ok=True)
        ran = self.call("check", cwd=root, env=env)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertNotIn("ignoring", ran.stderr)
        self.assertEqual([(verb, args) for verb, args, _ in self.actions(log)], [("check", [])])

        log.unlink(missing_ok=True)
        ran = self.call("test", "--", "-k", "focused alpha", cwd=root, env=env)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertNotIn("ignoring", ran.stderr)
        self.assertEqual([(verb, args) for verb, args, _ in self.actions(log)], [("test", ["-k", "focused alpha"])])
        self.assertIn("picked=1", ran.stdout + ran.stderr)

        log.unlink(missing_ok=True)
        ran = self.call("test", cwd=root, env=env)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertNotIn("ignoring", ran.stderr)
        self.assertEqual([(verb, args) for verb, args, _ in self.actions(log)], [("test", [])])
        self.assertIn("picked=2", ran.stdout + ran.stderr)

    # @mara verifies REQ-BLOOD-INPUTS
    def test_helper_declines_unknown_flags_failed_tests_and_missing_output(self):
        root, tools, log, env = self.fixture()
        cases = (
            ("build unknown flag", "build", ["dev-blood", "build", "app.main", "-o", "dist/app", "--unknown-flag"]),
            ("check unknown flag", "check", ["dev-blood", "check", "--unknown-flag"]),
            ("test unknown flag", "test", ["dev-blood", "test", "--unknown-flag"]),
            ("test --failed", "test", ["dev-blood", "test", "--failed"]),
            ("build missing -o", "build", ["dev-blood", "build", "app.main"]),
            ("unsupported task", "lint", ["dev-blood", "lint"]),
        )
        for name, task, argv in cases:
            with self.subTest(name):
                log.unlink(missing_ok=True)
                reply, ran = self.helper(root, tools, env, self.request(root, task, argv))
                self.assertEqual(reply, {"version": 1, "inputs": None}, ran.stderr)
                self.assertEqual(self.actions(log), [])

        log.unlink(missing_ok=True)
        subprocess.run([self.real_blood, "test"], cwd=root, env=env, check=True, capture_output=True)
        ran = self.call("test", "--", "--failed", cwd=root, env=env)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertNotIn("ignoring", ran.stderr)
        self.assertEqual([(verb, args) for verb, args, _ in self.actions(log)], [("test", ["--failed"])])

    # @mara verifies REQ-BLOOD-INPUTS
    # @mara verifies REQ-BLOOD-REUSE
    def test_new_source_in_an_unrelated_member_can_break_a_build(self):
        root, tools, log, env = self.fixture()
        workspace = root / "workspace.blood"
        write(workspace, workspace.read_text().replace('"lib"]', '"lib", "other"]'))
        write(root / "other/package.blood", LIB_PACKAGE.replace('"lib"', '"other"'))
        write(root / "other/ok.blood", "namespace other\npub fn value() -> u8 { 1 }\n")
        args = ["build", "app.main", "-o", "dist/app"]
        request = self.request(root, "build", ["dev-blood", *args])
        inputs = self.described(*self.helper(root, tools, env, request))
        self.assertTrue(self.covered(inputs, "other/new.blood"))
        self.assertTrue(self.covered(inputs, "lib/lib.blood"))
        self.assertEqual(self.actions(log), [])
        subprocess.run([self.real_blood, *args], cwd=root, env=env, capture_output=True, check=True)
        narrow = self.described(*self.helper(root, tools, env, self.request(root, "build", ["dev-blood", "build", "--after-check", *args[1:]])))
        self.assertEqual(narrow["trees"], ["app", "lib"])
        self.assertEqual(narrow["files"], ["app/package.blood", "lib/package.blood", "package.lock", "workspace.blood"])
        self.assertEqual({**narrow, "files": [], "trees": []}, {**inputs, "files": [], "trees": []})
        write(root / "other/new.blood", "namespace other\npub fn broken(\n")
        broken = subprocess.run([self.real_blood, *args], cwd=root, env=env, capture_output=True, text=True)
        self.assertNotEqual(broken.returncode, 0)
        self.assertIn("new.blood", broken.stdout + broken.stderr)

    # @mara verifies REQ-BLOOD-INPUTS
    def test_helper_declines_missing_toolchain_and_unresolved_package(self):
        root, tools, log, env = self.fixture()
        request = self.request(root, "build", ["dev-blood", "build", "app.main", "-o", "dist/app"])
        reply, _ = self.helper(root, tools, {**env, "BLOOD_CC": "missing-cc-for-test"}, request)
        self.assertIsNone(reply["inputs"])
        (root / "lib/package.blood").unlink()
        reply, _ = self.helper(root, tools, env, request)
        self.assertIsNone(reply["inputs"])
        self.assertEqual(self.actions(log), [])

    # @mara verifies REQ-BLOOD-TASK
    # @mara verifies REQ-BLOOD-REUSE
    def test_only_the_flag_directly_after_build_stays_with_the_extension(self):
        root, tools, log, env = self.fixture()
        self.program(tools / "blood", f"#!{sys.executable}\nimport sys\nprint(sys.argv[1:])\n")
        flag = "--after-check"
        for words, passed in ((["build", flag, "app.main"], ["build", "app.main"]),
                              (["build", flag, "app.main", flag], ["build", "app.main", flag]),
                              (["build", "-o", flag, "app.main"], ["build", "-o", flag, "app.main"]),
                              (["check", flag], ["check", flag]),
                              (["test", flag], ["test", flag])):
            with self.subTest(words):
                ran = subprocess.run([tools / "dev-blood", *words], cwd=root, env=env, capture_output=True, text=True, timeout=15)
                self.assertEqual(ran.stdout, f"{passed}\n")

    # @mara verifies REQ-BLOOD-TASK
    def test_unsupported_task_is_rejected_and_compiler_failure_status_is_preserved(self):
        root, tools, log, env = self.fixture()

        direct = subprocess.run(
            [str(tools / "dev-blood"), "lint"],
            capture_output=True,
            text=True,
            cwd=root,
            env=env,
            timeout=15,
        )
        self.assertNotEqual(direct.returncode, 0)
        self.assertTrue((direct.stdout + direct.stderr).strip())
        self.assertEqual(self.calls(log), [])

        with (root / "dev.toml").open("a") as out:
            out.write('\n[task.lint]\nextension = "blood"\n')
        log.unlink(missing_ok=True)
        ran = self.call("lint", cwd=root, env=env)
        self.assertNotEqual(ran.returncode, 0)
        self.assertTrue((ran.stdout + ran.stderr).strip())
        self.assertEqual(self.actions(log), [])

        write(
            root / "app/main.blood",
            'namespace app\n\npub fn greet() -> str {\n    lib.greet()\n}\n\npub fn main() -> u64 {\n    "not a number"\n}\n',
        )
        direct = subprocess.run(
            [self.real_blood, "build", "app.main", "-o", "dist/direct"],
            capture_output=True,
            text=True,
            cwd=root,
            env=env,
            timeout=60,
        )
        self.assertNotEqual(direct.returncode, 0, direct.stdout + direct.stderr)
        log.unlink(missing_ok=True)
        ran = self.call("build", cwd=root, env=env)
        self.assertEqual(ran.returncode, direct.returncode, ran.stdout + ran.stderr)
        self.assertIn("type_mismatch", ran.stdout + ran.stderr)
        self.assertEqual(
            [(verb, args) for verb, args, _ in self.actions(log)],
            [("build", ["app.main", "-o", "dist/app"])],
        )

    # @mara verifies REQ-BLOOD-INPUTS
    def test_declines_unavailable_native_compiler_and_external_standard_library(self):
        root, tools, log, env = self.fixture()
        request = self.request(root, "test", ["dev-blood", "test"])
        native = {**env, "BLOOD_TEST_CC": "clang", "BLOOD_CC": "missing-cc-for-test"}
        reply, _ = self.helper(root, tools, native, request)
        self.assertIsNone(reply["inputs"])
        for task in ("check", "test"):
            request = self.request(root, task, ["dev-blood", task])
            reply, _ = self.helper(root, tools, {**env, "BLOOD_STD_STORE": "off"}, request)
            self.assertIsNone(reply["inputs"])
        self.assertEqual(self.actions(log), [])

    # @mara verifies REQ-BLOOD-INPUTS
    def test_linked_output_directory_declines_but_the_build_still_runs(self):
        root, tools, log, env = self.fixture()
        (root / "out").mkdir()
        (root / "dist").symlink_to("out")
        request = self.request(root, "build", ["dev-blood", "build", "app.main", "-o", "dist/app"])
        reply, _ = self.helper(root, tools, env, request)
        self.assertIsNone(reply["inputs"])
        self.assertEqual(self.actions(log), [])
        ran = self.call("build", cwd=root, env=env)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertNotIn("ignoring", ran.stderr)
        self.assertTrue((root / "out/app").is_file())
        self.assertEqual(len(self.actions(log)), 1)

    # @mara verifies REQ-BLOOD-INPUTS
    def test_test_dependencies_need_a_lock_even_for_build_and_check(self):
        root, tools, log, env = self.fixture()
        package = root / "app/package.blood"
        write(package, APP_PACKAGE.replace("    deps:", '    test_deps: [Dep { name: "semver", source: .Blood }]\n    deps:'))
        commands = [["build", "app.main", "-o", "dist/app"], ["check"], ["test"]]
        for words in commands:
            request = self.request(root, words[0], ["dev-blood", *words, "--offline"])
            reply, _ = self.helper(root, tools, env, request)
            self.assertIsNone(reply["inputs"], words)
            ran = subprocess.run([self.real_blood, *words, "--offline"], cwd=root, env=env, capture_output=True, text=True)
            self.assertNotEqual(ran.returncode, 0)
            self.assertIn("semver", ran.stdout + ran.stderr)
        shutil.copyfile(pathlib.Path(__file__).resolve().parents[2] / "package.lock", root / "package.lock")
        for words in commands[:2]:
            request = self.request(root, words[0], ["dev-blood", *words, "--offline"])
            inputs = self.described(*self.helper(root, tools, env, request))
            self.assertIn("blood package semver", " ".join(inputs["tools"]))
        self.assertEqual(self.actions(log), [])

    # @mara verifies REQ-BLOOD-INPUTS
    def test_native_overrides_and_local_standard_library_cannot_share_a_default_pass(self):
        root, tools, log, env = self.fixture()
        request = self.request(root, "build", ["dev-blood", "build", "app.main", "-o", "dist/app"])
        defaults = self.described(*self.helper(root, tools, env, request))
        self.assertIn("BLOOD_KEEP_SYMS", defaults["env"])
        for name, value in (("BLOOD_NATIVE_TARGET", "wasm32-unknown"),
                            ("BLOOD_PGO_USE", "missing.profdata"),
                            ("BLOOD_UNKNOWN_SETTING", "1")):
            with self.subTest(setting=name):
                reply, _ = self.helper(root, tools, {**env, name: value}, request)
                self.assertIsNone(reply["inputs"])
        write(root / "std/package.blood", 'Package { name: "std" }\n')
        for argv in (request["argv"], ["dev-blood", "test"], ["dev-blood", "check"]):
            reply, _ = self.helper(root, tools, env, self.request(root, argv[1], argv))
            self.assertIsNone(reply["inputs"])
        self.assertEqual(self.actions(log), [])
