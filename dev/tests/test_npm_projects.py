"""Checks `dev-npm` in a monorepo with projects."""
import io
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time

from npm_registry import Registry
from support import DevTest, git
from test_npm import OTHER, OWN, script
from test_npm_init import Repository as InitRepository
from test_npm_pack import NOTICES, PackTest
from test_npm_pack_pnpm import PNPM, PnpmPack
from test_npm_verify import CLIENT


class MonorepoPack(PackTest):
    def program_in(self, project, platform, version="1.2.3"):
        """Compiles a static program inside `project` with its notices."""
        file = self.repository / project / f"dist/{platform}/tool"
        file.parent.mkdir(parents=True, exist_ok=True)
        (file.parent / "NOTICES.txt").write_text(f"notices {project} {platform}\n")
        code = f'int puts(const char *); int main(void) {{ puts("tool {version}"); return 0; }}'
        options = ["-static"] if platform == f"linux-{OWN}" else ["-c", f"--target={'x86_64-linux-gnu' if platform == 'linux-x64' else 'aarch64-linux-gnu'}"]
        subprocess.run(["clang", *options, "-x", "c", "-", "-o", file], input=code, text=True, check=True)
        file.chmod(0o644)
        return file

    def read_in(self, folder, name, version="1.2.3"):
        file = folder / f"{name.removeprefix('@').replace('/', '-')}-{version}.tgz"
        with tarfile.open(file) as tar:
            files = {member.name.removeprefix("package/"): (tar.extractfile(member).read(), member.mode) for member in tar}
        return json.loads(files["package.json"][0]), files

    # @mara verifies REQ-NPM-PROJECTS
    def test_pack_scopes_paths_licences_and_excludes(self):
        for cpu in (OWN, OTHER):
            self.program_in("packages/tool", f"linux-{cpu}")
        self.write("dev.toml", 'format = 1\nexclude = ["fixtures/**"]\n[extension.npm]\nlicense = "MIT"\n[[extension.npm.package]]\nname = "@me/root"\nfiles = ["docs/index.md"]\n')
        self.write("packages/tool/dev.toml", 'format = 1\n[[extension.npm.package]]\n' + self.tool("shell", more='files = ["docs"]\n' + NOTICES))
        self.write("packages/tool/README.md", "tool readme")
        self.write("packages/tool/docs/guide.md", "tool guide")
        self.write("packages/lib/dev.toml", 'format = 1\n[[extension.npm.package]]\nname = "@me/lib"\nfrom = "."\n')
        self.write("packages/lib/package.json", {"name": "@me/lib", "version": "0.0.0", "main": "index.js", "files": ["index.js"]})
        self.write("packages/lib/index.js", "export default 1\n")
        self.write("packages/lib/README.md", "lib readme")
        self.write("packages/lib/LICENSE-APACHE", "Apache from lib")
        # Excluded and gitignored dev.toml files must not count or trigger errors.
        self.write(".gitignore", "ignored/\n")
        self.write("fixtures/bad/dev.toml", 'format = 1\n[[extension.npm.package]]\nname = "@me/root"\n')
        self.write("ignored/bad/dev.toml", 'format = 1\n[extension.npm]\nclient = "pnpm"\n')

        # At the root, pack covers the root and every project.
        self.packed()
        self.assertEqual(
            sorted(file.name for file in self.tarballs.iterdir()),
            sorted([
                "me-root-1.2.3.tgz",
                f"me-tool-linux-{OWN}-1.2.3.tgz",
                f"me-tool-linux-{OTHER}-1.2.3.tgz",
                "me-tool-1.2.3.tgz",
                "me-lib-1.2.3.tgz",
            ]),
        )
        # packages/tool has no LICENSE of its own, so it inherits the root LICENSE-MIT, while its paths start at packages/tool.
        manifest, files = self.read("@me/tool")
        self.assertEqual(manifest["license"], "MIT")
        self.assertEqual(manifest["repository"], {"type": "git", "url": "git+https://github.com/me/tool.git"})
        self.assertEqual(files["docs/guide.md"][0], b"tool guide")
        self.assertEqual(files["README.md"][0], b"tool readme")
        self.assertEqual(files["LICENSE-MIT"][0], b"MIT")
        self.assertNotIn("docs/index.md", files)
        _, plat_files = self.read(f"@me/tool-linux-{OWN}")
        self.assertEqual(plat_files["LICENSE-MIT"][0], b"MIT")
        self.assertEqual(plat_files["NOTICES.txt"][0], f"notices packages/tool linux-{OWN}\n".encode())
        # packages/lib has its own LICENSE-APACHE, so it does not get root's LICENSE-MIT.
        lib_manifest, lib_files = self.read("@me/lib")
        self.assertEqual(lib_manifest["license"], "MIT")
        self.assertIn("LICENSE-APACHE", lib_files)
        self.assertEqual(lib_files["LICENSE-APACHE"][0], b"Apache from lib")
        self.assertNotIn("LICENSE-MIT", lib_files)

        # Inside a project (or its subdirectory), pack covers only that project.
        for cwd in (self.repository / "packages/tool", self.repository / "packages/tool/docs"):
            out = self.repository / "packages/tool/out"
            ran = self.run_script(self.publisher, "pack", "1.2.3", str(out), cwd=cwd)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(
                sorted(file.name for file in out.iterdir()),
                sorted([f"me-tool-linux-{OWN}-1.2.3.tgz", f"me-tool-linux-{OTHER}-1.2.3.tgz", "me-tool-1.2.3.tgz"]),
            )

        # A symlink escaping a project folder into the root is refused.
        (self.repository / "packages/tool/docs/escape.md").symlink_to(self.repository / "docs/index.md")
        escaped = self.run_script(self.publisher, "pack", "1.2.3", str(self.repository / "packages/tool/out2"), cwd=self.repository / "packages/tool")
        self.assertNotEqual(escaped.returncode, 0)
        self.assertIn("link", escaped.stderr)
        (self.repository / "packages/tool/docs/escape.md").unlink()

        # Without a README.md in the project, packing fails even when the root has README.md.
        (self.repository / "packages/tool/README.md").unlink()
        no_readme = self.pack()
        self.assertEqual(no_readme.returncode, 1)
        self.assertIn("packages/tool/README.md is missing.", no_readme.stderr)
        self.write("packages/tool/README.md", "tool readme")

        # Without a LICENSE in either the project or the root, packing fails naming both folders.
        (self.repository / "LICENSE-MIT").unlink()
        no_licence = self.run_script(self.publisher, "pack", "1.2.3", str(self.repository / "packages/tool/out3"), cwd=self.repository / "packages/tool")
        self.assertEqual(no_licence.returncode, 1)
        self.assertIn(str((self.repository / "packages/tool").resolve()), no_licence.stderr)
        self.assertIn(str(self.repository.resolve()), no_licence.stderr)
        self.assertIn("LICENSE", no_licence.stderr)

    # @mara verifies REQ-NPM-PROJECTS
    def test_refuses_root_keys_and_duplicate_names_across_files(self):
        self.write("dev.toml", 'format = 1\n[extension.npm]\nlicense = "MIT"\n[[extension.npm.package]]\nname = "@me/root"\n')
        self.write("packages/a/dev.toml", 'format = 1\n[[extension.npm.package]]\nname = "@me/a"\nplatforms = ["linux-x64"]\n')
        for key_line in ('client = "npm"', 'workflow = "release.yml"', 'environment = "release"', 'license = "MIT"'):
            with self.subTest(key_line):
                self.write("packages/b/dev.toml", f"format = 1\n[extension.npm]\n{key_line}\n")
                ran = self.pack()
                self.assertEqual(ran.returncode, 2)
                self.assertIn("packages/b/dev.toml", ran.stderr)
                self.assertIn("belongs only in the dev.toml at the root", ran.stderr)
        # Same package name across two projects (including platform package collision) names both files, from root and from a project.
        self.write("packages/b/dev.toml", 'format = 1\n[[extension.npm.package]]\nname = "@me/a-linux-x64"\n')
        for cwd in (self.repository, self.repository / "packages/a"):
            ran = self.run_script(self.publisher, "pack", "1.2.3", "out/npm", cwd=cwd)
            self.assertEqual(ran.returncode, 2)
            self.assertIn("packages/a/dev.toml", ran.stderr)
            self.assertIn("packages/b/dev.toml", ran.stderr)
            self.assertIn("@me/a-linux-x64", ran.stderr)


