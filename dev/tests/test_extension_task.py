"""Checks `extension = "NAME"` tasks end to end: execution, needs, queue, list, doctor, and missing programs."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

from support import DevTest, commit, git, queue_environment

POPULATED = {
    "version": 1,
    "inputs": {
        "files": ["app/manifest"],
        "trees": ["app/src"],
        "tools": ["compiler 1.2 linux-x64"],
        "env": ["MODE"],
        "consumes": ["lib/out/api"],
        "outputs": ["app/out/program"],
    },
}
DECLINE = {"version": 1, "inputs": None}


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


class ExtensionTaskTest(DevTest):
    def make_repo(self, name, toml_text):
        root = pathlib.Path(self.dir.name, name)
        root.mkdir()
        git("init", "-q", cwd=root)
        write(root / "dev.toml", toml_text)
        return root

    def make_ext(self, folder, name, body):
        prog = pathlib.Path(folder, f"dev-{name}")
        prog.parent.mkdir(parents=True, exist_ok=True)
        prog.write_text(body)
        prog.chmod(0o755)
        return prog

    def make_recorder(self, folder, name, log, who):
        body = (
            f"#!{sys.executable}\n"
            "import json, os, sys\n"
            "text = sys.stdin.read()\n"
            f"entry = {{'who': {who!r}, 'argv': sys.argv[1:], 'cwd': os.getcwd(), 'env': dict(os.environ), 'stdin': text}}\n"
            f"open({str(log)!r}, 'a').write(json.dumps(entry) + '\\n')\n"
            "sys.stdout.write('actual:' + text)\n"
        )
        return self.make_ext(folder, name, body)

    def make_helper(self, folder, name, log, reply):
        text = (reply if isinstance(reply, str) else json.dumps(reply)) + "\n"
        body = (
            f"#!{sys.executable}\n"
            "import json, os, sys\n"
            "text = sys.stdin.read()\n"
            f"entry = {{'who': 'helper', 'argv': sys.argv[1:], 'cwd': os.getcwd(), 'env': dict(os.environ), 'stdin': text}}\n"
            f"open({str(log)!r}, 'a').write(json.dumps(entry) + '\\n')\n"
            f"sys.stdout.write({text!r})\n"
        )
        return self.make_ext(folder, f"{name}.inputs-v1", body)

    def calls(self, log):
        path = pathlib.Path(log)
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text().splitlines()]

    # @mara verifies REQ-EXTENSION-TASK
    # @mara verifies ADR-EXTENSION-TASK
    def test_runs_extension_with_task_name_args_needs_list_and_plan(self):
        root = self.make_repo(
            "ext-basic",
            """format = 1

[env]
SHARED = "yes"

[task.prep]
run = "sh -c 'echo prep >> log'"

[task.pack]
extension = "hello"
needs = ["prep"]
args = ["--flag"]
env = { OWN = "1" }

[task.ship]
needs = ["pack"]
run = "sh -c 'echo ship >> log'"
""",
        )
        tools = root / "tools"
        self.make_ext(
            tools,
            "hello",
            "#!/bin/sh\n"
            'echo "hello:$*:$SHARED:$OWN:$PWD" >> log\n',
        )
        env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"}

        # `dev list` and `dev list --json` show the extension task.
        listed = self.call("list", cwd=root, env=env)
        self.assertEqual((listed.returncode, listed.stderr), (0, ""))
        self.assertIn("pack\n  needs: prep\n  run: dev-hello pack --flag", listed.stdout)

        listed_json = self.call("list", "--json", cwd=root, env=env)
        self.assertEqual((listed_json.returncode, listed_json.stderr), (0, ""))
        tasks_by_name = {t["name"]: t for t in json.loads(listed_json.stdout)["tasks"]}
        self.assertEqual(tasks_by_name["pack"]["extension"], "hello")
        self.assertEqual(tasks_by_name["pack"]["run"], [["dev-hello", "pack", "--flag"]])
        self.assertNotIn("extension", tasks_by_name["prep"])

        # `--plan` shows the exact command even without the extension installed.
        plan = self.call("pack", "--plan", "--", "extra", cwd=root, env={"PATH": "/usr/bin:/bin"})
        self.assertEqual((plan.returncode, plan.stderr), (0, ""))
        self.assertIn("run: dev-hello pack --flag extra", plan.stdout)

        # Running `ship` executes prep -> dev-hello pack --flag -> ship in order.
        ran = self.call("ship", cwd=root, env=env)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(
            (root / "log").read_text().splitlines(),
            ["prep", f"hello:pack --flag:yes:1:{os.path.realpath(root)}", "ship"],
        )

        # Calling `pack` directly with caller arguments appends them after declared args.
        (root / "log").unlink()
        ran2 = self.call("pack", "--", "one", "two", cwd=root, env=env)
        self.assertEqual(ran2.returncode, 0, ran2.stderr)
        self.assertEqual(
            (root / "log").read_text().splitlines(),
            ["prep", f"hello:pack --flag one two:yes:1:{os.path.realpath(root)}"],
        )

    # @mara verifies REQ-EXTENSION-TASK
    # @mara verifies REQ-DOCTOR
    def test_missing_extension_fails_before_any_step_starts_and_doctor_names_it(self):
        root = self.make_repo(
            "ext-missing",
            """format = 1

