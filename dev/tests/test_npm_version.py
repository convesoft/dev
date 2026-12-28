"""Checks `dev-npm version` against real package.json and package-lock.json files."""
import json
import os
import pathlib
import subprocess

from support import DevTest, commit, git


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


class NpmVersionTest(DevTest):
    def npm_ext(self, *words, cwd, env=None):
        run_env = os.environ.copy() if env is None else env
        return subprocess.run(
            [os.environ["DEV_NPM"], *words],
            cwd=cwd,
            env=run_env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    # @mara verifies REQ-NPM-VERSION
    def test_reads_and_writes_package_json_and_lockfile_without_scripts_or_git_changes(self):
        root = pathlib.Path(self.dir.name, "npm-repo")
        root.mkdir()
        git("init", "-q", cwd=root)
        pkg_text = (
            "{\r\n"
            '  "name": "demo-pkg",\r\n'
            '  "version": "0.1.0",\r\n'
            '  "scripts": {\r\n'
            '    "preversion": "exit 1",\r\n'
            '    "version": "exit 1",\r\n'
            '    "postversion": "exit 1"\r\n'
            "  },\r\n"
            '  "custom": 1.50\r\n'
            "}\r\n"
        )
        write(root / "package.json", pkg_text)
        subprocess.run(
            ["npm", "install", "--package-lock-only", "--ignore-scripts", "--offline"],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        )
        lock_before = (root / "package-lock.json").read_text()
        self.assertIn('"version": "0.1.0"', lock_before)
        commit("initial", cwd=root)
        refs_before = git("for-each-ref", cwd=root)
        head_before = git("rev-parse", "HEAD", cwd=root)

        read = self.npm_ext("version", cwd=root)
        self.assertEqual((read.returncode, read.stdout, read.stderr), (0, "0.1.0\n", ""))

        set_ver = self.npm_ext("version", "0.2.0-rc.1", cwd=root)
        self.assertEqual((set_ver.returncode, set_ver.stdout, set_ver.stderr), (0, "", ""))

        # Only the version string changed in package.json; CRLF, indentation, order, scripts and 1.50 stay intact.
        self.assertEqual((root / "package.json").read_bytes(), pkg_text.replace("0.1.0", "0.2.0-rc.1").encode())
        read2 = self.npm_ext("version", cwd=root)
        self.assertEqual((read2.returncode, read2.stdout, read2.stderr), (0, "0.2.0-rc.1\n", ""))

        # package-lock.json root version and packages[""].version updated; nothing else touched.
        lock_after = json.loads((root / "package-lock.json").read_text())
        self.assertEqual(lock_after["version"], "0.2.0-rc.1")
        self.assertEqual(lock_after["packages"][""]["version"], "0.2.0-rc.1")
        self.assertEqual((root / "package-lock.json").read_text(), lock_before.replace("0.1.0", "0.2.0-rc.1"))

        # No git commit and no git tag were created.
        self.assertEqual(git("rev-parse", "HEAD", cwd=root), head_before)
        self.assertEqual(git("for-each-ref", cwd=root), refs_before)

        # Repeating the same version is idempotent.
        again = self.npm_ext("version", "0.2.0-rc.1", cwd=root)
        self.assertEqual((again.returncode, again.stdout, again.stderr), (0, "", ""))

    # @mara verifies REQ-NPM-VERSION
    def test_does_not_create_lockfile_when_absent_and_works_via_dev_npm(self):
        root = pathlib.Path(self.dir.name, "no-lock")
        write(root / "package.json", '{\n  "name": "solo",\n  "version": "1.0.0"\n}\n')
        env = os.environ.copy()
        env["PATH"] = f"{os.path.dirname(os.environ['DEV_NPM'])}:{env['PATH']}"

        via_read = self.call("npm", "version", cwd=root, env=env)
        self.assertEqual((via_read.returncode, via_read.stdout, via_read.stderr), (0, "1.0.0\n", ""))

        via_set = self.call("npm", "version", "1.1.0", cwd=root, env=env)
        self.assertEqual((via_set.returncode, via_set.stdout, via_set.stderr), (0, "", ""))
        self.assertFalse((root / "package-lock.json").exists())
        self.assertEqual((root / "package.json").read_text(), '{\n  "name": "solo",\n  "version": "1.1.0"\n}\n')

    # @mara verifies REQ-NPM-VERSION
    def test_refuses_missing_invalid_or_corrupt_files_without_partial_writes(self):
        empty = pathlib.Path(self.dir.name, "empty")
        empty.mkdir()
        res = self.npm_ext("version", cwd=empty)
        self.assertEqual(res.returncode, 1)
        self.assertIn("No package.json", res.stderr)

        bad_ver = pathlib.Path(self.dir.name, "bad-ver")
        write(bad_ver / "package.json", '{"name": "bad", "version": "1.0.0+meta"}\n')
        res = self.npm_ext("version", cwd=bad_ver)
        self.assertEqual(res.returncode, 1)
        self.assertIn("build metadata", res.stderr)

        # Corrupt package-lock.json stops before touching package.json.
        corrupt_lock = pathlib.Path(self.dir.name, "corrupt-lock")
        orig_pkg = '{"name": "atomic", "version": "0.1.0"}\n'
        write(corrupt_lock / "package.json", orig_pkg)
        write(corrupt_lock / "package-lock.json", "{not json")
        res = self.npm_ext("version", "0.2.0", cwd=corrupt_lock)
        self.assertEqual(res.returncode, 1)
        self.assertIn("Cannot parse", res.stderr)
        self.assertEqual((corrupt_lock / "package.json").read_text(), orig_pkg)

        # Invalid [extension.npm] settings are refused even for version.
        bad_cfg = pathlib.Path(self.dir.name, "bad-cfg")
        write(bad_cfg / "package.json", orig_pkg)
        write(bad_cfg / "dev.toml", 'format = 1\n[extension.npm]\nclient = "yarn"\n')
        res = self.npm_ext("version", cwd=bad_cfg)
        self.assertEqual(res.returncode, 2)
        self.assertIn("yarn", res.stderr)

    # @mara verifies REQ-NPM-VERSION
    def test_refuses_symlinks_outside_current_directory(self):
        outside = pathlib.Path(self.dir.name, "outside-npm")
        outside_pkg = outside / "package.json"
        outside_lock = outside / "package-lock.json"
        orig_pkg = '{"name": "ext", "version": "0.1.0"}\n'
        orig_lock = '{"name": "ext", "version": "0.1.0", "lockfileVersion": 3, "packages": {"": {"version": "0.1.0"}}}\n'
        write(outside_pkg, orig_pkg)
        write(outside_lock, orig_lock)

        # Symlinked package-lock.json pointing outside cwd must be refused without editing either file.
        repo1 = pathlib.Path(self.dir.name, "sym-lock")
        write(repo1 / "package.json", orig_pkg)
        os.symlink(outside_lock, repo1 / "package-lock.json")
        res1 = self.npm_ext("version", "0.2.0", cwd=repo1)
        self.assertEqual(res1.returncode, 1)
        self.assertIn("leads outside", res1.stderr)
        self.assertEqual((repo1 / "package.json").read_text(), orig_pkg)
        self.assertEqual(outside_lock.read_text(), orig_lock)

        # Symlinked package.json pointing outside cwd must be refused on both read and write.
        repo2 = pathlib.Path(self.dir.name, "sym-pkg")
        repo2.mkdir()
        os.symlink(outside_pkg, repo2 / "package.json")
        res2 = self.npm_ext("version", cwd=repo2)
        self.assertEqual(res2.returncode, 1)
        self.assertIn("leads outside", res2.stderr)
        res3 = self.npm_ext("version", "0.2.0", cwd=repo2)
        self.assertEqual(res3.returncode, 1)
        self.assertIn("leads outside", res3.stderr)
        self.assertEqual(outside_pkg.read_text(), orig_pkg)
