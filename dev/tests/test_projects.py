"""Checks project discovery, exclude, and root setting inheritance in real Git repositories."""
import json
import os
import pathlib
import subprocess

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
        self.assertIn("release belongs only in the dev.toml at the root", self.refused("doctor"))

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