[task.prep]
run = "sh -c 'echo ran > marker'"

[task.pack]
extension = "ghost"
needs = ["prep"]
""",
        )
        clean_env = {"PATH": "/usr/bin:/bin"}

        # Calling `pack` fails BEFORE `prep` runs.
        ran = self.call("pack", cwd=root, env=clean_env)
        self.assertEqual(ran.returncode, 127)
        self.assertIn("cannot find the program dev-ghost", ran.stderr)
        self.assertFalse((root / "marker").exists())

        # `dev doctor` names the missing extension program even without a `[doctor]` section.
        doc = self.call("doctor", cwd=root, env=clean_env)
        self.assertEqual(doc.returncode, 1)
        self.assertIn("cannot find the program dev-ghost", doc.stderr)

        # Once `dev-ghost` is on PATH, `dev doctor` succeeds without starting it.
        tools = root / "tools"
        self.make_ext(tools, "ghost", "#!/bin/sh\necho started > started\n")
        doc_ok = self.call("doctor", cwd=root, env={"PATH": f"{tools}:/usr/bin:/bin"})
        self.assertEqual((doc_ok.returncode, doc_ok.stderr), (0, ""))
        self.assertIn("dev.toml is valid", doc_ok.stdout)
        self.assertFalse((root / "started").exists())

    # @mara verifies REQ-EXTENSION-TASK
    # @mara verifies ADR-EXTENSION-TASK
    def test_installed_extension_alone_adds_no_task_and_extension_task_waits_in_queue(self):
        root = self.make_repo(
            "ext-queue",
            """format = 1

[task.slow]
extension = "hold"
""",
        )
        tools = root / "tools"
        self.make_ext(
            tools,
            "hold",
            "#!/bin/sh\n"
            'echo "$1:start" >> events\n'
            "sleep 0.25\n"
            'echo "$1:end" >> events\n',
        )
        # Also install another extension `dev-extra` that is NOT declared in dev.toml.
        self.make_ext(tools, "extra", "#!/bin/sh\necho extra\n")

        qdir = pathlib.Path(self.dir.name, "ext-queue-state")
        qenv = queue_environment(str(qdir), "slots = 1\n")
        qenv["PATH"] = f"{tools}:{qenv['PATH']}"

        # `dev-extra` adds no task to `dev list`.
        listed = self.call("list", "--json", cwd=root, env=qenv)
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual([t["name"] for t in json.loads(listed.stdout)["tasks"]], ["slow"])

        # Two concurrent `dev slow` calls serialize on the 1-slot queue.
        p1 = subprocess.Popen([self.dev, "slow"], cwd=root, env=qenv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        time.sleep(0.05)
        p2 = subprocess.Popen([self.dev, "slow"], cwd=root, env=qenv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        _, err1 = p1.communicate(timeout=15)
        _, err2 = p2.communicate(timeout=15)
        self.assertEqual((p1.returncode, p2.returncode), (0, 0), err1 + err2)
        self.assertEqual(
            (root / "events").read_text().splitlines(),
            ["slow:start", "slow:end", "slow:start", "slow:end"],
        )

    # @mara verifies REQ-EXTENSION-TASK
    # @mara verifies REQ-CARGO-VERSION
    # @mara verifies REQ-NPM-VERSION
    def test_real_dev_npm_and_dev_cargo_work_as_extension_tasks_across_projects(self):
        root = self.make_repo(
            "ext-monorepo",
            """format = 1
