"""Checks project discovery, exclude, and root setting inheritance in real Git repositories."""
import json
import os
import pathlib
import shutil
import signal
import subprocess
import time

from support import DevTest, commit, git


class Projects(DevTest):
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
        self.assertEqual((ran.returncode, ran.stderr), (0, ""), ran.stderr)
        return ran.stdout

    def refused(self, *words, **options):
        ran = self.call(*words, **options)
        self.assertEqual((ran.returncode, ran.stdout), (2, ""), ran.stderr)
        return ran.stderr

    # @mara verifies REQ-PROJECT-FOUND
    # @mara verifies REQ-LIST
    def test_finds_projects_and_honors_gitignore_submodules_and_exclude(self):
        sub_src = os.path.join(self.base, "sub_src")
        os.makedirs(sub_src)
        git("init", "-q", cwd=sub_src)
        pathlib.Path(sub_src, "dev.toml").write_text('format = 1\n[task]\nsub = "true"\n')
        commit("sub", sub_src)

        self.write(".gitignore", "ignored/\n")
        self.write("dev.toml", 'format = 1\nexclude = ["tests/fixtures/**"]\n[task]\nfmt = "echo root"\n')
        self.write("server/dev.toml", 'format = 1\n[task]\ntest = "echo server"\n')
        self.write("services/mail/dev.toml", 'format = 1\n[task]\ntest = "echo mail"\n')
        self.write("ignored/dev.toml", "not valid toml =\n")
        self.write("tests/fixtures/dev.toml", "not valid toml =\n")
        self.write("tests/fixtures/bad/dev.toml", "not valid toml =\n")
        self.write("deleted/dev.toml", "format = 1\n")

        nested_git = os.path.join(self.root, "nested_git")
        os.makedirs(nested_git)
        git("init", "-q", cwd=nested_git)
        pathlib.Path(nested_git, "dev.toml").write_text("not valid toml =\n")

        git("add", ".gitignore", "dev.toml", "server/dev.toml", "deleted/dev.toml")
        git("commit", "-qm", "init")
        git("-c", "protocol.file.allow=always", "submodule", "add", "-q", sub_src, "vendor/sub")
        os.unlink("deleted/dev.toml")

        data = json.loads(self.ok("list", "--json"))
        self.assertEqual([t["name"] for t in data["tasks"]], ["fmt"])
        self.assertEqual([(p["name"], [t["name"] for t in p["tasks"]]) for p in data["projects"]], [
            ("server", ["test"]),
            ("services/mail", ["test"]),
        ])
        text = self.ok("list")
        self.assertIn("fmt\n  run: echo root", text)
        self.assertIn("project server\n  test\n    run: echo server", text)
        self.assertIn("project services/mail\n  test\n    run: echo mail", text)

    # @mara verifies REQ-PROJECT-FOUND
    def test_repository_without_root_dev_toml(self):
        self.write("server/dev.toml", 'format = 1\n[task]\ntest = "echo server"\n')
        self.write("web/dev.toml", 'format = 1\n[task]\ntest = "echo web"\n')
        data = json.loads(self.ok("list", "--json"))
        self.assertEqual(data["tasks"], [])
        self.assertEqual([p["name"] for p in data["projects"]], ["server", "web"])
        self.assertEqual(self.ok("test", cwd="server"), "server\n")
        self.assertIn("every dev.toml is valid", self.ok("doctor"))

    # @mara verifies REQ-PROJECT-FOUND
    def test_exclude_validation_and_project_only_rules(self):
        for bad in ('exclude = [""]\n', 'exclude = ["/abs"]\n', 'exclude = ["a/../b"]\n', 'exclude = ["."]\n'):
            with self.subTest(bad):
                self.write("dev.toml", "format = 1\n" + bad)
                self.assertIn("exclude", self.refused("doctor"))
        self.write("dev.toml", "format = 1\n")
        self.write("server/dev.toml", 'format = 1\nexclude = ["a"]\n')
        self.assertIn("exclude belongs only in the dev.toml at the root", self.refused("doctor"))
        self.write("server/dev.toml", 'format = 1\n[release]\ntag = "v{version}"\nread_version = "echo 1.0.0"\n')
        self.assertIn("every dev.toml is valid", self.ok("doctor"))
        self.write("server/dev.toml", 'format = 1\n[release]\nassets = ["dist/*"]\n')
        self.assertIn("has no tag, and the root has no tag either", self.refused("doctor"))

    # @mara verifies REQ-PROJECT-SETTINGS
    def test_root_env_reaches_projects_and_project_wins(self):
        self.write("dev.toml", 'format = 1\n[env]\nA = "root"\nB = "root"\n')
        self.write("server/dev.toml", 'format = 1\n[env]\nB = "project"\nC = "project"\n[task.show]\nrun = """sh -c \'echo "$A|$B|$C"\'"""\n')
        self.assertEqual(self.ok("show", cwd="server"), "root|project|project\n")
        data = json.loads(self.ok("list", "--json"))
        self.assertEqual(data["projects"][0]["tasks"][0]["env"], {"A": "root", "B": "project", "C": "project"})

    # @mara verifies REQ-PROJECT-SETTINGS
    def test_setup_and_cleanup_order_at_root_and_in_project(self):
        log = os.path.join(self.root, "order.log")
        self.write("dev.toml", f'''format = 1
[env]
SHARED = "from-root"
[setup]
run = """sh -c 'echo "setup:root:$SHARED:$PWD" >> "{log}"'"""
cleanup = """sh -c 'echo "cleanup:root:$SHARED:$PWD" >> "{log}"'"""
''')
        self.write("a/dev.toml", f'''format = 1
[env]
SHARED = "from-a"
[setup]
run = """sh -c 'echo "setup:a:$SHARED:$PWD" >> "{log}"'"""
cleanup = """sh -c 'echo "cleanup:a:$SHARED:$PWD" >> "{log}"'"""
''')
        self.write("b/dev.toml", f'''format = 1
[setup]
run = """sh -c 'echo "setup:b:$SHARED:$PWD" >> "{log}"'"""
cleanup = """sh -c 'echo "cleanup:b:$SHARED:$PWD" >> "{log}"'"""
''')
        self.ok("setup")
        self.assertEqual(pathlib.Path(log).read_text().splitlines(), [
            f"setup:root:from-root:{self.root}",
            f"setup:a:from-a:{self.root}/a",
            f"setup:b:from-root:{self.root}/b",
        ])
        pathlib.Path(log).unlink()
        self.ok("setup", cwd="b")
        self.assertEqual(pathlib.Path(log).read_text().splitlines(), [
            f"setup:root:from-root:{self.root}",
            f"setup:b:from-root:{self.root}/b",
        ])
        pathlib.Path(log).unlink()
        self.ok("cleanup")
        self.assertEqual(pathlib.Path(log).read_text().splitlines(), [
            f"cleanup:b:from-root:{self.root}/b",
            f"cleanup:a:from-a:{self.root}/a",
            f"cleanup:root:from-root:{self.root}",
        ])
        pathlib.Path(log).unlink()
        self.ok("cleanup", cwd="a")
        self.assertEqual(pathlib.Path(log).read_text().splitlines(), [
            f"cleanup:a:from-a:{self.root}/a",
            f"cleanup:root:from-root:{self.root}",
        ])

    # @mara verifies REQ-PROJECT-SETTINGS
    def test_doctor_checks_root_and_all_projects_and_names_the_project(self):
        tools = os.path.join(self.root, "tools")
        os.makedirs(tools)
        for name in ("root-tool", "proj-tool"):
            exe = pathlib.Path(tools, name)
            exe.write_text("#!/bin/sh\nexit 0\n")
            exe.chmod(0o755)
        self.write("dev.toml", f'format = 1\n[env]\nPATH = "{tools}:{os.environ["PATH"]}"\n[doctor]\nprograms = ["root-tool", "missing-root"]\n')
        self.write("server/dev.toml", 'format = 1\n[doctor]\nprograms = ["proj-tool", "missing-server"]\n')
        self.write("web/dev.toml", 'format = 1\n[doctor]\nprograms = ["missing-web"]\n')

        ran = self.call("doctor")
        self.assertEqual(ran.returncode, 1)
        self.assertNotIn("valid", ran.stdout)
        self.assertEqual(ran.stderr.splitlines(), [
            "dev: cannot find the program missing-root",
            "dev: server: cannot find the program missing-server",
            "dev: web: cannot find the program missing-web",
        ])

        self.write("dev.toml", f'format = 1\n[env]\nPATH = "{tools}:{os.environ["PATH"]}"\n[doctor]\nprograms = ["root-tool"]\n')
        self.write("server/dev.toml", 'format = 1\n[doctor]\nprograms = ["proj-tool"]\n')
        self.write("web/dev.toml", "format = 1\n")
        self.assertIn("every dev.toml is valid, and every program in [doctor] is there", self.ok("doctor"))

    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-PROJECT-SETTINGS
    def test_setup_signal_stops_remaining_projects_and_leaves_signals_unblocked(self):
        # First step traps SIGTERM and exits 0: second project must not run.
        self.write("dev.toml", '''format = 1
[setup]
run = """sh -c 'trap "exit 0" TERM; : >ready1; while :; do sleep 0.05; done'"""
''')
        self.write("a/dev.toml", 'format = 1\n[setup]\nrun = "sh -c \': >../ran_a\'"\n')
        proc = subprocess.Popen([self.dev, "setup"], cwd=self.root, stderr=subprocess.PIPE)
        self.addCleanup(proc.kill)
        end = time.time() + 10
        while not os.path.exists("ready1") and time.time() < end:
            time.sleep(0.02)
        proc.send_signal(signal.SIGTERM)
        self.assertEqual(proc.wait(20), 128 + signal.SIGTERM)
        self.assertFalse(os.path.exists("ran_a"))

        # Second step must receive SIGTERM unblocked and handle it.
        self.write("dev.toml", 'format = 1\n[setup]\nrun = "true"\n')
        self.write("a/dev.toml", '''format = 1
[setup]
run = """sh -c 'trap "exit 27" TERM; : >../ready2; while :; do sleep 0.05; done'"""
''')
        proc2 = subprocess.Popen([self.dev, "setup"], cwd=self.root, stderr=subprocess.PIPE)
        self.addCleanup(proc2.kill)
        end = time.time() + 10
        while not os.path.exists("ready2") and time.time() < end:
            time.sleep(0.02)
        proc2.send_signal(signal.SIGTERM)
        self.assertEqual(proc2.wait(20), 27)

    # @mara verifies REQ-PROJECT-FOUND
    def test_symlinked_project_dir_and_pathspec_env_and_excluded_non_utf8(self):
        self.write("dev.toml", 'format = 1\nexclude = ["excluded/**/**"]\n')
        self.write("old/dev.toml", 'format = 1\n[task]\nt = "true"\n')
        git("add", "dev.toml", "old/dev.toml")
        git("commit", "-qm", "init")
        shutil.move("old", "new")
        os.symlink("new", "old")

        # Non-UTF-8 directory beneath an excluded folder must not break discovery.
        bad_dir = os.path.join(os.fsencode(self.root), b"excluded", b"bad\xff")
        os.makedirs(bad_dir)
        with open(os.path.join(bad_dir, b"dev.toml"), "wb") as f:
            f.write(b"not valid toml =\n")

        env = {**os.environ, "GIT_LITERAL_PATHSPECS": "1"}
        data = json.loads(self.ok("list", "--json", env=env))
        self.assertEqual([p["name"] for p in data["projects"]], ["new"])

    # @mara verifies REQ-PROJECT-FOUND
    def test_unreadable_directory_fails_discovery(self):
        self.write("dev.toml", 'format = 1\nexclude = ["ignored_closed/**"]\n[task]\nt = "echo ok"\n')
        self.write("closed/dev.toml", 'format = 1\n[doctor]\nprograms = ["no-such-program"]\n')
        os.chmod("closed", 0o000)
        try:
            ran = self.call("doctor")
            self.assertEqual(ran.returncode, 2)
            self.assertIn("cannot find projects", ran.stderr)
        finally:
            os.chmod("closed", 0o755)
        shutil.rmtree("closed")

        # An unreadable directory inside exclude (including apostrophes) and GIT_TRACE must not break commands.
        self.write("dev.toml", 'format = 1\nexclude = ["ignored_closed/**", "team\'s/**"]\n[task]\nt = "echo ok"\n')
        self.write("ignored_closed/dev.toml", "format = 1\n")
        self.write("team's/dev.toml", "format = 1\n")
        os.chmod("ignored_closed", 0o000)
        os.chmod("team's", 0o000)
        self.addCleanup(os.chmod, os.path.join(self.root, "ignored_closed"), 0o755)
        self.addCleanup(os.chmod, os.path.join(self.root, "team's"), 0o755)
        traced = {**os.environ, "GIT_TRACE": "1", "GIT_TRACE2": "1", "GIT_TRACE_PERFORMANCE": "1"}
        self.assertEqual(self.ok("t", env=traced), "ok\n")

        # An unreadable nested .gitignore must fail discovery instead of ignoring its rules.
        self.write("sub/.gitignore", "hidden/\n")
        self.write("sub/hidden/dev.toml", 'format = 1\n[task]\nt = "echo hidden"\n')
        os.chmod("sub/.gitignore", 0o000)
        try:
            ran = self.call("doctor")
            self.assertEqual(ran.returncode, 2)
            self.assertIn("cannot find projects", ran.stderr)
        finally:
            os.chmod("sub/.gitignore", 0o644)

    # @mara verifies REQ-EXTENSION
    # @mara verifies REQ-PROJECT-FOUND
    def test_extension_dispatch_matches_excluded_fixture_and_ignores_unrelated_broken_project(self):
        self.write("dev.toml", 'format = 1\nexclude = ["fixtures/**"]\n[task]\nnpm = "echo root-npm"\n')
        self.write("fixtures/a/dev.toml", "format = 1\n")
        self.write("web/dev.toml", 'format = 1\n[task]\nt = "echo web"\n[setup]\nrun = "true"\ncleanup = "true"\n')
        self.assertEqual(self.ok("npm", cwd="fixtures/a"), "root-npm\n")
        self.write("broken/dev.toml", "not valid toml =\n")
        self.assertEqual(self.ok("t", cwd="web"), "web\n")
        self.ok("setup", cwd="web")
        self.ok("cleanup", cwd="web")

        # Extension must keep inherited SIGCHLD = SIG_IGN.
        shutil.rmtree("broken")
        tools = os.path.join(self.base, "ext-tools")
        os.makedirs(tools, exist_ok=True)
        ext = pathlib.Path(tools, "dev-sigcheck")
        ext.write_text("#!/usr/bin/env python3\nimport signal, sys\nprint(signal.getsignal(signal.SIGCHLD) == signal.SIG_IGN)\n")
        ext.chmod(0o755)
        before = signal.signal(signal.SIGCHLD, signal.SIG_IGN)
        try:
            ran = self.call("sigcheck", env={**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"})
        finally:
            signal.signal(signal.SIGCHLD, before)
        self.assertEqual((ran.returncode, ran.stdout.strip(), ran.stderr), (0, "True", ""))

    # @mara verifies REQ-PROJECT-SETTINGS
    def test_release_plan_in_project_uses_root_release_settings(self):
        self.write("dev.toml", 'format = 1\n[release]\ntag = "v{version}"\nread_version = "echo 0.1.0"\n')
        self.write("server/dev.toml", 'format = 1\n[task]\nt = "true"\n')
        git("add", "dev.toml", "server/dev.toml")
        git("commit", "-qm", "feat: start")
        shown = self.ok("release", "plan", cwd="server")
        self.assertIn("current version: 0.1.0", shown)
