"""Checks `dev setup` and `dev cleanup` in real Git repositories."""
import os
import pathlib
import shutil
import signal
import subprocess
import time
import unittest.mock

from support import DevTest

# Each command appends a line to `log` in its directory, so order, directory and repetition are visible.
SETUP = """format = 1

[setup]
run = ["sh say first", "sh say second"]
"""
SAY = 'echo "$1|$PWD|$DEV_MAIN_CHECKOUT" >> log\nexit ${2:-0}\n'


def git(*words, cwd):
    # The user's own configuration and a surrounding hook must not reach the test repositories.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    identity = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
    subprocess.run(["git", *identity, *words], cwd=cwd, env=env, check=True, capture_output=True)


class Setup(DevTest):
    def setUp(self):
        self.base = os.path.realpath(self.dir.name)
        self.main = os.path.join(self.base, "main checkout")
        self.tree = os.path.join(self.base, "linked", "tree")
        # A stale value from an outer `dev setup` must never reach the commands.
        os.environ["DEV_MAIN_CHECKOUT"] = "/stale"
        self.addCleanup(os.environ.pop, "DEV_MAIN_CHECKOUT")

    def write(self, path, text=SETUP):
        os.makedirs(os.path.join(path, "sub/deep"), exist_ok=True)
        pathlib.Path(path, "dev.toml").write_text(text)
        pathlib.Path(path, "say").write_text(SAY)
        pathlib.Path(path, "sub/deep/kept").write_text("")

    def commit(self, text=SETUP):
        self.write(self.main, text)
        git("init", "-q", cwd=self.main)
        git("add", ".", cwd=self.main)
        git("commit", "-qm", "first", cwd=self.main)

    def log(self, path):
        return pathlib.Path(path, "log").read_text().splitlines()

    def prepares(self, path, main, start="."):
        """Checks that `dev setup` succeeds in `path` and tells both commands that `main` is the main checkout."""
        pathlib.Path(path, "log").unlink(missing_ok=True)
        ran = self.call("setup", cwd=os.path.join(path, start))
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "", ""))
        self.assertEqual(self.log(path), [f"first|{path}|{main}", f"second|{path}|{main}"])

    # @mara verifies REQ-SETUP
    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_main_checkout_and_worktree_twice_each(self):
        self.commit()
        git("worktree", "add", "-q", self.tree, cwd=self.main)
        for path in (self.main, self.tree):
            with self.subTest(path):
                once = [f"first|{path}|{self.main}", f"second|{path}|{self.main}"]
                for times in (1, 2):
                    ran = self.call("setup", cwd=path)
                    self.assertEqual((ran.returncode, ran.stderr), (0, ""))
                    self.assertEqual(self.log(path), once * times)

    # @mara verifies REQ-SETUP
    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_called_from_a_subdirectory(self):
        self.commit()
        git("worktree", "add", "-q", self.tree, cwd=self.main)
        self.prepares(self.main, self.main, "sub/deep")
        self.prepares(self.tree, self.main, "sub/deep")

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_worktree_with_relative_links(self):
        self.commit()
        git("worktree", "add", "-q", self.tree, cwd=self.main)
        own = os.path.join(self.main, ".git/worktrees/tree")
        pathlib.Path(self.tree, ".git").write_text(f"gitdir: {os.path.relpath(own, self.tree)}\n")
        self.prepares(self.tree, self.main)

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_git_directory_elsewhere_is_no_worktree(self):
        # A submodule has the same layout.
        self.write(self.main)
        git("init", "-q", "--separate-git-dir", os.path.join(self.base, "store"), cwd=self.main)
        self.prepares(self.main, self.main)

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_empty_without_a_main_checkout(self):
        self.commit()
        for bare in ("bare.git", "hidden/.git"):
            with self.subTest(bare):
                store = os.path.join(self.base, bare)
                tree = os.path.join(self.base, "of-" + bare.split("/")[0])
                git("clone", "-q", "--bare", self.main, store, cwd=self.base)
                git("worktree", "add", "-q", tree, cwd=store)
                self.prepares(tree, "")
        plain = os.path.join(self.base, "plain")
        self.write(plain)
        self.prepares(plain, "")

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_lost_main_checkout_is_an_error(self):
        self.commit()
        git("worktree", "add", "-q", self.tree, cwd=self.main)
        shutil.move(self.main, self.main + " moved")
        ran = self.call("setup", cwd=self.tree)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""))
        self.assertIn("main checkout", ran.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.tree, "log")))

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_bare_repository_inside_another_checkout(self):
        self.commit()
        bare = os.path.join(self.main, "bare")
        git("clone", "-q", "--bare", self.main, bare, cwd=self.base)
        self.write(bare)
        self.prepares(bare, "")

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_worktree_of_a_repository_with_core_worktree(self):
        self.commit()
        real = os.path.join(self.base, "real")
        os.mkdir(os.path.join(self.base, "elsewhere"))
        git("clone", "-q", "--separate-git-dir=elsewhere/.git", self.main, real, cwd=self.base)
        git("worktree", "add", "-q", self.tree, cwd=real)
        git("config", "core.worktree", real, cwd=real)
        self.prepares(self.tree, real)
        self.prepares(real, real)

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_worktree_of_a_repository_that_does_not_name_its_checkout(self):
        self.commit()
        git("clone", "-q", "--separate-git-dir=store", self.main, "real", cwd=self.base)
        git("worktree", "add", "-q", self.tree, cwd=os.path.join(self.base, "real"))
        self.prepares(self.tree, "")
        # A core.worktree that leads to another repository, or to none, names no checkout either.
        for wrong in (self.main, os.path.join(self.base, "linked")):
            git("config", "core.worktree", wrong, cwd=os.path.join(self.base, "store"))
            self.prepares(self.tree, "")

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_index_does_not_decide(self):
        self.commit()
        empty = os.path.join(self.base, "empty")
        git("clone", "-q", "--no-checkout", self.main, empty, cwd=self.base)
        git("worktree", "add", "-q", self.tree, cwd=empty)
        self.prepares(self.tree, empty)
        store = os.path.join(self.base, "hidden/.git")
        tree = os.path.join(self.base, "of-hidden")
        git("clone", "-q", "--bare", self.main, store, cwd=self.base)
        git("read-tree", "HEAD", cwd=store)
        git("worktree", "add", "-q", tree, cwd=store)
        self.prepares(tree, "")

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_worktree_of_a_submodule(self):
        self.commit()
        outer = os.path.join(self.base, "outer")
        git("init", "-q", outer, cwd=self.base)
        git("-c", "protocol.file.allow=always", "submodule", "add", self.main, "sub", cwd=outer)
        sub = os.path.join(outer, "sub")
        git("worktree", "add", "-q", self.tree, cwd=sub)
        self.prepares(self.tree, sub)
        self.prepares(sub, sub)

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_replaced_main_checkout_is_an_error(self):
        self.commit()
        git("worktree", "add", "-q", self.tree, cwd=self.main)
        shutil.move(self.main, self.main + " moved")
        git("clone", "-q", self.main + " moved", self.main, cwd=self.base)
        other = os.path.join(self.base, "other", "tree")
        git("worktree", "add", "-q", other, cwd=self.main)
        ran = self.call("setup", cwd=self.tree)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""))
        self.assertIn("does not list the worktree", ran.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.tree, "log")))
        self.prepares(other, self.main)

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_replaced_main_checkout_with_a_similar_path_is_an_error(self):
        # Read as text, both paths would show the same replacement character.
        self.commit()
        tree = os.path.join(self.base, "odd\ufffd", "tree")
        git("worktree", "add", "-q", tree, cwd=self.main)
        shutil.move(self.main, self.main + " moved")
        git("clone", "-q", self.main + " moved", self.main, cwd=self.base)
        git("worktree", "add", "-q", os.fsencode(self.base) + b"/odd\xff/tree", cwd=self.main)
        ran = self.call("setup", cwd=tree)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""))
        self.assertIn("does not list the worktree", ran.stderr)

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_worktree_listed_through_a_link(self):
        self.commit()
        before = os.path.join(self.base, "before")
        git("worktree", "add", "-q", os.path.join(before, "tree"), cwd=self.main)
        # Git keeps the old path, which still leads to the worktree.
        os.rename(before, os.path.join(self.base, "linked"))
        os.symlink("linked", before)
        self.prepares(self.tree, self.main)

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_called_from_a_git_hook(self):
        self.commit()
        git("worktree", "add", "-q", self.tree, cwd=self.main)
        other = os.path.join(self.base, "other")
        git("clone", "-q", self.main, other, cwd=self.base)
        config = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.bare", "GIT_CONFIG_VALUE_0": "true"}
        for caller in (
            {"GIT_DIR": other + "/.git", "GIT_WORK_TREE": other, "GIT_COMMON_DIR": other + "/.git"},
            {"GIT_CONFIG_PARAMETERS": "'core.bare'='true'"},
            config,
            {"GIT_OBJECT_DIRECTORY": ".git/objects"},
        ):
            with self.subTest(caller), unittest.mock.patch.dict(os.environ, caller):
                self.prepares(self.tree, self.main)
                self.prepares(self.main, self.main)

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_every_variable_of_one_repository_is_removed(self):
        # A newer Git can add a variable to its list.
        listed = subprocess.run(["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, check=True).stdout.split()
        source = pathlib.Path(__file__).resolve().parents[1].joinpath("checkout.blood").read_text()
        self.assertEqual([name for name in listed if f'"{name}"' not in source], [])

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_git_missing_or_refusing(self):
        self.commit()
        plain = os.path.join(self.base, "plain")
        self.write(plain)
        tools = os.path.join(self.base, "tools")
        os.mkdir(tools)
        os.symlink(shutil.which("sh"), os.path.join(tools, "sh"))
        with unittest.mock.patch.dict(os.environ, PATH=tools):
            self.prepares(plain, "")
            ran = self.call("setup", cwd=self.main)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""))
        self.assertIn("cannot start git", ran.stderr)
        # Git's own tests use this variable to simulate a repository of another user.
        with unittest.mock.patch.dict(os.environ, GIT_TEST_ASSUME_DIFFERENT_OWNER="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1"):
            ran = self.call("setup", cwd=self.main)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""))
        self.assertIn("dubious ownership", ran.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.main, "log")))

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_ignored_sigchld(self):
        self.commit()
        before = signal.signal(signal.SIGCHLD, signal.SIG_IGN)
        try:
            process = subprocess.Popen([self.dev, "setup"], cwd=self.main)
        finally:
            signal.signal(signal.SIGCHLD, before)
        process.wait(20)
        self.assertEqual(self.log(self.main), [f"first|{self.main}|{self.main}", f"second|{self.main}|{self.main}"])

    # @mara verifies REQ-SETUP-MAIN-CHECKOUT
    def test_other_worktree_with_a_path_that_is_not_utf8(self):
        self.commit()
        git("worktree", "add", "-q", "-b", "odd", os.fsencode(self.base) + b"/odd\xff", cwd=self.main)
        git("worktree", "add", "-q", self.tree, cwd=self.main)
        self.prepares(self.tree, self.main)

    # @mara verifies REQ-SETUP
    def test_first_failure_stops(self):
        self.commit('format = 1\n[setup]\nrun = ["sh say one", "sh say two 7", "sh say three"]\n')
        self.assertEqual(self.call("setup", cwd=self.main).returncode, 7)
        self.assertEqual([line.split("|")[0] for line in self.log(self.main)], ["one", "two"])

    # @mara verifies REQ-SHARED-ENV
    def test_shared_and_own_environment(self):
        run = "run = '''sh -c 'echo \"$A|$B|$C|$DEV_MAIN_CHECKOUT\"' '''\n"
        self.commit('format = 1\n[env]\nA = "shared"\nB = "shared"\n[setup]\n' + run + 'env = { B = "setup", C = "setup" }\n')
        ran = self.call("setup", cwd=self.main)
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, f"shared|setup|setup|{self.main}\n", ""))

    # @mara verifies REQ-SETUP
    def test_nothing_to_do_without_a_section(self):
        self.commit('format = 1\n[task]\nbuild = "sh say build"\n')
        ran = self.call("setup", cwd=self.main)
        self.assertEqual((ran.returncode, ran.stdout), (0, ""))
        self.assertIn("nothing to set up", ran.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.main, "log")))

    # @mara verifies REQ-SETUP
    def test_arguments_and_variants_are_refused(self):
        self.commit()
        for words in (["x"], ["--variant", "x"], ["--variant=x"], ["--fast"], ["--", "x"]):
            with self.subTest(words):
                ran = self.call("setup", *words, cwd=self.main)
                self.assertEqual((ran.returncode, ran.stdout), (2, ""))
                self.assertIn("setup takes no arguments", ran.stderr)
                self.assertFalse(os.path.exists(os.path.join(self.main, "log")))

    # @mara verifies REQ-CLEANUP
    # @mara verifies REQ-SETUP
    def test_cleanup_without_run(self):
        self.commit('format = 1\n[setup]\ncleanup = ["sh say first", "sh say second"]\n')
        git("worktree", "add", "-q", self.tree, cwd=self.main)
        ran = self.call("setup", cwd=self.tree)
        self.assertEqual((ran.returncode, ran.stdout), (0, ""))
        self.assertIn("nothing to set up", ran.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.tree, "log")))
        # Berth would say how it was called.
        tools = os.path.join(self.base, "tools")
        os.mkdir(tools)
        pathlib.Path(tools, "berth").write_text("#!/bin/sh\necho queued\n")
        os.chmod(os.path.join(tools, "berth"), 0o755)
        ran = self.call("cleanup", cwd=os.path.join(self.tree, "sub/deep"), env={**os.environ, "PATH": tools + os.pathsep + os.environ["PATH"]})
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "", ""))
        self.assertEqual(self.log(self.tree), [f"first|{self.tree}|{self.main}", f"second|{self.tree}|{self.main}"])

    # @mara verifies REQ-CLEANUP
    def test_setup_and_cleanup_run_only_their_own_commands(self):
        self.commit('format = 1\n[setup]\nrun = "sh say run"\ncleanup = ["sh say one", "sh say two 7", "sh say three"]\n')
        self.assertEqual(self.call("cleanup", cwd=self.main).returncode, 7)
        self.assertEqual([line.split("|")[0] for line in self.log(self.main)], ["one", "two"])
        self.assertEqual(self.call("setup", cwd=self.main).returncode, 0)
        self.assertEqual([line.split("|")[0] for line in self.log(self.main)], ["one", "two", "run"])

    # @mara verifies REQ-CLEANUP
    # @mara verifies REQ-SHARED-ENV
    def test_shared_and_own_environment_of_cleanup(self):
        cleanup = "cleanup = '''sh -c 'echo \"$A|$B|$C|$DEV_MAIN_CHECKOUT\"' '''\n"
        self.commit('format = 1\n[env]\nA = "shared"\nB = "shared"\n[setup]\n' + cleanup + 'env = { B = "setup", C = "setup" }\n')
        ran = self.call("cleanup", cwd=self.main)
        self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, f"shared|setup|setup|{self.main}\n", ""))

    # @mara verifies REQ-CLEANUP
    def test_nothing_to_clean_up(self):
        for text in ("format = 1\n", SETUP):
            with self.subTest(text):
                self.write(self.main, text)
                ran = self.call("cleanup", cwd=self.main)
                self.assertEqual((ran.returncode, ran.stdout), (0, ""))
                self.assertIn("nothing to clean up", ran.stderr)
                self.assertFalse(os.path.exists(os.path.join(self.main, "log")))

    # @mara verifies REQ-CLEANUP
    def test_cleanup_takes_no_arguments(self):
        self.commit('format = 1\n[setup]\ncleanup = "sh say first"\n')
        for words in (["x"], ["--variant", "x"], ["--", "x"]):
            with self.subTest(words):
                ran = self.call("cleanup", *words, cwd=self.main)
                self.assertEqual((ran.returncode, ran.stdout), (2, ""))
                self.assertIn("cleanup takes no arguments", ran.stderr)
                self.assertFalse(os.path.exists(os.path.join(self.main, "log")))

    # @mara verifies REQ-SETUP
    # @mara verifies REQ-SIGNALS
    def test_signal_stops_setup(self):
        wait = "trap 'exit 0' TERM; touch waiting; while :; do sleep .05; done\n"
        self.commit('format = 1\n[setup]\nrun = ["sh wait", "sh say after"]\n')
        pathlib.Path(self.main, "wait").write_text(wait)
        process = subprocess.Popen([self.dev, "setup"], cwd=self.main, stderr=subprocess.DEVNULL)
        self.addCleanup(process.kill)
        end = time.time() + 10
        while not os.path.exists(os.path.join(self.main, "waiting")) and time.time() < end:
            time.sleep(0.01)
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.wait(20), 128 + signal.SIGTERM)
        self.assertFalse(os.path.exists(os.path.join(self.main, "log")))