class MonorepoPnpmPack(PnpmPack):
    # @mara verifies REQ-NPM-PROJECTS
    def test_pnpm_workspace_dependency_across_projects(self):
        self.use("fake")
        self.write("dev.toml", 'format = 1\n[extension.npm]\nclient = "pnpm"\nlicense = "MIT"\n')
        self.write("pnpm-workspace.yaml", {"packages": ["packages/*"]})
        self.write("packages/core/dev.toml", 'format = 1\n[[extension.npm.package]]\nname = "@me/core"\nfrom = "."\n')
        self.write("packages/core/package.json", {"name": "@me/core", "version": "0.0.0", "main": "index.js", "files": ["index.js"]})
        self.write("packages/core/index.js", "export const x = 1\n")
        self.write("packages/core/README.md", "core")
        self.write("packages/app/dev.toml", 'format = 1\n[[extension.npm.package]]\nname = "@me/app"\nfrom = "."\n')
        self.write("packages/app/package.json", {"name": "@me/app", "version": "0.0.0", "main": "index.js", "files": ["index.js"], "dependencies": {"@me/core": "workspace:*"}})
        self.write("packages/app/index.js", "export const y = 2\n")
        self.write("packages/app/README.md", "app")

        # Packing at the root packs both packages and rewrites workspace:* to the release version.
        self.packed()
        self.assertEqual(sorted(file.name for file in self.tarballs.iterdir()), ["me-app-1.2.3.tgz", "me-core-1.2.3.tgz"])
        app_manifest, app_files = self.read("@me/app")
        self.assertEqual(app_manifest["dependencies"], {"@me/core": "1.2.3"})
        self.assertEqual(app_files["LICENSE-MIT"][0], b"MIT")

        # Packing inside packages/app packs only @me/app and still resolves workspace:* to @me/core declared in packages/core/dev.toml.
        out = self.repository / "packages/app/out"
        ran = self.run_script(self.publisher, "pack", "1.2.3", str(out), cwd=self.repository / "packages/app")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual([file.name for file in out.iterdir()], ["me-app-1.2.3.tgz"])
        with tarfile.open(out / "me-app-1.2.3.tgz") as tar:
            manifest = json.loads(tar.extractfile("package/package.json").read())
        self.assertEqual(manifest["dependencies"], {"@me/core": "1.2.3"})