""",
        )
        write(root / "web/package.json", '{"name": "web-app", "version": "0.1.0"}\n')
        write(root / "web/dev.toml", 'format = 1\n[task.version]\nextension = "npm"\n')
        write(root / "crates/Cargo.toml", '[package]\nname = "demo-ext-task"\nversion = "0.2.0"\nedition = "2021"\n')
        write(root / "crates/src/lib.rs", "pub fn f() {}\n")
        write(root / "crates/dev.toml", 'format = 1\n[task.version]\nextension = "cargo"\n')
        commit("monorepo", cwd=root)

        env = {
            **os.environ,
            "PATH": os.pathsep.join([
                os.path.dirname(os.environ["DEV_NPM"]),
                os.path.dirname(os.environ["DEV_CARGO"]),
                os.environ["PATH"],
            ]),
        }

        web = self.call("version", "--project", "web", cwd=root, env=env)
        self.assertEqual((web.returncode, web.stdout, web.stderr), (0, "0.1.0\n", ""))

        crates = self.call("version", "--project", "crates", cwd=root, env=env)
        self.assertEqual((crates.returncode, crates.stdout, crates.stderr), (0, "0.2.0\n", ""))

        # `dev doctor` reports missing extensions per project, isolated from host /usr/bin installs.
        only_git = root / "only-git"
        only_git.mkdir()
        git_bin = shutil.which("git")
        self.assertIsNotNone(git_bin)
        os.symlink(git_bin, only_git / "git")
        doc_missing = self.call("doctor", cwd=root, env={"PATH": str(only_git)})
        self.assertEqual(doc_missing.returncode, 1)
        self.assertIn("crates: cannot find the program dev-cargo", doc_missing.stderr)
        self.assertIn("web: cannot find the program dev-npm", doc_missing.stderr)

        doc_ok = self.call("doctor", cwd=root, env=env)
        self.assertEqual((doc_ok.returncode, doc_ok.stderr), (0, ""))

        # A task literally named `{args}` keeps its task name intact as the extension subcommand.
        literal = self.make_repo("ext-literal-args", 'format = 1\n[task."{args}"]\nextension = "hello"\n')
        plan = self.call("{args}", "--plan", "--", "publish", cwd=literal, env={"PATH": str(only_git)})
        self.assertEqual((plan.returncode, plan.stderr), (0, ""))
        self.assertIn("run: dev-hello '{args}' publish", plan.stdout)

    # @mara verifies REQ-EXTENSION-INPUTS
    def test_helper_describes_root_task_and_matches_the_extension_call(self):
        root = os.path.realpath(str(self.make_repo(
            "ext-inputs-root",
            """format = 1

[env]
MODE = "from-config"

[task.pack]
extension = "hello"
args = ["--label", "two words"]
env = { OWN = "task value" }
""",
        )))
        log = os.path.join(self.dir.name, "ext-inputs-root-calls")
        tools = pathlib.Path(root, "tools")
        self.make_recorder(tools, "hello", log, "actual")
        self.make_helper(tools, "hello", log, POPULATED)
        env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"}

        ran = self.call("pack", "--", "caller arg", "two words", cwd=root, env=env, input="task input\nsecond line\n")
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "actual:task input\nsecond line\n", ""))
        entries = self.calls(log)
        self.assertEqual([entry["who"] for entry in entries], ["helper", "actual"])
        helper, actual = entries
        self.assertEqual(helper["argv"], [])
        self.assertEqual(json.loads(helper["stdin"]), {
            "version": 1,
            "root": root,
            "cwd": root,
            "project": None,
            "task": "pack",
            "variant": None,
            "argv": ["dev-hello", "pack", "--label", "two words", "caller arg", "two words"],
        })
        self.assertEqual(helper["cwd"], actual["cwd"])
        self.assertEqual(helper["cwd"], root)
        self.assertEqual(helper["env"], actual["env"])
        self.assertEqual(actual["env"]["DEV_PROJECT"], "")
        self.assertEqual(actual["env"]["MODE"], "from-config")
        self.assertEqual(actual["env"]["OWN"], "task value")
        self.assertEqual(actual["argv"], ["pack", "--label", "two words", "caller arg", "two words"])
        self.assertEqual(actual["stdin"], "task input\nsecond line\n")

    # @mara verifies REQ-EXTENSION-INPUTS
    def test_helper_describes_project_variant_task_with_matching_extension_call(self):
        root = os.path.realpath(str(self.make_repo("ext-inputs-project", "format = 1\n")))
        app = pathlib.Path(root, "app")
        write(app / "dev.toml", """format = 1

[env]
MODE = "from-project"

[task.build]
extension = "hello"
args = ["--label", "two words"]
env = { OWN = "task value" }
cwd = "src"

