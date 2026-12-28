"""Checks running, planning, needs, variants and arguments across projects in a monorepo."""
import json
import os
import pathlib
import shlex
import signal
import subprocess
import time

from support import DevTest, git, queue_environment


class ProjectRun(DevTest):
    def setUp(self):
        self.base = os.path.realpath(self.dir.name)
        self.root = os.path.join(self.base, "repo")
        os.makedirs(self.root)
        git("init", "-q", cwd=self.root)
        os.chdir(self.root)

    def write(self, rel, text):
        path = pathlib.Path(self.root, rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def ok(self, *words, **options):
        ran = self.call(*words, **options)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return ran.stdout

    def refused(self, *words, **options):
        ran = self.call(*words, **options)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""), ran.stderr)
        return ran.stderr

    def steps(self, *words, **options):
        return json.loads(self.ok(*words, "--plan", "--json", **options))["steps"]

    # @mara verifies REQ-PROJECT-RUN
    # @mara verifies REQ-PROJECT-CWD
    def test_selects_projects_at_root_in_folder_and_by_flags(self):
        log = os.path.join(self.root, "log")
        self.write("dev.toml", f'''format = 1
[task.test]
run = """sh -c 'echo "root:$PWD" >> "{log}"'"""
[task.only-root]
run = "echo root-only"
''')
        self.write("server/sub/keep", "")
        self.write("server/dev.toml", f'''format = 1
[task.test]
run = """sh -c 'echo "server:$PWD" >> "{log}"'"""
cwd = "sub"
[task.migrate]
run = "echo migrated"
''')
        self.write("web/dev.toml", f'''format = 1
[task.test]
run = """sh -c 'echo "web:$PWD" >> "{log}"'"""
''')
        self.write("docs/dev.toml", 'format = 1\n[task]\nbuild = "echo docs"\n')

        # At root: runs root and every project that declares `test` (skipping `docs`).
        self.ok("test")
        self.assertEqual(sorted(pathlib.Path(log).read_text().splitlines()), sorted([
            f"root:{self.root}",
            f"server:{self.root}/server/sub",
            f"web:{self.root}/web",
        ]))

        # Inside a project folder: runs only that project.
        pathlib.Path(log).unlink()
        self.ok("test", cwd="server/sub")
        self.assertEqual(pathlib.Path(log).read_text().splitlines(), [f"server:{self.root}/server/sub"])

        # --project (repeatable, trailing slash trimmed, deduplicated) and --root work from anywhere.
        pathlib.Path(log).unlink()
        self.ok("test", "--project", "web/", "--project=server", "--project", "web", cwd="docs")
        self.assertEqual(sorted(pathlib.Path(log).read_text().splitlines()), sorted([
            f"server:{self.root}/server/sub",
            f"web:{self.root}/web",
        ]))

        pathlib.Path(log).unlink()
        self.ok("test", "--root", cwd="web")
        self.assertEqual(pathlib.Path(log).read_text().splitlines(), [f"root:{self.root}"])

        pathlib.Path(log).unlink()
        self.ok("test", "--root", "--project", "web")
        self.assertEqual(sorted(pathlib.Path(log).read_text().splitlines()), sorted([
            f"root:{self.root}",
            f"web:{self.root}/web",
        ]))

        # Errors for unknown project, missing task in selected project, and unknown flag preserving --project/--root.
        self.assertIn("no project named gone", self.refused("test", "--project", "gone"))
        self.assertIn("project docs has no task test", self.refused("test", "--project", "docs"))
        self.assertIn("the root has no task migrate", self.refused("migrate", "--root"))
        err = self.refused("test", "--project", "server", "--root", "--fast")
        self.assertIn("dev test --project server --root -- --fast", err)

        # Help at root lists project usage; help inside a project shows that project.
        root_help = self.ok("test", "--help")
        self.assertIn("dev test --root", root_help)
        self.assertIn("dev test --project server", root_help)
        self.assertIn("dev test --project web", root_help)
        proj_help = self.ok("test", "--help", cwd="server")
        self.assertIn("Usage:", proj_help)

        # Task named `npm` in another project or root still wins over `dev-npm` when explicitly targeted.
        self.write("server/dev.toml", 'format = 1\n[task]\nnpm = "echo server-npm-task"\n')
        self.assertEqual(self.ok("npm", "--project", "server", cwd="web"), "server-npm-task\n")

    # @mara verifies REQ-PROJECT-VARIANT
    def test_variant_fallback_across_several_projects(self):
        self.write("dev.toml", 'format = 1\n[task]\ntest = "echo root-plain"\n')
        self.write("server/dev.toml", '''format = 1
[task.test]
run = "echo server-plain"
[task.test.variant.affected]
run = "echo server-affected"
''')
        self.write("web/dev.toml", 'format = 1\n[task]\ntest = "echo web-plain"\n')
        self.write("mobile/dev.toml", 'format = 1\n[task.only.variant.ios]\nrun = "echo ios"\n')

        # Several projects selected: server uses variant `affected`, root and web fall back to plain.
        found = self.steps("test", "--variant", "affected")
        self.assertEqual([(s.get("project"), s["task"], s["variant"], s["run"]) for s in found], [
            (None, "test", None, [["echo", "root-plain"]]),
            ("server", "test", "affected", [["echo", "server-affected"]]),
            ("web", "test", None, [["echo", "web-plain"]]),
        ])

        # Several selected projects that lack `affected`, while another project in the repo has it: falls back.
        subset = self.steps("test", "--root", "--project", "web", "--variant", "affected")
        self.assertEqual([(s.get("project"), s["variant"]) for s in subset], [(None, None), ("web", None)])

        # Variant present in no project of the repository: refused.
        err = self.refused("test", "--variant", "missing")
        self.assertIn("no project has variant missing for task test", err)
        self.assertIn("affected", err)

        # Single selected project lacking the variant: refused as usual.
        self.assertIn("web: test has no variant affected", self.refused("test", "--project", "web", "--variant", "affected"))

        # Variant-only task across projects: cannot fall back without a plain task.
        self.write("server/dev.toml", 'format = 1\n[task.only.variant.android]\nrun = "echo android"\n')
        err = self.refused("only", "--variant", "ios")
        self.assertIn("runs only as a variant and has no variant ios", err)

    # @mara verifies REQ-PROJECT-ARGUMENTS
    def test_arguments_refused_when_several_projects_selected(self):
        self.write("dev.toml", 'format = 1\n[task]\ntest = "echo root"\n')
        self.write("server/dev.toml", 'format = 1\n[task]\ntest = "echo server"\nonly-server = "echo one"\n')
        self.write("web/dev.toml", 'format = 1\n[task]\ntest = "echo web"\n')

        err = self.refused("test", "my_case")
        self.assertIn("arguments need one project", err)
        self.assertIn("root, server, web", err)
        self.assertIn("--project", err)

        # Single project by flag, by cwd, or when only one project declares the task: arguments work.
        self.assertEqual(self.ok("test", "--project", "server", "my_case"), "server my_case\n")
        self.assertEqual(self.ok("test", "my_case", cwd="web"), "web my_case\n")
        self.assertEqual(self.ok("only-server", "my_case"), "one my_case\n")

    # @mara verifies REQ-PROJECT-NEEDS
    def test_cross_project_and_root_needs_order_and_deduplicate(self):
        log = os.path.join(self.root, "log")
        self.write("dev.toml", f'''format = 1
[task.codegen]
run = """sh -c 'echo root:codegen >> "{log}"'"""
''')
        self.write("server/dev.toml", f'''format = 1
[task.build]
run = """sh -c 'echo server:build >> "{log}"'"""
needs = [{{ root = true, task = "codegen" }}]
[task.build.variant.release]
run = """sh -c 'echo server:build:release >> "{log}"'"""
needs = [{{ root = true, task = "codegen" }}]
''')
        self.write("web/dev.toml", f'''format = 1
[task.test]
run = """sh -c 'echo web:test >> "{log}"'"""
needs = [{{ project = "server", task = "build", variant = "release" }}]
''')
        self.write("mobile/dev.toml", f'''format = 1
[task.test]
run = """sh -c 'echo mobile:test >> "{log}"'"""
needs = [{{ project = "server", task = "build", variant = "release" }}]
''')

        plan = self.steps("test")
        self.assertEqual([(s.get("project"), s["task"], s["variant"], s["after"]) for s in plan], [
            (None, "codegen", None, []),
            ("server", "build", "release", [0]),
            ("mobile", "test", None, [1]),
            ("web", "test", None, [1]),
        ])
        text_plan = self.ok("test", "--plan")
        self.assertIn("server: build --variant release\n  needs: codegen", text_plan)
        self.assertIn("web: test\n  needs: server: build --variant release", text_plan)

        # Shared cross-project dependencies run once and before their dependents.
        self.ok("test")
        ran = pathlib.Path(log).read_text().splitlines()
        self.assertEqual(ran[:2], ["root:codegen", "server:build:release"])
        self.assertEqual(sorted(ran[2:]), ["mobile:test", "web:test"])

        # dev list --json exposes project and root targets on needs.
        listed = json.loads(self.ok("list", "--json"))
        by_name = {p["name"]: p["tasks"] for p in listed["projects"]}
        self.assertEqual(by_name["server"][0]["needs"], [{"root": True, "task": "codegen", "variant": None}])
        self.assertEqual(by_name["web"][0]["needs"], [{"project": "server", "task": "build", "variant": "release"}])

    # @mara verifies REQ-PROJECT-NEEDS
    def test_invalid_cross_project_needs_are_refused(self):
        self.write("dev.toml", 'format = 1\n[task]\nserve = "true"\n')
        self.write("a/dev.toml", 'format = 1\n[task.x]\nrun = "true"\nneeds = [{ project = "gone", task = "t" }]\n')
        self.assertIn("no project named gone", self.refused("x", cwd="a"))

        self.write("a/dev.toml", 'format = 1\n[task.x]\nrun = "true"\nneeds = [{ project = "b", task = "y" }]\n')
        self.write("b/dev.toml", 'format = 1\n[task.y]\nrun = "true"\nneeds = [{ project = "a", task = "x" }]\n')
        self.assertIn("needs has a cycle: a: x, which needs b: y, which needs a: x", self.refused("x", cwd="a"))

        self.write("b/dev.toml", 'format = 1\n[task.y]\nrun = "true"\nweight = "long_running"\n')
        self.assertIn("long_running", self.refused("x", cwd="a"))

        os.unlink("dev.toml")
        self.write("a/dev.toml", 'format = 1\n[task.x]\nrun = "true"\nneeds = [{ root = true, task = "build" }]\n')
        self.assertIn("no dev.toml at the repository root", self.refused("x", cwd="a"))

    # @mara verifies REQ-PROJECT-RUN
    # @mara verifies REQ-PROJECT-NEEDS
    def test_projects_run_side_by_side_and_skip_failed_dependents(self):
        started = os.path.join(self.root, "started")
        gate = os.path.join(self.root, "gate")
        os.makedirs(gate)
        hold = os.path.join(self.root, "hold.sh")
        self.write("hold.sh", f'''echo "$1" >> {shlex.quote(started)}
until [ -e "{gate}/$1" ]; do sleep 0.02; done
echo "out-$1"
exit "$(cat "{gate}/$1")"
''')
        self.write("server/dev.toml", f'format = 1\n[task.test]\nrun = "sh {shlex.quote(hold)} server"\n')
        self.write("web/dev.toml", f'format = 1\n[task.test]\nrun = "sh {shlex.quote(hold)} web"\n')
        self.write("mobile/dev.toml", f'''format = 1
[task.test]
run = "sh {shlex.quote(hold)} mobile"
needs = [{{ project = "server", task = "test" }}]
''')
        env = queue_environment(self.root, "slots = 2\n")

        def wait_for(check, what):
            end = time.monotonic() + 15
            while not check():
                self.assertLess(time.monotonic(), end, what)
                time.sleep(0.01)

        # 1. `server` and `web` start side by side; `mobile` waits for `server`.
        proc = subprocess.Popen([self.dev, "test"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        self.addCleanup(lambda: os.killpg(proc.pid, signal.SIGKILL) if proc.poll() is None else None)
        wait_for(lambda: os.path.exists(started) and set(pathlib.Path(started).read_text().splitlines()) >= {"server", "web"}, "server and web both running")
        self.assertNotIn("mobile", pathlib.Path(started).read_text().splitlines())

        # Let `server` pass -> `mobile` starts; let `mobile` pass and `web` pass.
        pathlib.Path(gate, "server").write_text("0\n")
        wait_for(lambda: "mobile" in pathlib.Path(started).read_text().splitlines(), "mobile started after server")
        pathlib.Path(gate, "mobile").write_text("0\n")
        pathlib.Path(gate, "web").write_text("0\n")
        out, err = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 0, err)
        self.assertEqual(sorted(out.splitlines()), ["out-mobile", "out-server", "out-web"])
        self.assertIn("dev: server: test: passed", err)
        self.assertIn("dev: mobile: test: passed", err)
        self.assertIn("dev: web: test: passed", err)

        # 2. If `server` fails, `mobile` is skipped while independent `web` still passes.
        os.unlink(started)
        for name in ("server", "web", "mobile"):
            os.unlink(os.path.join(gate, name))
        proc2 = subprocess.Popen([self.dev, "test"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        self.addCleanup(lambda: os.killpg(proc2.pid, signal.SIGKILL) if proc2.poll() is None else None)
        wait_for(lambda: os.path.exists(started) and set(pathlib.Path(started).read_text().splitlines()) >= {"server", "web"}, "second run started")
        pathlib.Path(gate, "server").write_text("3\n")
        pathlib.Path(gate, "web").write_text("0\n")
        out2, err2 = proc2.communicate(timeout=20)
        self.assertEqual(proc2.returncode, 1, err2)
        self.assertNotIn("mobile", pathlib.Path(started).read_text().splitlines())
        self.assertIn("dev: server: test: failed with status 3", err2)
        self.assertIn("dev: mobile: test: skipped", err2)
        self.assertIn("dev: web: test: passed", err2)

    # @mara verifies REQ-PROJECT-RUN
    # @mara verifies REQ-PROJECT-NEEDS
    def test_scoped_root_needs_validation_extension_typo_and_targeted_help(self):
        # 1. Valid scoped calls succeed even when root has a task needing another project.
        self.write("dev.toml", '''format = 1
[task.ci]
needs = [{ project = "b", task = "build" }]
[task.npm]
run = "echo root-npm"
''')
        self.write("a/dev.toml", '''format = 1
[task.test]
run = "echo a-test"
[task.full]
run = "echo a-full"
needs = [{ root = true, task = "ci" }]
''')
        self.write("b/dev.toml", 'format = 1\n[task]\nbuild = "echo b-build"\ny = "echo b-y"\n')
        self.assertEqual(self.ok("test", "--project", "a"), "a-test\n")
        self.assertEqual(self.ok("test", cwd="a"), "a-test\n")
        self.assertEqual(sorted(self.ok("full", cwd="a").splitlines()), ["a-full", "b-build"])

        # 2. Mistyped --project with a task matching an extension reports the missing project.
        self.assertIn("no project named typo", self.refused("npm", "--project", "typo", "--plan"))

        # 3. Task --help honors explicit --project and avoids broken plain examples for variant-only tasks.
        self.assertIn("Usage:", self.ok("y", "--project", "b", "--help", cwd="a"))
        self.write("a/dev.toml", 'format = 1\n[task.only.variant.unit]\nrun = "echo a-unit"\n')
        self.write("b/dev.toml", 'format = 1\n[task]\nbuild = "echo b-build"\n[task.only.variant.unit]\nrun = "echo b-unit"\n')
        help_text = self.ok("only", "--help")
        self.assertIn("  dev only unit\n", help_text)
        self.assertNotIn("  dev only\n", help_text)
        self.assertIn("Example: dev only unit", help_text)

        # 4. Invalid cross-project needs stop setup and release commands before starting anything.
        marker = os.path.join(self.root, "ran")
        self.write("dev.toml", f'''format = 1
[task.test]
run = "true"
needs = [{{ project = "missing", task = "build" }}]
[setup]
run = "touch {shlex.quote(marker)}"
[release]
tag = "v{{version}}"
read_version = "sh -c 'touch {shlex.quote(marker)} && echo 1.0.0'"
''')
        self.assertIn("no project named missing", self.refused("setup"))
        self.assertIn("no project named missing", self.refused("release", "plan"))
        self.assertFalse(os.path.exists(marker))

    # @mara verifies REQ-PROJECT-RUN
    # @mara verifies REQ-PROJECT-NEEDS
    def test_hook_extension_and_help_edge_cases(self):
        # 1. Agent hook with a same-named root dependency in a project must not crash.
        self.write("dev.toml", 'format = 1\n[task]\nbuild = "echo root"\n')
        self.write("web/dev.toml", '''format = 1
[guard]
refuse = ["cargo build"]
[task.build]
run = "cargo build"
needs = [{ root = true, task = "build" }]
''')
        hook = self.call("hook", "codex", cwd="web", input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "cargo build"}}))
        self.assertEqual(hook.returncode, 0, hook.stderr)
        self.assertIn("dev build", hook.stdout)

        # 2. Explicit task help preserves --root and --project, and respects required {args}.
        root_from_web = self.ok("build", "--root", "--help", cwd="web")
        self.assertIn("  dev build --root", root_from_web)
        self.assertNotIn("No call of this task works", root_from_web)
        web_from_root = self.ok("build", "--project", "web", "--help")
        self.assertIn("  dev build --project web", web_from_root)
        self.assertNotIn("  dev build\n", web_from_root)
        self.assertNotIn("  dev build [", web_from_root)

        self.write("dev.toml", 'format = 1\n[task]\nbuild = "{args}"\n')
        self.write("web/dev.toml", 'format = 1\n[task]\nbuild = "echo web"\n')
        multi_help = self.ok("build", "--help")
        self.assertIn("  dev build --root ARGUMENT...\n", multi_help)
        self.assertNotIn("  dev build --root\n", multi_help)
        self.assertIn("Example: dev build --root ARGUMENT", multi_help)

        # 3. Existing target without declared task still reports missing task instead of launching extension.
        self.write("dev.toml", 'format = 1\n')
        self.write("a/dev.toml", 'format = 1\n[task]\nnpm = "echo a-npm"\n')
        self.write("b/dev.toml", 'format = 1\n')
        self.assertIn("project b has no task npm", self.refused("npm", "--project", "b", "--plan"))
        self.assertIn("the root has no task npm", self.refused("npm", "--root", "--plan"))

        # 4. Scoped extension call refuses invalid cross-project needs before starting extension.
        self.write("web/dev.toml", 'format = 1\n[task.x]\nneeds = [{ project = "gone", task = "build" }]\n')
        self.assertIn("no project named gone", self.refused("npm", "--help", cwd="web"))

        # 5. Hook at root recommends --root in a monorepo, and stays silent on invalid cross-project needs.
        self.write("dev.toml", 'format = 1\n[guard]\nrefuse = ["echo root"]\n[task]\nbuild = "echo root"\n')
        self.write("web/dev.toml", 'format = 1\n[task]\nbuild = "echo web"\n')
        hook_root = self.call("hook", "codex", input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "echo root"}}))
        self.assertEqual(hook_root.returncode, 0, hook_root.stderr)
        self.assertIn("`dev build --root`", hook_root.stdout)

        self.write("dev.toml", '''format = 1
[guard]
refuse = ["cargo build"]
[task.build]
run = "cargo build"
needs = [{ project = "gone", task = "compile" }]
''')
        hook_invalid = self.call("hook", "codex", input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "cargo build"}}))
        self.assertEqual((hook_invalid.returncode, hook_invalid.stdout), (0, ""))

        # 6. Variant-only and group error hints keep --project and --root targets.
        self.write("dev.toml", 'format = 1\n[task]\ngenerate = "echo root"\n[task.deploy.variant.prod]\nrun = "echo root"\n')
        self.write("web/dev.toml", '''format = 1
[task]
generate = "echo web"
[task.deploy.variant.prod]
run = "echo web"
[task.checks]
needs = [{ root = true, task = "generate" }]
''')
        self.assertIn("dev deploy --project web prod", self.refused("deploy", "--project", "web"))
        self.assertIn("dev generate --root", self.refused("checks", "xyz", cwd="web"))

        # 7. Hook for `env -C web ...` from root recommends `--project web`, and skips unplannable tasks.
        self.write("dev.toml", 'format = 1\n[task]\nbuild = "echo root"\n')
        self.write("web/dev.toml", 'format = 1\n[guard]\nrefuse = ["echo web"]\n[task]\nbuild = "echo web"\n')
        hook_sub = self.call("hook", "codex", input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "env -C web echo web"}}))
        self.assertEqual(hook_sub.returncode, 0, hook_sub.stderr)
        self.assertIn("`dev build --project web`", hook_sub.stdout)

        self.write("dev.toml", '''format = 1
[guard]
refuse = ["echo bundle"]
[task.bundle]
run = "echo bundle"
needs = [{ project = "api", task = "wrap" }]
''')
        self.write("api/dev.toml", 'format = 1\n[task]\nwrap = "{args}"\n')
        hook_broken_dep = self.call("hook", "codex", input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "echo bundle foo"}}))
        self.assertEqual(hook_broken_dep.returncode, 0, hook_broken_dep.stderr)
        self.assertNotIn("dev bundle", hook_broken_dep.stdout)

        # 8. Argument ambiguity keeps --variant and args; malformed bare variant keeps explicit scope.
        self.write("dev.toml", 'format = 1\n[task.deploy.variant.prod]\nrun = "echo root"\n')
        self.write("api/dev.toml", '''format = 1
[task.deploy]
run = "echo production"
[task.deploy.variant.staging]
run = "echo staging"
[task.ship.variant.prod]
run = "echo api-prod"
''')
        self.write("web/dev.toml", '''format = 1
[task.deploy]
run = "echo production"
[task.deploy.variant.staging]
run = "echo staging"
[task.ship.variant.prod]
run = "echo web-prod"
''')
        self.assertIn("dev deploy --project api --variant staging build42", self.refused("deploy", "--variant", "staging", "build42"))
        self.assertIn("dev ship --project api --project web prod", self.refused("ship", "--project", "api", "--project", "web", "prod,"))

        # 9. Nested project hook recommends parent `--project web`; `--` args keep `--`; malformed variant picks common variant.
        self.write("web/dev.toml", 'format = 1\n[guard]\nrefuse = ["echo web"]\n[task]\nbuild = "echo web"\n')
        self.write("web/app/dev.toml", 'format = 1\n[task]\nbuild = "echo app"\n')
        hook_nested = self.call("hook", "codex", cwd="web/app", input=json.dumps({"tool_name": "Bash", "tool_input": {"command": f"env -C {shlex.quote(os.path.join(self.root, 'web'))} echo web"}}))
        self.assertEqual(hook_nested.returncode, 0, hook_nested.stderr)
        self.assertIn("`dev build --project web`", hook_nested.stdout)

        self.write("dev.toml", 'format = 1\n[task.deploy.variant.prod]\nrun = "echo root-deploy"\n[task.ship.variant.dev]\nrun = "echo r-dev"\n[task.ship.variant.prod]\nrun = "echo r-prod"\n')
        self.write("api/dev.toml", 'format = 1\n')
        self.write("web/dev.toml", 'format = 1\n[task]\ndeploy = "echo web-deploy"\n[task.ship.variant.prod]\nrun = "echo w-prod"\n')
        self.assertIn("dev deploy --project web -- prod", self.refused("deploy", "--", "prod"))
        self.assertIn("dev ship --project web --root prod", self.refused("ship", "--root", "--project", "web", "prod,"))

        # 10. Bare and --variant behave identically with broken sibling; empty --project doesn't launch extension;
        # malformed variant hint skips variants that fail planning (such as `{args}`).
        self.write("dev.toml", '''format = 1
[task.npm]
run = "echo root-npm"
[task.ship.variant.custom]
run = "echo root-custom"
[task.ship.variant.check]
run = "echo root-check"
''')
        self.write("web/dev.toml", '''format = 1
[task.ship.variant.custom]
run = "{args}"
[task.ship.variant.check]
run = "echo web-check"
''')
        self.write("broken/dev.toml", "broken =\n")
        self.assertEqual(sorted(self.ok("ship", "--root", "--project", "web", "check").splitlines()), ["root-check", "web-check"])
        self.assertEqual(sorted(self.ok("ship", "--root", "--project", "web", "--variant", "check").splitlines()), ["root-check", "web-check"])
        self.assertIn("dev ship --project web --root check", self.refused("ship", "--root", "--project", "web", "check,"))
        os.unlink("broken/dev.toml")
        self.assertIn("--project needs a name", self.refused("npm", "--project", "", cwd="web"))
        self.assertIn("--project needs a name", self.refused("npm", "--project=", cwd="web"))

        # 11. Preview refusal preserves `--plan` and `--json` in suggested corrections.
        self.write("dev.toml", 'format = 1\n[task.publish]\nneeds = [{ project = "api", task = "ship", variant = "prod" }]\n')
        self.write("api/dev.toml", 'format = 1\n[task]\ndeploy = "touch"\n[task.ship.variant.prod]\nrun = "touch ran"\n')
        self.write("web/dev.toml", 'format = 1\n[task]\ndeploy = "touch"\n[task.ship.variant.prod]\nrun = "touch ran"\n')
        self.assertIn("dev deploy --project api --plan --json production", self.refused("deploy", "production", "--plan", "--json"))
        self.assertIn("dev ship --project api --plan --json prod", self.refused("ship", "--plan", "--json"))
        self.assertIn("dev ship --project api --variant prod --plan --json", self.refused("publish", "production", "--plan", "--json"))
        self.assertIn("dev deploy --project server --plan --json", self.refused("deploy", "--project=", "--plan", "--json"))
        self.assertIn("dev deploy --project api --variant release --plan --json", self.refused("deploy", "--project", "api", "--variant=", "--plan", "--json"))
        self.assertIn("dev deploy --project api --variant release", self.refused("deploy", "--variant=", "--project", "api"))
        self.assertIn("dev deploy --project server --help", self.refused("deploy", "--project=", "--help", "--plan", "--json"))
        self.assertIn("dev deploy --project server --variant dry-run", self.refused("deploy", "--variant", "dry-run", "--project="))

        # 12. Root-only preview errors with explicit --root preserve --plan --json even without subprojects.
        for sub in ("a", "api", "b", "broken", "web"):
            p = pathlib.Path(self.root, sub, "dev.toml")
            if p.exists():
                p.unlink()
        self.write("dev.toml", 'format = 1\n[task.deploy.variant.prod]\nrun = "touch live"\n[task.group]\nneeds = [{ root = true, task = "deploy", variant = "prod" }]\n')
        self.assertIn("dev deploy --root --plan --json prod", self.refused("deploy", "--root", "--plan", "--json"))
        self.assertIn("dev deploy --root --variant prod --plan --json", self.refused("group", "args", "--root", "--plan", "--json"))
