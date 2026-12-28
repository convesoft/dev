"""Checks `--changed`, `--base` and `affected_by` in real Git repositories."""
import json
import os
import pathlib
import shlex
import shutil
import signal
import subprocess
import unittest.mock

from support import DevTest, commit, git

ROOT_TASKS = """format = 1

[task.test]
run = "echo root-test"

[task.lint]
run = "echo root-lint"
"""


class ChangedSingle(DevTest):
    """Git base-commit and change-detection edge cases in a single-root repository."""

    def setUp(self):
        self.base = os.path.realpath(self.dir.name)
        self.remote = os.path.join(self.base, "remote")
        self.root = os.path.join(self.base, "a clone")
        os.makedirs(os.path.join(self.remote, "sub/deep"))
        for name, text in {
            "dev.toml": ROOT_TASKS,
            "file": "one\n",
            "tool": "",
            "sub/deep/kept": "",
            ".gitignore": "ignored\n",
        }.items():
            pathlib.Path(self.remote, name).write_text(text)
        git("init", "-q", cwd=self.remote)
        self.first = commit("first", self.remote)
        git("clone", "-q", self.remote, self.root)
        os.chdir(self.root)

    def ran(self, *words, **options):
        ran = self.call(*words, **options)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""), ran.stderr)
        return ran.stdout

    def nothing(self, *words, **options):
        ran = self.call(*words, **options)
        self.assertEqual((ran.returncode, ran.stdout), (0, ""), ran.stderr)
        self.assertRegex(ran.stderr, "^dev: nothing changed .*so nothing runs\n$")

    def refused(self, *words, **options):
        ran = self.call(*words, **options)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""), ran.stderr)
        return ran.stderr

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_every_kind_of_change_counts(self):
        def write():
            pathlib.Path("file").write_text("two\n")

        def stage():
            write()
            git("add", "file")

        def add():
            pathlib.Path("new").write_text("")
            git("add", "new")

        changes = {
            "unstaged": write,
            "staged": stage,
            "committed": lambda: (write(), commit("second")),
            "deleted": lambda: os.unlink("file"),
            "staged deletion": lambda: git("rm", "-q", "file"),
            "renamed": lambda: git("mv", "file", "moved"),
            "mode": lambda: os.chmod("tool", 0o755),
            "added": add,
            "untracked": lambda: pathlib.Path("sub/new").write_text(""),
            "untracked, odd name": lambda: pathlib.Path("ü\n").write_text(""),
        }
        for kind, change in changes.items():
            with self.subTest(kind):
                self.nothing("test", "--changed")
                change()
                self.assertEqual(self.ran("test", "--changed"), "root-test\n")
                git("reset", "-q", "--hard", self.first)
                git("clean", "-qfd")
        self.nothing("test", "--changed")

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_ignored_and_touched_files_do_not_count(self):
        pathlib.Path("ignored").write_text("")
        os.utime("file", (1, 1))
        self.nothing("test", "--changed")

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_directory_that_git_cannot_read_counts(self):
        # Project discovery refuses non-excluded unreadable directories; excluding `closed/**`
        # lets discovery succeed while `--changed` still counts the unreadable directory as a change.
        pathlib.Path("dev.toml").write_text('exclude = ["closed/**"]\n' + ROOT_TASKS)
        base = commit("exclude closed")
        pathlib.Path("closed").mkdir()
        self.nothing("test", "--changed", "--base", base)
        pathlib.Path("closed/new").write_text("")
        closed = os.path.join(self.root, "closed")
        os.chmod(closed, 0o111)
        self.addCleanup(lambda: os.path.exists(closed) and os.chmod(closed, 0o755))
        self.assertEqual(self.ran("test", "--changed", "--base", base), "root-test\n")
        os.chmod(closed, 0o755)
        shutil.rmtree(closed)

        # An unreadable directory inside a submodule counts without needing `exclude`.
        git("submodule", "add", "-q", self.remote, "module")
        base2 = commit("add submodule")
        pathlib.Path("module/closed").mkdir()
        self.nothing("test", "--changed", "--base", base2)
        pathlib.Path("module/closed/new").write_text("")
        os.chmod("module/closed", 0o111)
        self.addCleanup(os.chmod, os.path.join(self.root, "module/closed"), 0o755)
        self.assertEqual(self.ran("test", "--changed", "--base", base2), "root-test\n")

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_change_in_a_submodule(self):
        git("submodule", "add", "-q", self.remote, "module")
        git("submodule", "add", "-q", self.remote, "inner", cwd="module")
        git("config", "-f", ".gitmodules", "submodule.inner.ignore", "all", cwd="module")
        inside = commit("nested", "module")
        commit("submodule")
        git("config", "-f", ".gitmodules", "submodule.module.ignore", "all")
        base = commit("ignored")
        config = os.path.join(self.base, "config")
        pathlib.Path(config).write_text("[diff]\nignoreSubmodules = all\n[status]\nshowUntrackedFiles = no\n")

        def advance():
            pathlib.Path("module/file").write_text("three\n")
            commit("inside", "module")

        changes = {
            "modified": lambda: pathlib.Path("module/file").write_text("two\n"),
            "untracked": lambda: pathlib.Path("module/new").write_text(""),
            "modified in a nested one": lambda: pathlib.Path("module/inner/file").write_text("two\n"),
            "untracked in a nested one": lambda: pathlib.Path("module/inner/new").write_text(""),
            "committed": advance,
        }
        with unittest.mock.patch.dict(os.environ, GIT_CONFIG_GLOBAL=config):
            for kind, change in changes.items():
                with self.subTest(kind):
                    self.nothing("test", "--changed", "--base", base)
                    change()
                    self.assertEqual(self.ran("test", "--changed", "--base", base), "root-test\n")
                    git("reset", "-q", "--hard", "--recurse-submodules", inside, cwd="module")
                    git("clean", "-qfd", cwd="module")
                    git("clean", "-qfd", cwd="module/inner")
        git("submodule", "-q", "deinit", "-f", "inner", cwd="module")
        self.nothing("test", "--changed", "--base", base)

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_configuration_of_the_user_and_git_hook_do_not_corrupt_answer(self):
        config = os.path.join(self.base, "config")
        pathlib.Path(config).write_text("""[diff]
external = false
relative = true
autoRefreshIndex = false
renames = copies
[color]
ui = always
[core]
pager = false
quotePath = true
[status]
showUntrackedFiles = no
""")
        with unittest.mock.patch.dict(os.environ, GIT_CONFIG_GLOBAL=config, GIT_EXTERNAL_DIFF="false", GIT_PAGER="false"):
            os.utime("file", (1, 1))
            self.nothing("test", "--changed", cwd="sub")
            pathlib.Path("ü").write_text("")
            self.assertEqual(self.ran("test", "--changed", cwd="sub"), "root-test\n")
            git("clean", "-qfd")

        other = os.path.join(self.base, "other")
        git("clone", "-q", self.remote, other)
        pathlib.Path(other, "file").write_text("two\n")
        second = commit("second", other)
        for caller in (
            {"GIT_DIR": other + "/.git", "GIT_WORK_TREE": other},
            {"GIT_INDEX_FILE": other + "/.git/index"},
            {"GIT_CONFIG_PARAMETERS": "'core.bare'='true'"},
        ):
            with self.subTest(caller), unittest.mock.patch.dict(os.environ, caller):
                self.nothing("test", "--changed")
                self.assertIn(f"{second} names no commit", self.refused("test", "--changed", "--base", second))

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_base_is_the_merge_base_and_flags_are_validated(self):
        git("switch", "-qc", "stack")
        pathlib.Path("file").write_text("two\n")
        second = commit("second")
        git("switch", "-qc", "top")
        pathlib.Path("other").write_text("")
        commit("third")
        git("switch", "-q", "stack")
        pathlib.Path("later").write_text("")
        commit("later")
        git("switch", "-q", "top")

        for revision in ("stack", second, second[:12], ":/^second", "HEAD~1"):
            for form in (["--base", revision], [f"--base={revision}"]):
                with self.subTest(form):
                    self.assertEqual(self.ran("test", *form, "--changed"), "root-test\n")
        self.nothing("test", "--changed", "--base", "HEAD")

        for words in (["--base", "main"], ["--base=main"], ["--base=main", "--", "--changed"]):
            with self.subTest(words):
                self.assertIn("--base needs --changed", self.refused("test", *words))
        for words in (["--base"], ["--base="], ["--base", ""], ["--base", "--plan"], ["--base", "--", "main"]):
            with self.subTest(words):
                self.assertIn("--base needs a revision", self.refused("test", "--changed", *words))
        self.assertEqual(self.ran("test", "--", "--changed", "--base", "x"), "root-test --changed --base x\n")
        error = self.refused("test", "--fast", "--base", "HEAD^{commit}", "--plan", "--changed")
        self.assertEqual(error, "dev: unknown flag --fast. To pass it to the task: dev test --changed '--base=HEAD^{commit}' --plan -- --fast\n")
        shown = self.ran("--help")
        self.assertIn("--changed [--base REVISION]", shown)
        self.assertIn("  dev test --changed --base main\n", shown)

    # @mara verifies REQ-BASE-VARIABLE
    def test_commands_get_the_base_commit(self):
        say = """run = "sh -c 'echo $0:${DEV_BASE-unset}' %s"\n"""
        pathlib.Path("dev.toml").write_text(
            "format = 1\n[task.needed]\n" + say % "needed"
            + '[task.test]\nneeds = ["needed"]\n' + say % "test"
            + "[task.test.variant.affected]\n" + say % "affected"
            + f"""[task.outer]\nrun = ["sh -c 'echo outer:$DEV_BASE'", "{self.dev} test", "{self.dev} test --changed --base HEAD"]\n"""
        )
        parent = commit("parent")
        git("checkout", "-qb", "other")
        pathlib.Path("file").write_text("other\n")
        other = commit("other")
        git("checkout", "-qb", "child", parent)
        pathlib.Path("new").write_text("")
        child = commit("child")
        pathlib.Path("untracked").write_text("")
        stale = {**os.environ, "DEV_BASE": "stale"}

        def both(base, name="test"):
            return f"needed:{base}\n{name}:{base}\n"

        for words, shown in (
            (("test", "--changed"), both(self.first)),
            # The merge base counts, and not the revision.
            (("test", "--changed", "--base", "other"), both(parent)),
            (("test", "--changed", "--base", "other", "--variant", "affected"), both(parent, "affected")),
            (("test",), both("")),
            (("outer", "--changed", "--base", "other"), f"outer:{parent}\n" + both("") + both(child)),
        ):
            with self.subTest(words):
                self.assertNotIn(other, shown)
                ran = self.call(*words, env=stale)
                self.assertEqual((ran.returncode, ran.stdout), (0, shown), ran.stderr)
        steps = json.loads(self.ran("test", "--changed", "--base", "other", "--plan", "--json"))["steps"]
        self.assertEqual([step["env"] for step in steps], [{"DEV_BASE": parent}] * 2)
        # For people, a plan leaves out the empty value.
        self.assertEqual(self.ran("test", "--changed", "--plan").count(f"  env: DEV_BASE={self.first}\n"), 2)
        self.assertNotIn("DEV_BASE=''", self.ran("test", "--plan"))

    def unknown_base(self, problem, *words, **options):
        for flags in ([], ["--plan"], ["--plan", "--json"]):
            error = self.refused("test", "--changed", *flags, *words, **options)
            self.assertIn(problem, error)
            self.assertIn("pass --base REVISION", error)
            self.assertRegex(error, "git remote set-head \\S+ --auto")

    # @mara verifies REQ-AFFECTED-BASE
    def test_base_errors_and_shallow_clone_and_sigchld(self):
        # Multiple remotes without origin.
        git("remote", "rename", "origin", "upstream")
        git("remote", "set-head", "upstream", "--auto")
        self.nothing("test", "--changed")
        git("remote", "add", "fork", self.remote)
        self.unknown_base("no remote is named origin, and there are several: fork, upstream")
        git("remote", "remove", "fork")
        git("remote", "rename", "upstream", "origin")
        git("remote", "set-head", "origin", "--auto")

        # Missing default branch (with colliding tag).
        git("remote", "set-head", "origin", "--delete")
        git("tag", "-f", "refs/remotes/origin/HEAD", "HEAD")
        self.unknown_base("refs/remotes/origin/HEAD names no commit")
        git("remote", "set-head", "origin", "--auto")
        self.nothing("test", "--changed")

        # Unknown revision and option-like revision.
        self.unknown_base("gone names no commit", "--base", "gone")
        self.unknown_base("--all names no commit", "--base=--all")

        # Shallow clone.
        shallow = os.path.join(self.base, "shallow")
        git("clone", "-q", "--depth=1", f"file://{self.remote}", shallow)
        self.unknown_base("git fetch --unshallow", cwd=shallow)
        git("fetch", "-q", "--unshallow", cwd=shallow)
        self.nothing("test", "--changed", cwd=shallow)

        # Orphan branch with no merge base.
        git("switch", "-q", "--orphan", "alone")
        pathlib.Path("dev.toml").write_text(ROOT_TASKS)
        self.unknown_base("HEAD has no commit yet")
        commit("alone")
        self.unknown_base("HEAD and refs/remotes/origin/HEAD have no merge base")

        # Ignored SIGCHLD.
        before = signal.signal(signal.SIGCHLD, signal.SIG_IGN)
        try:
            process = subprocess.Popen([self.dev, "test", "--changed", "--base=gone"], stderr=subprocess.PIPE, text=True)
        finally:
            signal.signal(signal.SIGCHLD, before)
        self.assertIn("gone names no commit", process.communicate(timeout=20)[1])
        self.assertEqual(process.returncode, 2)