[task.build.variant.debug]
args = ["--mode", "a b"]
env = { OWN = "variant value" }
""")
        (app / "src").mkdir()
        log = os.path.join(self.dir.name, "ext-inputs-project-calls")
        tools = pathlib.Path(root, "tools")
        self.make_recorder(tools, "hello", log, "actual")
        self.make_helper(tools, "hello", log, POPULATED)
        env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"}

        ran = self.call(
            "build", "--project", "app", "--variant", "debug", "--", "caller arg", "two words",
            cwd=root, env=env, input="task input\nsecond line\n",
        )
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "actual:task input\nsecond line\n", ""))
        entries = self.calls(log)
        self.assertEqual([entry["who"] for entry in entries], ["helper", "actual"])
        helper, actual = entries
        expected_argv = ["dev-hello", "build", "--label", "two words", "--mode", "a b", "caller arg", "two words"]
        expected_cwd = os.path.join(root, "app", "src")
        self.assertEqual(helper["argv"], [])
        self.assertEqual(json.loads(helper["stdin"]), {
            "version": 1,
            "root": root,
            "cwd": expected_cwd,
            "project": "app",
            "task": "build",
            "variant": "debug",
            "argv": expected_argv,
        })
        self.assertEqual(helper["cwd"], actual["cwd"])
        self.assertEqual(helper["cwd"], expected_cwd)
        self.assertEqual(helper["env"], actual["env"])
        self.assertEqual(actual["env"]["DEV_PROJECT"], "app")
        self.assertEqual(actual["env"]["MODE"], "from-project")
        self.assertEqual(actual["env"]["OWN"], "variant value")
        self.assertEqual(actual["argv"], expected_argv[1:])
        self.assertEqual(actual["stdin"], "task input\nsecond line\n")

    # @mara verifies REQ-EXTENSION-INPUTS
    def test_declining_helper_describes_shared_root_prerequisite_once_and_it_runs_once(self):
        root = os.path.realpath(str(self.make_repo(
            "ext-inputs-group",
            """format = 1

[task.prep]
extension = "hello"

[task.left]
run = "sh -c 'echo left >> sides'"
needs = ["prep"]

[task.right]
run = "sh -c 'echo right >> sides'"
needs = ["prep"]

[task.check]
needs = ["left", "right"]
""",
        )))
        log = os.path.join(self.dir.name, "ext-inputs-group-calls")
        tools = pathlib.Path(root, "tools")
        self.make_recorder(tools, "hello", log, "actual")
        self.make_helper(tools, "hello", log, DECLINE)
        env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"}

        ran = self.call("check", cwd=root, env=env, input="")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        entries = self.calls(log)
        self.assertEqual([entry["who"] for entry in entries], ["helper", "actual"])
        helper, actual = entries
        self.assertEqual(helper["argv"], [])
        self.assertEqual(json.loads(helper["stdin"]), {
            "version": 1,
            "root": root,
            "cwd": root,
            "project": None,
            "task": "prep",
            "variant": None,
            "argv": ["dev-hello", "prep"],
        })
        self.assertEqual(helper["cwd"], actual["cwd"])
        self.assertEqual(helper["env"], actual["env"])
        self.assertEqual(actual["env"]["DEV_PROJECT"], "")
        self.assertEqual(actual["argv"], ["prep"])
        self.assertEqual(actual["stdin"], "")
        self.assertEqual(sorted(pathlib.Path(root, "sides").read_text().splitlines()), ["left", "right"])

    # @mara verifies REQ-EXTENSION-INPUTS
    def test_preview_list_direct_and_legacy_extension_never_probe_a_helper(self):
        root = os.path.realpath(str(self.make_repo(
            "ext-inputs-skip",
            """format = 1

[task.pack]
extension = "hello"
args = ["--flag"]

[task.legacy]
extension = "hello"
args = ["old"]
""",
        )))
        base = pathlib.Path(self.dir.name)
        helper_log = base / "ext-inputs-skip-helper"
        actual_log = base / "ext-inputs-skip-actual"
        main = base / "ext-inputs-skip-main"
        self.make_recorder(main, "hello", actual_log, "actual")
        self.make_helper(main, "hello", helper_log, POPULATED)
        env = {**os.environ, "PATH": f"{main}:{os.environ['PATH']}"}

        preview = self.call("pack", "--plan", cwd=root, env=env)
        self.assertEqual((preview.returncode, preview.stderr), (0, ""))
        self.assertIn("run: dev-hello pack --flag", preview.stdout)
        for flags in ([], ["--json"]):
            listed = self.call("list", *flags, cwd=root, env=env)
            self.assertEqual((listed.returncode, listed.stderr), (0, ""))
        self.assertEqual(self.calls(helper_log), [])
        self.assertEqual(self.calls(actual_log), [])

        direct = self.call("hello", "direct arg", cwd=root, env=env, input="")
        self.assertEqual((direct.returncode, direct.stderr), (0, ""))
        self.assertEqual(self.calls(helper_log), [])
        self.assertEqual([entry["argv"] for entry in self.calls(actual_log)], [["direct arg"]])

        actual_log.unlink()
        old = base / "ext-inputs-skip-old"
        late = base / "ext-inputs-skip-late"
        self.make_recorder(old, "hello", actual_log, "actual")
        self.make_helper(late, "hello", helper_log, POPULATED)
        legacy_env = {**os.environ, "PATH": f"{old}:{late}:{os.environ['PATH']}"}
        legacy = self.call("legacy", cwd=root, env=legacy_env, input="")
        self.assertEqual((legacy.returncode, legacy.stderr), (0, ""))
        self.assertEqual(self.calls(helper_log), [])
        self.assertEqual([entry["argv"] for entry in self.calls(actual_log)], [["legacy", "old"]])
