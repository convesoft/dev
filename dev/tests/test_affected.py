"""Checks `--affected` in real Git repositories."""
import json
import os
import pathlib
import shlex
import shutil
import signal
import subprocess
import unittest.mock

from support import DevTest

TASKS = """format = 1

[task.test]
run = "echo all"
affected = "echo some {base} --base={base}..{base}"

[task.test.variant.more]
args = ["--more", "{base}"]

[task.test.variant.own]
run = "echo own"

[task.test.variant.both]
run = "echo own"
affected = "echo both"

[task.placed]
run = "echo all"
affected = ["echo {args} first", "echo second"]

[task.lint]
run = "echo lint"

[task.list-only]
run = ["echo one", "echo two"]

[task.checks]
needs = ["lint", { task = "test", variant = "more" }]

[task.after]
run = "echo after"
needs = ["test"]
"""
QUIET = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "protocol.file.allow=always", "-c", "init.defaultBranch=main")


def git(*words, cwd="."):
    """What `git` prints, without the user's own configuration."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return subprocess.run(["git", *QUIET, *words], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


def commit(message, cwd="."):
    git("add", "-A", cwd=cwd)
    git("commit", "-qm", message, cwd=cwd)
    return git("rev-parse", "HEAD", cwd=cwd)


class Affected(DevTest):
    def setUp(self):
        self.base = os.path.realpath(self.dir.name)
        self.remote = os.path.join(self.base, "remote")
        self.root = os.path.join(self.base, "a clone")
        os.makedirs(os.path.join(self.remote, "sub/deep"))
        for name, text in {"dev.toml": TASKS, "file": "one\n", "tool": "", "sub/deep/kept": "", ".gitignore": "ignored\n"}.items():
            pathlib.Path(self.remote, name).write_text(text)
        git("init", "-q", cwd=self.remote)
        self.first = commit("first", self.remote)
        git("clone", "-q", self.remote, self.root)
        os.chdir(self.root)

    def ran(self, *words, **options):
        """What a call with a change prints."""
        ran = self.call(*words, **options)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        return ran.stdout

    def steps(self, *words):
        return json.loads(self.ran(*words, "--affected", "--plan", "--json"))["steps"]

    def runs(self, *words):
        """The commands of each step of the plan."""
        return [step["run"] for step in self.steps(*words)]

    def nothing(self, *words, **options):
        """Checks that a call finds no change."""
        ran = self.call(*words, **options)
        self.assertEqual((ran.returncode, ran.stdout), (0, ""), ran.stderr)
        self.assertRegex(ran.stderr, "^dev: nothing changed .*so nothing runs\n$")

    def refused(self, *words, **options):
        ran = self.call(*words, **options)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""))
        return ran.stderr

    def changed(self, base=None):
        """Checks that a call finds a change since `base`."""
        base = base or self.first
        self.assertEqual(self.ran("test", "--affected"), f"some {base} --base={base}..{base}\n")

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
                self.nothing("test", "--affected")
                change()
                self.changed()
                git("reset", "-q", "--hard", self.first)
                git("clean", "-qfd")
        self.nothing("test", "--affected")

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_ignored_and_touched_files_do_not_count(self):
        pathlib.Path("ignored").write_text("")
        os.utime("file", (1, 1))
        self.nothing("test", "--affected")

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_directory_that_git_cannot_read_counts(self):
        pathlib.Path("closed").mkdir()
        self.nothing("test", "--affected", "--base", "HEAD")
        pathlib.Path("closed/new").write_text("")
        os.chmod("closed", 0o111)
        self.addCleanup(os.chmod, os.path.join(self.root, "closed"), 0o755)
        self.assertIn("some ", self.ran("test", "--affected", "--base", "HEAD"))

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_change_outside_the_directory_of_the_configuration(self):
        shutil.copy("dev.toml", "sub/dev.toml")
        base = commit("nested")
        for name in ("file", "untracked"):
            with self.subTest(name):
                self.nothing("test", "--affected", "--base", base, cwd="sub/deep")
                pathlib.Path(name).write_text("two\n")
                self.assertIn(f"some {base} ", self.ran("test", "--affected", "--base", base, cwd="sub/deep"))
                git("reset", "-q", "--hard")
                git("clean", "-qfd")

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_change_in_a_submodule(self):
        git("submodule", "add", "-q", self.remote, "module")
        git("submodule", "add", "-q", self.remote, "inner", cwd="module")
        git("config", "-f", ".gitmodules", "submodule.inner.ignore", "all", cwd="module")
        inside = commit("nested", "module")
        commit("submodule")
        # A newer Git does not add the commit of an ignored submodule, so this comes second.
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
                    self.nothing("test", "--affected", "--base", base)
                    change()
                    self.assertIn(f"some {base} ", self.ran("test", "--affected", "--base", base))
                    git("reset", "-q", "--hard", "--recurse-submodules", inside, cwd="module")
                    git("clean", "-qfd", cwd="module")
                    git("clean", "-qfd", cwd="module/inner")
        git("submodule", "-q", "deinit", "-f", "inner", cwd="module")
        self.nothing("test", "--affected", "--base", base)

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_configuration_of_the_user_does_not_count(self):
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
        shutil.copy("dev.toml", "sub/dev.toml")
        base = commit("nested")
        call = ("test", "--affected", f"--base={base}")
        with unittest.mock.patch.dict(os.environ, GIT_CONFIG_GLOBAL=config, GIT_EXTERNAL_DIFF="false", GIT_PAGER="false"):
            os.utime("file", (1, 1))
            self.nothing(*call, cwd="sub")
            for change in (lambda: git("mv", "file", "moved"), lambda: pathlib.Path("ü").write_text("")):
                change()
                self.assertIn(f"some {base} ", self.ran(*call, cwd="sub"))
                git("reset", "-q", "--hard")
                git("clean", "-qfd")

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_called_from_a_git_hook(self):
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
                self.nothing("test", "--affected")
                self.assertIn(f"{second} names no commit", self.refused("test", "--affected", "--base", second))
        # A real hook sees the state that is committed.
        hook = pathlib.Path(".git/hooks/pre-commit")
        hook.write_text(f"#!/bin/sh\n{shlex.quote(self.dev)} test --affected >../seen 2>&1\n")
        hook.chmod(0o755)
        pathlib.Path("file").write_text("two\n")
        git("commit", "-qam", "second")
        self.assertEqual(pathlib.Path("../seen").read_text(), f"some {self.first} --base={self.first}..{self.first}\n")

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_base_is_the_merge_base(self):
        git("switch", "-qc", "stack")
        pathlib.Path("file").write_text("two\n")
        second = commit("second")
        git("switch", "-qc", "top")
        pathlib.Path("other").write_text("")
        commit("third")
        # Both branches move on, which does not affect this one.
        git("switch", "-q", "stack")
        pathlib.Path("later").write_text("")
        commit("later")
        pathlib.Path(self.remote, "later").write_text("")
        commit("later", self.remote)
        git("fetch", "-q")
        git("switch", "-q", "top")
        self.changed(self.first)
        git("tag", "-am", "x", "annotated", "stack")
        for revision in ("stack", "annotated", second, second[:12], ":/^second", "HEAD~1"):
            for form in (["--base", revision], [f"--base={revision}"]):
                with self.subTest(form):
                    self.assertIn(f"some {second} ", self.ran("test", *form, "--affected"))
        self.nothing("test", "--affected", "--base", "HEAD")

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_flags_of_the_base(self):
        for words in (["--base", "main"], ["--base=main"], ["--base=main", "--", "--affected"]):
            with self.subTest(words):
                self.assertIn("--base needs --affected", self.refused("test", *words))
        for words in (["--base"], ["--base="], ["--base", ""], ["--base", "--plan"], ["--base", "--", "main"]):
            with self.subTest(words):
                self.assertIn("--base needs a revision", self.refused("test", "--affected", *words))
        # After two dashes, both belong to the task.
        self.assertEqual(self.ran("test", "--", "--affected", "--base", "x"), "all --affected --base x\n")
        error = self.refused("test", "--fast", "--base", "HEAD^{commit}", "--plan", "--affected", "--variant", "more")
        self.assertEqual(error, "dev: unknown flag --fast. To pass it to the task: dev test --variant more --affected '--base=HEAD^{commit}' --plan -- --fast\n")
        for command in ("setup", "list"):
            self.assertIn(f"Call: dev {command}", self.refused(command, "--affected"))

    # @mara verifies REQ-AFFECTED-CHANGES
    def test_help_describes_the_flags(self):
        shown = self.ran("--help")
        self.assertIn("--affected [--base REVISION]", shown)
        self.assertIn("  dev test --affected --base main\n", shown)

    def unknown_base(self, problem, *words, **options):
        """Checks that a call starts nothing, whether or not something changed."""
        for flags in ([], ["--plan"], ["--plan", "--json"]):
            error = self.refused("test", "--affected", *flags, *words, **options)
            self.assertIn(problem, error)
            self.assertIn("pass --base REVISION", error)
            self.assertRegex(error, "git remote set-head \\S+ --auto")

    # @mara verifies REQ-AFFECTED-BASE
    def test_default_branch_of_the_remote(self):
        pathlib.Path("file").write_text("two\n")
        # The name of the branch does not matter.
        git("branch", "-qm", "trunk", cwd=self.remote)
        git("fetch", "-q", "--prune")
        git("remote", "set-head", "origin", "--auto")
        self.changed()
        git("remote", "rename", "origin", "upstream")
        git("remote", "set-head", "upstream", "--auto")
        self.changed()
        git("remote", "add", "fork", self.remote)
        self.unknown_base("no remote is named origin, and there are several: fork, upstream")
        git("remote", "rename", "upstream", "origin")
        git("remote", "set-head", "origin", "--auto")
        self.changed()

    # @mara verifies REQ-AFFECTED-BASE
    def test_missing_default_branch(self):
        for change in (lambda: None, lambda: pathlib.Path("file").write_text("two\n")):
            change()
            git("remote", "set-head", "origin", "--delete")
            # Git finds this tag if it looks for the missing branch.
            git("tag", "-f", "refs/remotes/origin/HEAD", "HEAD")
            self.unknown_base("refs/remotes/origin/HEAD names no commit")
            self.assertIn("git remote set-head origin --auto", self.refused("test", "--affected"))
            # The advice works.
            git("remote", "set-head", "origin", "--auto")
            self.assertEqual(self.call("test", "--affected").returncode, 0)
        git("remote", "remove", "origin")
        self.unknown_base("the repository has no remote")
        self.assertIn(f"some {self.first} ", self.ran("test", "--affected", "--base", "HEAD"))

    # @mara verifies REQ-AFFECTED-BASE
    def test_unknown_revision(self):
        tree = git("rev-parse", "HEAD^{tree}")
        for revision in ("gone", "0" * 40, tree, "HEAD:file", "HEAD..HEAD", "two words"):
            with self.subTest(revision):
                self.unknown_base(f"{revision} names no commit", "--base", revision)
        self.assertEqual(self.call("test", "--affected", "--base", "^HEAD").returncode, 2)

    # @mara verifies REQ-AFFECTED-BASE
    def test_revision_that_looks_like_an_option(self):
        for revision in ("--all", "-h", "--git-dir", "--output=written"):
            with self.subTest(revision):
                self.unknown_base(f"{revision} names no commit", f"--base={revision}")
        self.assertFalse(os.path.exists("written"))
        git("update-ref", "refs/tags/--all", self.first)
        pathlib.Path("file").write_text("two\n")
        self.assertIn(f"some {self.first} ", self.ran("test", "--affected", "--base=--all"))

    # @mara verifies REQ-AFFECTED-BASE
    def test_no_merge_base(self):
        git("switch", "-q", "--orphan", "alone")
        pathlib.Path("dev.toml").write_text(TASKS)
        self.unknown_base("HEAD has no commit yet")
        commit("alone")
        self.unknown_base("HEAD and refs/remotes/origin/HEAD have no merge base")
        self.unknown_base("HEAD and main have no merge base", "--base", "main")

    # @mara verifies REQ-AFFECTED-BASE
    def test_shallow_clone(self):
        shallow = os.path.join(self.base, "shallow")
        git("clone", "-q", "--depth=1", f"file://{self.remote}", shallow)
        self.unknown_base("git fetch --unshallow", cwd=shallow)
        self.unknown_base("git fetch --unshallow", "--base", "HEAD", cwd=shallow)
        git("fetch", "-q", "--unshallow", cwd=shallow)
        self.nothing("test", "--affected", cwd=shallow)

    # @mara verifies REQ-AFFECTED-BASE
    def test_without_a_repository_or_git(self):
        plain = os.path.join(self.base, "plain")
        os.mkdir(plain)
        shutil.copy("dev.toml", plain)
        self.unknown_base("not a git repository", cwd=plain)
        self.unknown_base("not a git repository", "--base", "main", cwd=plain)
        tools = os.path.join(self.base, "tools")
        os.mkdir(tools)
        os.symlink(shutil.which("echo"), os.path.join(tools, "echo"))
        with unittest.mock.patch.dict(os.environ, PATH=tools):
            self.unknown_base("cannot start git")
            self.assertEqual(self.ran("test"), "all\n")

    # @mara verifies REQ-AFFECTED-BASE
    def test_ignored_sigchld(self):
        before = signal.signal(signal.SIGCHLD, signal.SIG_IGN)
        try:
            process = subprocess.Popen([self.dev, "test", "--affected", "--base=gone"], stderr=subprocess.PIPE, text=True)
        finally:
            signal.signal(signal.SIGCHLD, before)
        self.assertIn("gone names no commit", process.communicate(timeout=20)[1])
        self.assertEqual(process.returncode, 2)

    # @mara verifies REQ-AFFECTED-COMMAND
    def test_affected_command_and_its_arguments(self):
        pathlib.Path("file").write_text("two\n")
        some = ["echo", "some", self.first, f"--base={self.first}..{self.first}"]
        self.assertEqual(self.runs("test"), [[some]])
        # Only the affected command gets the base. Arguments stay as they are.
        self.assertEqual(self.runs("test", "x y", "{base}"), [[[*some, "x y", "{base}"]]])
        self.assertEqual(self.runs("test", "--variant", "more", "x"), [[[*some, "--more", "{base}", "x"]]])
        self.assertEqual(self.runs("placed", "x", "y"), [[["echo", "x", "y", "first"], ["echo", "second"]]])
        self.assertEqual(self.runs("lint", "{base}"), [[["echo", "lint", "{base}"]]])
        self.assertEqual(self.ran("placed", "--affected", "x"), "x first\nsecond\n")
        self.assertEqual(self.ran("test"), "all\n")

    # @mara verifies REQ-AFFECTED-COMMAND
    # @mara verifies REQ-VARIANT-KEYS
    def test_variant_with_its_own_command(self):
        pathlib.Path("file").write_text("two\n")
        some = ["echo", "some", self.first, f"--base={self.first}..{self.first}"]
        self.assertEqual(self.runs("test", "--variant", "own,both,more"), [[["echo", "own"]], [["echo", "both"]], [[*some, "--more", "{base}"]]])

    # @mara verifies REQ-AFFECTED-COMMAND
    def test_needs_and_groups(self):
        pathlib.Path("file").write_text("two\n")
        some = ["echo", "some", self.first, f"--base={self.first}..{self.first}"]
        self.assertEqual(self.runs("checks"), [[["echo", "lint"]], [[*some, "--more", "{base}"]], []])
        self.assertEqual(self.runs("after"), [[some], [["echo", "after"]]])
        ran = self.call("after", "--affected")
        self.assertEqual((ran.returncode, ran.stdout), (0, " ".join(some[1:]) + "\nafter\n"))
        self.assertEqual(ran.stderr, "dev: test: passed\ndev: after: passed\n")
        self.assertIn(f"  run: {' '.join(some)}\n", self.ran("after", "--affected", "--plan"))

    # @mara verifies REQ-AFFECTED-REPOSITORY
    def test_nothing_runs_without_a_change(self):
        for words in (["test"], ["lint"], ["checks"], ["test", "x"], ["test", "--variant", "own,more"]):
            with self.subTest(words):
                self.nothing(*words, "--affected")
                for flags, shown in (["--plan"], "nothing to run\n"), (["--plan", "--json"], '{"steps":[]}\n'):
                    ran = self.call(*words, "--affected", *flags)
                    self.assertEqual((ran.returncode, ran.stdout), (0, shown))
                    self.assertRegex(ran.stderr, "^dev: nothing changed .*\n$")
        pathlib.Path("unrelated").write_text("")
        self.assertEqual(self.ran("lint", "--affected"), "lint\n")

    # @mara verifies REQ-AFFECTED-REPOSITORY
    def test_refused_call_is_refused_with_and_without_a_change(self):
        calls = (["gone"], ["checks", "x"], ["list-only", "x"], ["test", "--variant", "gone"], ["test", "--variant", "own,more", "x"], ["test", "--fast"])
        for change in (lambda: None, lambda: pathlib.Path("file").write_text("two\n")):
            change()
            for words in calls:
                with self.subTest(words):
                    error = self.refused(*words, "--affected")
                    self.assertEqual(self.refused(*words, "--affected", "--plan").replace(" --plan", ""), error)
                    self.assertEqual(self.refused(*words), error.replace(" --affected", ""))