class ChangedProjects(DevTest):
    """Monorepo `--changed` project selection with `affected_by`, nested projects, needs and unclaimed files."""

    def setUp(self):
        self.base = os.path.realpath(self.dir.name)
        self.remote = os.path.join(self.base, "remote")
        self.root = os.path.join(self.base, "repo")
        os.makedirs(self.remote)
        git("init", "-q", cwd=self.remote)
        files = {
            "dev.toml": 'format = 1\n[task]\nfmt = "echo root-fmt"\ncodegen = "echo root-codegen"\n',
            "server/dev.toml": '''format = 1
[task.build]
run = "echo server-build"
[task.test]
run = "echo server-test"
[task.test.variant.affected]
run = "echo server-test-affected"
''',
            "server/helmet.json": "{}\n",
            "server/main.go": "package main\n",
            "web/dev.toml": '''format = 1
affected_by = ["server/helmet.json", "i18n/**"]
[task.test]
run = "echo web-test"
needs = [{ root = true, task = "codegen" }]
''',
            "web/app.ts": "export {}\n",
            "client/dev.toml": '''format = 1
[task.test]
run = "echo client-test"
needs = [{ project = "server", task = "build" }]
''',
            "client/index.ts": "export {}\n",
            "e2e/dev.toml": '''format = 1
[task.test]
run = "echo e2e-test"
needs = [{ project = "client", task = "test" }]
''',
            "apps/dev.toml": 'format = 1\n[task]\ntest = "echo apps-test"\n',
            "apps/admin/dev.toml": 'format = 1\n[task]\ntest = "echo admin-test"\n',
            "apps/admin/page.ts": "export {}\n",
            "docs/dev.toml": 'format = 1\n[task]\nbuild = "echo docs-build"\n',
            "docs/guide.md": "hi\n",
            "i18n/en.json": "{}\n",
            "README.md": "hello\n",
        }
        for rel, text in files.items():
            p = pathlib.Path(self.remote, rel)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        self.first = commit("initial", self.remote)
        git("clone", "-q", self.remote, self.root)
        os.chdir(self.root)

    def reset(self):
        git("reset", "-q", "--hard", self.first)
        git("clean", "-qfd")

    def plan(self, *words, **options):
        ran = self.call(*words, "--plan", "--json", **options)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return json.loads(ran.stdout)["steps"], ran.stderr

    # @mara verifies REQ-AFFECTED-PROJECTS
    def test_folder_affected_by_transitive_needs_and_unclaimed_rules(self):
        # 1. No change: nothing runs, refused calls still fail.
        steps, err = self.plan("test", "--changed")
        self.assertEqual(steps, [])
        self.assertIn("nothing changed", err)
        self.assertEqual(self.call("gone", "--changed").returncode, 2)
        self.assertEqual(self.call("test", "--changed", "--variant", "nope").returncode, 2)

        # 2. Change inside `web/`: only `web` is affected (and root `fmt` runs on any change).
        # `web` needing `{ root = true, task = "codegen" }` does NOT make `server` or others affected.
        pathlib.Path("web/app.ts").write_text("export const x = 1\n")
        steps, err = self.plan("test", "--changed")
        self.assertEqual([(s.get("project"), s["task"]) for s in steps], [(None, "codegen"), ("web", "test")])
        self.assertIn("dev: web: selected (changed file web/app.ts)", err)
        fmt_steps, fmt_err = self.plan("fmt", "--changed")
        self.assertEqual([(s.get("project"), s["task"]) for s in fmt_steps], [(None, "fmt")])
        self.assertIn("root: selected", fmt_err)

        # Combining `--changed --variant affected` when only `web` (which lacks `affected`) changed
        # still falls back to plain `test` because `server` in the repo declares `affected`.
        v_steps, _ = self.plan("test", "--changed", "--variant", "affected")
        self.assertEqual([(s.get("project"), s["task"], s["variant"]) for s in v_steps], [(None, "codegen", None), ("web", "test", None)])
        self.reset()

        # 3. Change to `i18n/en.json` (outside all projects, claimed by `web`'s `affected_by`):
        # keeps ONLY `web` (not unclaimed!).
        pathlib.Path("i18n/en.json").write_text('{"a":1}\n')
        steps, err = self.plan("test", "--changed")
        self.assertEqual([(s.get("project"), s["task"]) for s in steps], [(None, "codegen"), ("web", "test")])
        self.assertIn('dev: web: selected (affected_by "i18n/**" matched i18n/en.json)', err)
        self.reset()

        # 4. Change to `server/helmet.json`: affects `server` (folder), `web` (affected_by),
        # `client` (needs server), and `e2e` (transitively needs client -> server), NOT `apps`/`apps/admin`!
        pathlib.Path("server/helmet.json").write_text('{"strict":true}\n')
        steps, err = self.plan("test", "--changed")
        kept_tests = [s["project"] for s in steps if s["task"] == "test"]
        self.assertEqual(kept_tests, ["client", "e2e", "server", "web"])
        self.assertIn("dev: server: selected (changed file server/helmet.json)", err)
        self.assertIn('dev: web: selected (affected_by "server/helmet.json" matched server/helmet.json)', err)
        self.assertIn("dev: client: selected (needs project server)", err)
        self.assertIn("dev: e2e: selected (needs project client)", err)
        self.reset()

        # 5. Change inside nested project `apps/admin/`: keeps BOTH `apps` and `apps/admin`.
        pathlib.Path("apps/admin/page.ts").write_text("export const p = 1\n")
        steps, err = self.plan("test", "--changed")
        self.assertEqual([s["project"] for s in steps], ["apps", "apps/admin"])
        self.assertIn("dev: apps: selected (changed file apps/admin/page.ts)", err)
        self.assertIn("dev: apps/admin: selected (changed file apps/admin/page.ts)", err)
        self.reset()

        # 6. Change inside `docs/` (a project without `test`): no selected project for `test` changed.
        pathlib.Path("docs/guide.md").write_text("updated\n")
        steps, err = self.plan("test", "--changed")
        self.assertEqual(steps, [])
        self.assertIn("no selected project changed", err)
        self.reset()

        # 7. Moving a file between two projects affects BOTH the source and destination projects.
        git("mv", "server/main.go", "apps/moved.go")
        steps, err = self.plan("test", "--changed")
        kept_tests = [s["project"] for s in steps if s["task"] == "test"]
        self.assertEqual(kept_tests, ["apps", "client", "e2e", "server"])
        self.assertIn("dev: server: selected (changed file server/main.go)", err)
        self.assertIn("dev: apps: selected (changed file apps/moved.go)", err)
        self.reset()

        # 8. Change to `README.md` (in no project and fits no `affected_by`): keeps ALL projects!
        pathlib.Path("README.md").write_text("changed\n")
        steps, err = self.plan("test", "--changed")
        kept_tests = [s["project"] for s in steps if s["task"] == "test"]
        self.assertEqual(kept_tests, ["apps", "apps/admin", "client", "e2e", "server", "web"])
        self.assertIn("unclaimed file README.md", err)
        self.reset()

    # @mara verifies REQ-AFFECTED-PROJECTS
    def test_affected_by_refused_at_root(self):
        pathlib.Path("dev.toml").write_text('format = 1\naffected_by = ["README.md"]\n')
        ran = self.call("doctor")
        self.assertEqual(ran.returncode, 2)
        self.assertIn("affected_by belongs only in a project's dev.toml", ran.stderr)

    # @mara verifies REQ-AFFECTED-PROJECTS
    # @mara verifies REQ-AFFECTED-CHANGES
    def test_submodule_and_unreadable_directory_match_affected_by_descendants(self):
        # 1. Submodule inside project `server/lib` with `web` claiming `affected_by = ["server/lib/api.json"]`.
        sub = os.path.join(self.base, "subrepo")
        os.makedirs(sub)
        pathlib.Path(sub, "api.json").write_text("{}\n")
        pathlib.Path(sub, "README").write_text("docs\n")
        git("init", "-q", cwd=sub)
        commit("sub init", sub)
        git("submodule", "add", "-q", sub, "server/lib")
        pathlib.Path("server/dev.toml").write_text('format = 1\naffected_by = [".gitmodules"]\n[task]\nbuild = "echo server-build"\ntest = "echo server-test"\n')
        pathlib.Path("web/dev.toml").write_text('''format = 1
affected_by = ["server/lib/api.json", "server/cache/**"]
[task.test]
run = "echo web-test"
''')
        pathlib.Path("dev.toml").write_text('format = 1\nexclude = ["server/cache/**"]\n[task]\nfmt = "echo root-fmt"\n')
        base = commit("add submodule and cache exclusion")

        # Unrelated dirty file inside submodule (`README`) does NOT trigger `web`!
        pathlib.Path("server/lib/README").write_text("more docs\n")
        steps, _ = self.plan("test", "--project", "web", "--changed", "--base", base)
        self.assertEqual(steps, [])
        git("checkout", "--", "README", cwd="server/lib")

        # Git tracing env vars (GIT_TRACE, GIT_TRACE_REFS, GIT_TRACE2_EVENT) and global trace2 config
        # on a clean checkout run nothing.
        trace_cfg = os.path.join(self.base, "trace2.gitconfig")
        pathlib.Path(trace_cfg).write_text("[trace2]\neventTarget = 1\nnormalTarget = 1\nperfTarget = 1\n")
        for trace_env in ({"GIT_TRACE": "1"}, {"GIT_TRACE_REFS": "1"}, {"GIT_TRACE2_EVENT": "1"}, {"GIT_CONFIG_GLOBAL": trace_cfg}):
            with self.subTest(trace_env), unittest.mock.patch.dict(os.environ, trace_env):
                steps, _ = self.plan("test", "--project", "web", "--changed", "--base", base)
                self.assertEqual(steps, [])

        # A failing `git diff` inside a submodule (e.g. broken diff.orderFile) refuses instead of skipping.
        git("config", "diff.orderFile", "missing-order-file", cwd="server/lib")
        pathlib.Path("server/lib/api.json").write_text('{"v":3}\n')
        pathlib.Path("server/lib/untracked").write_text("x\n")
        try:
            ran = self.call("test", "--project", "web", "--changed", "--base", base, "--plan")
            self.assertEqual(ran.returncode, 2, ran.stderr)
        finally:
            git("config", "--unset", "diff.orderFile", cwd="server/lib")
            git("checkout", "--", "api.json", cwd="server/lib")
            os.unlink("server/lib/untracked")

        # Unreadable directory inside submodule `server/lib/closed` is attributed to `server/lib/closed`,
        # selecting `server` (and NOT unrelated `apps`).
        sub_closed = os.path.join(self.root, "server/lib/closed")
        os.makedirs(sub_closed)
        pathlib.Path(sub_closed, "file").write_text("x\n")
        os.chmod(sub_closed, 0o111)
        try:
            steps, err = self.plan("test", "--changed", "--base", base)
            self.assertNotIn("apps", [s.get("project") for s in steps])
            self.assertIn("server", [s.get("project") for s in steps])
            self.assertIn("server/lib/closed", err)
        finally:
            os.chmod(sub_closed, 0o755)
            shutil.rmtree(sub_closed)

        # CRLF warning under `core.autocrlf=input` in `server` does NOT trigger unrelated `apps`.
        git("config", "core.autocrlf", "input")
        pathlib.Path("server/main.go").write_bytes(b"package main\r\n")
        try:
            steps, _ = self.plan("test", "--project", "apps", "--changed", "--base", base)
            self.assertEqual(steps, [])
        finally:
            git("config", "--unset", "core.autocrlf")
            git("checkout", "--", "server/main.go")

        # Unstaged edit to `api.json` inside submodule DOES trigger `web`.
        pathlib.Path("server/lib/api.json").write_text('{"v":2}\n')
        steps, err = self.plan("test", "--project", "web", "--changed", "--base", base)
        self.assertEqual([(s.get("project"), s["task"]) for s in steps], [("web", "test")])
        self.assertIn('affected_by "server/lib/api.json" matched server/lib/api.json', err)

        # Committed submodule pointer bump also affects `web` via subtree matching.
        commit("bump sub", "server/lib")
        commit("bump pointer")
        steps, err = self.plan("test", "--project", "web", "--changed", "--base", base)
        self.assertEqual([(s.get("project"), s["task"]) for s in steps], [("web", "test")])
        self.assertIn('affected_by "server/lib/api.json" matched server/lib', err)

        # Removing the submodule still affects `web` because `server/lib/api.json` disappeared.
        base_rm = git("rev-parse", "HEAD").strip()
        git("rm", "-q", "server/lib")
        steps, err = self.plan("test", "--project", "web", "--changed", "--base", base_rm)
        self.assertEqual([(s.get("project"), s["task"]) for s in steps], [("web", "test")])
        self.assertIn('affected_by "server/lib/api.json" matched server/lib', err)
        base_after_rm = commit("remove submodule")

        # Untracked nested Git checkout (`server/lib/`) also affects `web`.
        git("clone", "-q", sub, "server/lib")
        steps, err = self.plan("test", "--project", "web", "--changed", "--base", base_after_rm)
        self.assertEqual([(s.get("project"), s["task"]) for s in steps], [("web", "test")])
        self.assertIn('affected_by "server/lib/api.json" matched server/lib', err)
        shutil.rmtree("server/lib")

        # 2. Unreadable excluded directory inside `server/cache` still affects `web`.
        base2 = git("rev-parse", "HEAD").strip()
        cache = os.path.join(self.root, "server/cache")
        os.makedirs(cache)
        pathlib.Path(cache, "new").write_text("x\n")
        os.chmod(cache, 0o111)
        self.addCleanup(lambda: os.path.exists(cache) and os.chmod(cache, 0o755))
        steps, err = self.plan("test", "--project", "web", "--changed", "--base", base2)
        self.assertEqual([(s.get("project"), s["task"]) for s in steps], [("web", "test")])
        self.assertIn('affected_by "server/cache/**" matched server/cache', err)
        os.chmod(cache, 0o755)
        shutil.rmtree(cache)

        # 3. Partial `affected_by` coverage on a root-level submodule (`shared/api.json`) does NOT
        # claim the entire submodule: bumping `shared` still treats `shared` as unclaimed and keeps `apps`.
        git("submodule", "add", "-q", sub, "shared")
        pathlib.Path("web/dev.toml").write_text('format = 1\naffected_by = ["shared/api.json"]\n[task]\ntest = "echo web-test"\n')
        base3 = commit("add shared submodule")
        pathlib.Path("shared/README").write_text("toolchain v2\n")
        commit("bump shared", "shared")
        commit("bump shared pointer")
        steps, err = self.plan("test", "--project", "apps", "--changed", "--base", base3)
        self.assertEqual([(s.get("project"), s["task"]) for s in steps], [("apps", "test")])
        self.assertIn("unclaimed directory shared", err)

        # Full coverage via `shared/**/*` DOES claim `shared`, so unrelated `apps` is skipped.
        pathlib.Path("web/dev.toml").write_text('format = 1\naffected_by = ["shared/**/*"]\n[task]\ntest = "echo web-test"\n')
        base4 = commit("web covers shared/**/*")
        pathlib.Path("shared/README").write_text("toolchain v3\n")
        commit("bump shared again", "shared")
        commit("bump shared pointer again")
        steps, _ = self.plan("test", "--project", "apps", "--changed", "--base", base4)
        self.assertEqual(steps, [])