class MonorepoCommands(DevTest):
    # @mara verifies REQ-NPM-PROJECTS
    def test_init_covers_root_and_projects_at_root_and_only_project_inside(self):
        repo = InitRepository(
            self.dir.name,
            settings='format = 1\n[extension.npm]\nworkflow = "release.yml"\nenvironment = "release"\n[[extension.npm.package]]\nname = "@me/root"\n',
        )
        (repo.path / "packages/a").mkdir(parents=True)
        (repo.path / "packages/b").mkdir(parents=True)
        (repo.path / "packages/a/dev.toml").write_text('format = 1\n[[extension.npm.package]]\nname = "@me/a"\nplatforms = ["linux-x64"]\n')
        (repo.path / "packages/b/dev.toml").write_text('format = 1\n[[extension.npm.package]]\nname = "@me/b"\n')

        at_root = subprocess.run([os.environ["DEV_NPM"], "init", "--dry-run"], cwd=repo.path, env=repo.environment, capture_output=True, text=True, timeout=30)
        self.assertEqual(at_root.returncode, 0, at_root.stderr)
        for name in ("@me/root", "@me/a-linux-x64", "@me/a", "@me/b"):
            self.assertIn(name, at_root.stdout)

        in_a = subprocess.run([os.environ["DEV_NPM"], "init", "--dry-run"], cwd=repo.path / "packages/a", env=repo.environment, capture_output=True, text=True, timeout=30)
        self.assertEqual(in_a.returncode, 0, in_a.stderr)
        self.assertIn("release.yml in me/tool", in_a.stdout)
        self.assertIn("@me/a-linux-x64", in_a.stdout)
        self.assertIn("@me/a", in_a.stdout)
        self.assertNotIn("@me/root", in_a.stdout)
        self.assertNotIn("@me/b", in_a.stdout)

    # @mara verifies REQ-NPM-PROJECTS
    def test_check_and_verify_cover_root_and_projects_at_root_and_only_project_inside(self):
        folder = pathlib.Path(tempfile.mkdtemp(dir=self.dir.name))
        registry = Registry()
        self.addCleanup(registry.close)
        for name in ("bin", "temporary", "repository"):
            (folder / name).mkdir(parents=True)
        npm = shutil.which("npm")
        wrapper = folder / "bin/npm"
        wrapper.write_text(CLIENT.format(python=sys.executable, program=npm, url=registry.url))
        wrapper.chmod(0o755)
        env = {
            **{name: value for name, value in os.environ.items() if not name.lower().startswith(("npm_", "pnpm_", "git_"))},
            "PATH": f"{folder / 'bin'}:{os.environ['PATH']}",
            "TMPDIR": str(folder / "temporary"),
        }
        repo = folder / "repository"
        git("init", "-q", cwd=repo)
        (repo / "dev.toml").write_text('format = 1\n[extension.npm]\n[[extension.npm.package]]\nname = "@me/root"\n')
        (repo / "packages/a").mkdir(parents=True)
        (repo / "packages/b").mkdir(parents=True)
        (repo / "packages/a/dev.toml").write_text('format = 1\n[[extension.npm.package]]\nname = "@me/a"\n')
        (repo / "packages/b/dev.toml").write_text('format = 1\n[[extension.npm.package]]\nname = "@me/b"\n')
        registry.put("@me/root", "1.2.3", files={"index.js": "export default 1\n"})
        registry.put("@me/a", "1.2.3", files={"index.js": "export default 2\n"})

        # At root, check fails because @me/b from packages/b is missing on the registry.
        check_root = subprocess.run([os.environ["DEV_NPM"], "check"], cwd=repo, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(check_root.returncode, 1)
        self.assertIn("@me/b", check_root.stderr)

        # Inside packages/a, check and verify cover only @me/a and succeed even though @me/b is missing.
        check_a = subprocess.run([os.environ["DEV_NPM"], "check"], cwd=repo / "packages/a", env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(check_a.returncode, 0, check_a.stderr)
        verify_a = subprocess.run([os.environ["DEV_NPM"], "verify", "1.2.3"], cwd=repo / "packages/a", env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(verify_a.returncode, 0, verify_a.stderr)
        self.assertEqual(verify_a.stdout.splitlines(), ["ok @me/a@1.2.3: Node can import it"])

        # Once @me/b is published, check and verify at root cover @me/root, @me/a and @me/b.
        registry.put("@me/b", "1.2.3", files={"index.js": "export default 3\n"})
        check_all = subprocess.run([os.environ["DEV_NPM"], "check"], cwd=repo, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(check_all.returncode, 0, check_all.stderr)
        verify_all = subprocess.run([os.environ["DEV_NPM"], "verify", "1.2.3"], cwd=repo, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(verify_all.returncode, 0, verify_all.stderr)
        self.assertEqual(
            verify_all.stdout.splitlines(),
            [
                "ok @me/root@1.2.3: Node can import it",
                "ok @me/a@1.2.3: Node can import it",
                "ok @me/b@1.2.3: Node can import it",
            ],
        )

    # @mara verifies REQ-NPM-PROJECTS
    def test_publish_from_project_uses_root_client(self):
        folder = pathlib.Path(tempfile.mkdtemp(dir=self.dir.name))
        repo = folder / "repository"
        repo.mkdir()
        git("init", "-q", cwd=repo)
        (repo / "dev.toml").write_text('format = 1\n[extension.npm]\nclient = "pnpm"\n')
        (repo / "packages/a").mkdir(parents=True)
        (repo / "packages/a/dev.toml").write_text('format = 1\n[[extension.npm.package]]\nname = "@me/a"\n')
        # Put a fake pnpm that prints an old version so we prove publish inside packages/a picked client = "pnpm" from root.
        (folder / "bin").mkdir()
        script(folder / "bin/pnpm", "#!/bin/sh\necho 11.0.0\n")
        for name in ("git", "tar", "gzip"):
            (folder / "bin" / name).symlink_to(shutil.which(name))
        tarballs = folder / "tarballs"
        tarballs.mkdir()
        with tarfile.open(tarballs / "me-a-1.2.3.tgz", "w:gz") as tar:
            data = json.dumps({"name": "@me/a", "version": "1.2.3"}).encode()
            info = tarfile.TarInfo("package/package.json")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        env = {**{k: v for k, v in os.environ.items() if not k.lower().startswith(("npm_", "pnpm_", "git_"))}, "PATH": str(folder / "bin")}
        ran = subprocess.run([os.environ["DEV_NPM"], "publish", "1.2.3", str(tarballs), "--dry-run"], cwd=repo / "packages/a", env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(ran.returncode, 1)
        self.assertIn("pnpm 11.0.0 is too old", ran.stderr)

    # @mara verifies REQ-NPM-PROJECTS
    # @mara verifies REQ-NPM-PACK-CHECKS
    def test_killed_pack_leftover_scratch_dev_toml_does_not_break_discovery(self):
        folder = pathlib.Path(tempfile.mkdtemp(dir=self.dir.name))
        repo = folder / "repository"
        repo.mkdir()
        git("init", "-q", cwd=repo)
        dev_toml = 'format = 1\n[extension.npm]\nlicense = "MIT"\n[[extension.npm.package]]\nname = "@me/lib"\nfrom = "."\n'
        (repo / "dev.toml").write_text(dev_toml)
        (repo / "package.json").write_text(json.dumps({"name": "@me/lib", "version": "0.0.0", "main": "index.js"}))
        (repo / "index.js").write_text("export default 1\n")
        (repo / "LICENSE-MIT").write_text("MIT")
        (repo / "README.md").write_text("lib")
        # Simulate a SIGKILLed pack leaving a staged copy of dev.toml inside dist/.dev-npm.blood-tmp-*/0/.
        scratch = repo / "dist/.dev-npm.blood-tmp-deadbeef/0"
        scratch.mkdir(parents=True)
        (scratch / "dev.toml").write_text(dev_toml)

        env = {k: v for k, v in os.environ.items() if not k.lower().startswith(("npm_", "pnpm_", "git_"))}
        ran = subprocess.run([os.environ["DEV_NPM"], "pack", "1.2.3", "dist/npm"], cwd=repo, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertTrue((repo / "dist/npm/me-lib-1.2.3.tgz").exists())

    # @mara verifies REQ-NPM-PROJECTS
    # @mara verifies REQ-NPM-PUBLISH
    def test_sigterm_during_discovery_stops_before_more_git_calls(self):
        folder = pathlib.Path(tempfile.mkdtemp(dir=self.dir.name))
        repo = folder / "repository"
        repo.mkdir()
        git("init", "-q", cwd=repo)
        (repo / "dev.toml").write_text('format = 1\n[extension.npm]\n[[extension.npm.package]]\nname = "@me/tool"\n')
        fake_bin = folder / "bin"
        fake_bin.mkdir()
        calls = folder / "calls"
        held = folder / "held"
        script(
            fake_bin / "git",
            f"""#!{sys.executable} -IS
import pathlib, sys, time
calls = pathlib.Path({str(calls)!r})
with open(calls, "a") as f:
    print(" ".join(sys.argv[1:]), file=f, flush=True)
if "rev-parse" in sys.argv and "--is-inside-work-tree" in sys.argv:
    pathlib.Path({str(held)!r}).touch()
    time.sleep(1.5)
    print("true")
elif "rev-parse" in sys.argv and "--show-toplevel" in sys.argv:
    print({str(repo.resolve())!r})
""",
        )
        for name in ("tar", "gzip", "npm"):
            src = shutil.which(name)
            if src:
                (fake_bin / name).symlink_to(src)
        env = {**{k: v for k, v in os.environ.items() if not k.lower().startswith(("npm_", "pnpm_", "git_"))}, "PATH": str(fake_bin)}
        proc = subprocess.Popen([os.environ["DEV_NPM"], "check"], cwd=repo, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        def cleanup_pg():
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        self.addCleanup(cleanup_pg)
        deadline = time.monotonic() + 10
        while not held.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(held.exists(), "fake git was not reached")
        started = time.monotonic()
        proc.send_signal(signal.SIGTERM)
        code = proc.wait(timeout=5)
        elapsed = time.monotonic() - started
        self.assertNotEqual(code, 0)
        self.assertLess(elapsed, 1.0, f"SIGTERM waited for slow git ({elapsed:.2f}s)")
        # Give any stray child a moment to settle, then verify no second git call started.
        logged = calls.read_text().splitlines()
        self.assertEqual(len(logged), 1, f"more git calls started after SIGTERM: {logged}")

    # @mara verifies REQ-NPM-PROJECTS
    # @mara verifies REQ-NPM-PUBLISH
    def test_single_root_dev_toml_works_without_git_executable(self):
        folder = pathlib.Path(tempfile.mkdtemp(dir=self.dir.name))
        repo = folder / "repository"
        repo.mkdir()
        git("init", "-q", cwd=repo)
        (repo / "dev.toml").write_text('format = 1\n[extension.npm]\nlicense = "MIT"\n[[extension.npm.package]]\nname = "@me/lib"\nfrom = "."\n')
        (repo / "package.json").write_text(json.dumps({"name": "@me/lib", "version": "0.0.0", "main": "index.js", "files": ["index.js"]}))
        (repo / "index.js").write_text("export default 1\n")
        (repo / "LICENSE-MIT").write_text("MIT")
        (repo / "README.md").write_text("lib")

        # Minimal container PATH: tar, gzip, npm and node, but NO git.
        minimal = folder / "bin"
        minimal.mkdir()
        for name in ("tar", "gzip", "npm", "node", "sh"):
            src = shutil.which(name)
            if src:
                (minimal / name).symlink_to(src)
        env = {**{k: v for k, v in os.environ.items() if not k.lower().startswith(("npm_", "pnpm_", "git_"))}, "PATH": str(minimal)}

        # Single root dev.toml: pack succeeds without git.
        pack = subprocess.run([os.environ["DEV_NPM"], "pack", "1.2.3", "out/npm"], cwd=repo, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(pack.returncode, 0, pack.stderr)
        self.assertTrue((repo / "out/npm/me-lib-1.2.3.tgz").exists())

        # Single root dev.toml: publish --dry-run succeeds without git (against a local fake registry).
        registry = Registry()
        self.addCleanup(registry.close)
        (minimal / "npm").unlink()
        wrapper = minimal / "npm"
        wrapper.write_text(CLIENT.format(python=sys.executable, program=shutil.which("npm"), url=registry.url))
        wrapper.chmod(0o755)
        pub = subprocess.run([os.environ["DEV_NPM"], "publish", "1.2.3", "out/npm", "--dry-run"], cwd=repo, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(pub.returncode, 0, pub.stderr)

        # With a nested project dev.toml and NO git, pack refuses rather than silently skipping the project,
        # while publish still works using the root dev.toml.
        (repo / "packages/sub").mkdir(parents=True)
        (repo / "packages/sub/dev.toml").write_text('format = 1\n[[extension.npm.package]]\nname = "@me/sub"\n')
        pack_mono = subprocess.run([os.environ["DEV_NPM"], "pack", "1.2.3", "out/npm2"], cwd=repo, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(pack_mono.returncode, 1)
        self.assertIn("git", pack_mono.stderr)
        pub_mono = subprocess.run([os.environ["DEV_NPM"], "publish", "1.2.3", str(repo / "out/npm"), "--dry-run"], cwd=repo / "packages/sub", env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(pub_mono.returncode, 0, pub_mono.stderr)

    # @mara verifies REQ-NPM-PROJECTS
    # @mara verifies REQ-PROJECT-FOUND
    def test_gitignored_dev_toml_is_ignored_by_publish_and_named_check(self):
        folder = pathlib.Path(tempfile.mkdtemp(dir=self.dir.name))
        registry = Registry()
        self.addCleanup(registry.close)
        registry.put("@me/lib", "1.2.3", files={"index.js": "export default 1\n"})
        bin_dir = folder / "bin"
        bin_dir.mkdir()
        wrapper = bin_dir / "npm"
        wrapper.write_text(CLIENT.format(python=sys.executable, program=shutil.which("npm"), url=registry.url))
        wrapper.chmod(0o755)
        env = {
            **{k: v for k, v in os.environ.items() if not k.lower().startswith(("npm_", "pnpm_", "git_"))},
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
        }

        repo = folder / "repository"
        repo.mkdir()
        git("init", "-q", cwd=repo)
        dev_toml = 'format = 1\n[extension.npm]\nlicense = "MIT"\n[[extension.npm.package]]\nname = "@me/lib"\n'
        (repo / ".gitignore").write_text("dist/\n")
        (repo / "dev.toml").write_text(dev_toml)
        # Copy root dev.toml (with root-only license) into gitignored dist/ and run publish and named check from dist/.
        (repo / "dist/npm").mkdir(parents=True)
        (repo / "dist/dev.toml").write_text(dev_toml)
        with tarfile.open(repo / "dist/npm/me-lib-1.2.4.tgz", "w:gz") as tar:
            data = json.dumps({"name": "@me/lib", "version": "1.2.4"}).encode()
            info = tarfile.TarInfo("package/package.json")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))

        pub = subprocess.run([os.environ["DEV_NPM"], "publish", "1.2.4", "npm", "--dry-run"], cwd=repo / "dist", env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(pub.returncode, 0, pub.stderr)
        chk = subprocess.run([os.environ["DEV_NPM"], "check", "@me/lib"], cwd=repo / "dist", env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(chk.returncode, 0, chk.stderr)
        ver = subprocess.run([os.environ["DEV_NPM"], "verify", "1.2.3", "@me/lib"], cwd=repo / "dist", env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(ver.returncode, 0, ver.stderr)

        # Also works without git on PATH, and publish at root ignores unrelated top-level keys such as a non-list exclude.
        for name in ("tar", "gzip", "node", "sh"):
            src = shutil.which(name)
            if src:
                (bin_dir / name).symlink_to(src)
        no_git_env = {**env, "PATH": str(bin_dir)}
        pub_no_git = subprocess.run([os.environ["DEV_NPM"], "publish", "1.2.4", "npm", "--dry-run"], cwd=repo / "dist", env=no_git_env, capture_output=True, text=True, timeout=60)
        self.assertEqual(pub_no_git.returncode, 0, pub_no_git.stderr)
        (repo / "dev.toml").write_text('format = 1\nexclude = "fixtures/**"\n[extension.npm]\nlicense = "MIT"\n[[extension.npm.package]]\nname = "@me/lib"\n')
        pub_root = subprocess.run([os.environ["DEV_NPM"], "publish", "1.2.4", "dist/npm", "--dry-run"], cwd=repo, env=no_git_env, capture_output=True, text=True, timeout=60)
        self.assertEqual(pub_root.returncode, 0, pub_root.stderr)

    # @mara verifies REQ-NPM-PROJECTS
    # @mara verifies REQ-NPM-PACK
    def test_dev_project_scopes_pack_to_single_dev_toml_and_defaults_from_dev_version(self):
        folder = pathlib.Path(tempfile.mkdtemp(dir=self.dir.name))
        repo = folder / "repository"
        repo.mkdir()
        git("init", "-q", cwd=repo)
        (repo / ".gitignore").write_text("dist/\n")
        (repo / "LICENSE-MIT").write_text("MIT")
        (repo / "README.md").write_text("root")
        (repo / "dev.toml").write_text('format = 1\n[extension.npm]\nlicense = "MIT"\n[[extension.npm.package]]\nname = "@me/root"\nfrom = "."\n')
        (repo / "package.json").write_text(json.dumps({"name": "@me/root", "version": "0.0.0", "main": "index.js", "files": ["index.js"]}))
        (repo / "index.js").write_text("export default 0\n")
        for proj, pkg in (("packages/a", "@me/a"), ("packages/b", "@me/b")):
            pdir = repo / proj
            pdir.mkdir(parents=True)
            (pdir / "dev.toml").write_text(f'format = 1\n[[extension.npm.package]]\nname = "{pkg}"\nfrom = "."\n')
            (pdir / "package.json").write_text(json.dumps({"name": pkg, "version": "0.0.0", "main": "index.js", "files": ["index.js"]}))
            (pdir / "index.js").write_text("export default 1\n")
            (pdir / "README.md").write_text(pkg)

        base_env = {k: v for k, v in os.environ.items() if not k.lower().startswith(("npm_", "pnpm_", "git_"))}

        # DEV_PROJECT="" at root packs ONLY the root package into <root>/dist/npm, using DEV_VERSION.
        root_pack = subprocess.run(
            [os.environ["DEV_NPM"], "pack"],
            cwd=repo,
            env={**base_env, "DEV_VERSION": "1.2.3", "DEV_PROJECT": ""},
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(root_pack.returncode, 0, root_pack.stderr)
        self.assertEqual([f.name for f in (repo / "dist/npm").iterdir()], ["me-root-1.2.3.tgz"])

        # DEV_PROJECT="packages/a" in packages/a packs ONLY @me/a into packages/a/dist/npm.
        a_pack = subprocess.run(
            [os.environ["DEV_NPM"], "pack"],
            cwd=repo / "packages/a",
            env={**base_env, "DEV_VERSION": "1.2.3", "DEV_PROJECT": "packages/a"},
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(a_pack.returncode, 0, a_pack.stderr)
        self.assertEqual([f.name for f in (repo / "packages/a/dist/npm").iterdir()], ["me-a-1.2.3.tgz"])

        # DEV_PROJECT="packages/b" in packages/b packs ONLY @me/b into packages/b/dist/npm.
        b_pack = subprocess.run(
            [os.environ["DEV_NPM"], "pack"],
            cwd=repo / "packages/b",
            env={**base_env, "DEV_VERSION": "1.2.3", "DEV_PROJECT": "packages/b"},
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(b_pack.returncode, 0, b_pack.stderr)
        self.assertEqual([f.name for f in (repo / "packages/b/dist/npm").iterdir()], ["me-b-1.2.3.tgz"])

        # Direct CLI without DEV_PROJECT at root still packs all three packages (REQ-NPM-PROJECTS).
        all_pack = subprocess.run(
            [os.environ["DEV_NPM"], "pack", "1.2.3", "out-all"],
            cwd=repo,
            env=base_env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(all_pack.returncode, 0, all_pack.stderr)
        self.assertEqual(
            sorted(f.name for f in (repo / "out-all").iterdir()),
            ["me-a-1.2.3.tgz", "me-b-1.2.3.tgz", "me-root-1.2.3.tgz"],
        )

        # Unknown DEV_PROJECT is refused.
        bad = subprocess.run(
            [os.environ["DEV_NPM"], "pack"],
            cwd=repo,
            env={**base_env, "DEV_VERSION": "1.2.3", "DEV_PROJECT": "packages/nope"},
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(bad.returncode, 2)
        self.assertIn("packages/nope", bad.stderr)

        # End-to-end through `dev pack` (without manually setting DEV_PROJECT): `dev` sets DEV_PROJECT
        # automatically so root and each project pack only their own packages into their own dist/npm.
        for path in (repo / "dist", repo / "packages/a/dist", repo / "packages/b/dist", repo / "out-all"):
            shutil.rmtree(path, ignore_errors=True)
        (repo / "dev.toml").write_text(
            'format = 1\n[extension.npm]\nlicense = "MIT"\n[[extension.npm.package]]\nname = "@me/root"\nfrom = "."\n\n[task.pack]\nextension = "npm"\n'
        )
        for proj, pkg in (("packages/a", "@me/a"), ("packages/b", "@me/b")):
            (repo / proj / "dev.toml").write_text(
                f'format = 1\n[[extension.npm.package]]\nname = "{pkg}"\nfrom = "."\n\n[task.pack]\nextension = "npm"\n'
            )
        ext_env = {
            **{k: v for k, v in base_env.items() if k != "DEV_PROJECT"},
            "DEV_VERSION": "1.2.3",
            "PATH": f"{os.path.dirname(os.environ['DEV_NPM'])}:{base_env['PATH']}",
        }
        # Running only the root extension task packs ONLY @me/root.
        root_only = self.call("pack", "--root", cwd=repo, env=ext_env)
        self.assertEqual(root_only.returncode, 0, root_only.stderr)
        self.assertEqual([f.name for f in (repo / "dist/npm").iterdir()], ["me-root-1.2.3.tgz"])
        self.assertFalse((repo / "packages/a/dist").exists())
        self.assertFalse((repo / "packages/b/dist").exists())

        # Running `dev pack` across the whole repo packs each file's own package separately with no overlap.
        shutil.rmtree(repo / "dist")
        all_tasks = self.call("pack", cwd=repo, env=ext_env)
        self.assertEqual(all_tasks.returncode, 0, all_tasks.stderr)
        self.assertEqual([f.name for f in (repo / "dist/npm").iterdir()], ["me-root-1.2.3.tgz"])
        self.assertEqual([f.name for f in (repo / "packages/a/dist/npm").iterdir()], ["me-a-1.2.3.tgz"])
        self.assertEqual([f.name for f in (repo / "packages/b/dist/npm").iterdir()], ["me-b-1.2.3.tgz"])
