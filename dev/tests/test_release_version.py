"""Checks `version` in `[release]` across file lines, file lists, dev-npm and dev-cargo."""
import json
import os
import pathlib
import subprocess

from support import DevTest, commit, git


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


class ReleaseVersionSourcesTest(DevTest):
    def ext_env(self):
        env = os.environ.copy()
        dirs = [
            os.path.dirname(os.environ["DEV_NPM"]),
            os.path.dirname(os.environ["DEV_CARGO"]),
        ]
        env["PATH"] = os.pathsep.join([*dirs, env["PATH"]])
        return env

    def init_repo(self, name):
        root = pathlib.Path(self.dir.name, name)
        root.mkdir()
        git("init", "-q", cwd=root)
        return root

    # @mara verifies REQ-RELEASE-VERSION
    # @mara verifies REQ-RELEASE-SECTION
    # @mara verifies REQ-RELEASE-DRY-RUN
    def test_file_list_reads_plans_dry_runs_and_applies_atomically(self):
        # Modeled on a two-file Blood package (package.blood + command.blood).
        root = self.init_repo("two-files")
        pkg = 'Package {\n    name: "sample"\n    version: "0.1.0"\n}\n'
        cmd = '/// Version constant.\npub const VERSION: str = "0.1.0"\r\n'
        write(root / "src/package.blood", pkg)
        write(root / "src/command.blood", cmd)
        write(
            root / "dev.toml",
            """format = 1

[release]
tag = "v{version}"
version = [
  { file = "src/package.blood", line = 'version: "{version}"' },
  { file = "src/command.blood", line = 'VERSION: str = "{version}"' },
]
""",
        )
        commit("feat: initial", cwd=root)
        git("tag", "v0.1.0", cwd=root)
        git("commit", "-q", "--allow-empty", "-m", "feat: next", cwd=root)

        plan_json = self.call("release", "plan", "--json", cwd=root)
        self.assertEqual((plan_json.returncode, plan_json.stderr), (0, ""))
        data = json.loads(plan_json.stdout)
        self.assertEqual((data["current"], data["next"]), ("0.1.0", "0.1.1"))
        self.assertEqual(
            data["write_files"],
            [
                {"file": "src/package.blood", "from": "0.1.0", "to": "0.1.1"},
                {"file": "src/command.blood", "from": "0.1.0", "to": "0.1.1"},
            ],
        )

        plan_text = self.call("release", "plan", cwd=root)
        self.assertEqual((plan_text.returncode, plan_text.stderr), (0, ""))
        self.assertIn("write src/package.blood: 0.1.0 -> 0.1.1", plan_text.stdout)
        self.assertIn("write src/command.blood: 0.1.0 -> 0.1.1", plan_text.stdout)
        self.assertNotIn("has no set_version", plan_text.stdout)

        dry = self.call("release", "apply", "--dry-run", cwd=root)
        self.assertEqual((dry.returncode, dry.stderr), (0, ""))
        self.assertIn("write src/package.blood: 0.1.0 -> 0.1.1", dry.stdout)
        self.assertIn("write src/command.blood: 0.1.0 -> 0.1.1", dry.stdout)
        # Dry run changed nothing on disk.
        self.assertEqual((root / "src/package.blood").read_text(), pkg)
        self.assertEqual((root / "src/command.blood").read_bytes(), cmd.encode())

        # Apply updates both files preserving formatting and CRLF.
        applied = self.call("release", "apply", cwd=root)
        self.assertEqual((applied.returncode, applied.stdout, applied.stderr), (0, "wrote version 0.1.1\n", ""))
        self.assertEqual((root / "src/package.blood").read_text(), pkg.replace("0.1.0", "0.1.1"))
        self.assertEqual((root / "src/command.blood").read_bytes(), cmd.replace("0.1.0", "0.1.1").encode())

        # Running apply a second time is idempotent.
        again = self.call("release", "apply", cwd=root)
        self.assertEqual((again.returncode, again.stdout, again.stderr), (0, "wrote version 0.1.1\n", ""))

    # @mara verifies REQ-RELEASE-VERSION
    def test_file_list_refuses_disagreement_and_multiple_matches(self):
        root = self.init_repo("disagree")
        write(root / "a.txt", 'VERSION = "0.1.0"\n')
        write(root / "b.txt", 'VERSION = "0.2.0"\n')
        write(
            root / "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = [
  { file = "a.txt", line = 'VERSION = "{version}"' },
  { file = "b.txt", line = 'VERSION = "{version}"' },
]
""",
        )
        commit("initial", cwd=root)
        res = self.call("release", "plan", cwd=root)
        self.assertEqual(res.returncode, 2)
        self.assertIn("disagree", res.stderr)
        self.assertIn("0.1.0", res.stderr)
        self.assertIn("0.2.0", res.stderr)

        # Duplicate match inside one file is refused.
        write(root / "a.txt", 'VERSION = "0.1.0"\nVERSION = "0.1.0"\n')
        write(root / "b.txt", 'VERSION = "0.1.0"\n')
        res2 = self.call("release", "plan", cwd=root)
        self.assertEqual(res2.returncode, 2)
        self.assertIn("found 2 versions", res2.stderr)

        # Two distinct lines in the same file work together.
        write(root / "a.txt", 'A = "0.1.0"\nB = "0.1.0"\n')
        write(
            root / "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = [
  { file = "a.txt", line = 'A = "{version}"' },
  { file = "a.txt", line = 'B = "{version}"' },
]
""",
        )
        commit("two lines", cwd=root)
        git("tag", "v0.1.0", cwd=root)
        git("commit", "-q", "--allow-empty", "-m", "fix: bump", cwd=root)
        ok = self.call("release", "apply", cwd=root)
        self.assertEqual((ok.returncode, ok.stderr), (0, ""))
        self.assertEqual((root / "a.txt").read_text(), 'A = "0.1.1"\nB = "0.1.1"\n')

    # @mara verifies REQ-RELEASE-VERSION
    def test_file_version_refuses_symlink_outside_repo(self):
        outside = pathlib.Path(self.dir.name, "outside-secret.txt")
        outside.write_text('VERSION = "0.1.0"\n')
        root = self.init_repo("symlink-escape")
        os.symlink(outside, root / "escape.txt")
        write(
            root / "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = { file = "escape.txt", line = 'VERSION = "{version}"' }
""",
        )
        commit("symlink", cwd=root)
        res = self.call("release", "plan", cwd=root)
        self.assertEqual(res.returncode, 2)
        self.assertIn("outside the directory", res.stderr)

    # @mara verifies REQ-RELEASE-VERSION
    # @mara verifies REQ-NPM-VERSION
    def test_extension_npm_reads_and_applies_version(self):
        root = self.init_repo("ext-npm")
        write(root / "package.json", '{\n  "name": "demo-ext",\n  "version": "0.1.0"\n}\n')
        subprocess.run(
            ["npm", "install", "--package-lock-only", "--ignore-scripts", "--offline"],
            cwd=root,
            check=True,
            capture_output=True,
        )
        write(
            root / "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = { extension = "npm" }
""",
        )
        commit("initial", cwd=root)
        git("tag", "v0.1.0", cwd=root)
        git("commit", "-q", "--allow-empty", "-m", "feat!: break", cwd=root)

        env = self.ext_env()
        plan = self.call("release", "plan", "--json", cwd=root, env=env)
        self.assertEqual((plan.returncode, plan.stderr), (0, ""))
        data = json.loads(plan.stdout)
        self.assertEqual((data["current"], data["next"]), ("0.1.0", "0.2.0"))
        self.assertEqual(data["apply"][0]["run"], [["dev-npm", "version", "0.2.0"]])
        self.assertEqual(data["apply"][1]["run"], [["dev-npm", "version"]])

        applied = self.call("release", "apply", cwd=root, env=env)
        self.assertEqual((applied.returncode, applied.stdout, applied.stderr), (0, "wrote version 0.2.0\n", ""))
        self.assertEqual(json.loads((root / "package.json").read_text())["version"], "0.2.0")
        self.assertEqual(json.loads((root / "package-lock.json").read_text())["version"], "0.2.0")

    # @mara verifies REQ-RELEASE-VERSION
    # @mara verifies REQ-CARGO-VERSION
    def test_extension_cargo_and_mixed_file_source(self):
        root = self.init_repo("ext-cargo")
        write(
            root / "Cargo.toml",
            '[package]\nname = "demo-crate"\nversion = "0.1.0"\nedition = "2021"\n',
        )
        write(root / "src/lib.rs", "pub fn f() -> u32 { 1 }\n")
        write(root / "VERSION", "0.1.0\n")
        subprocess.run(["cargo", "generate-lockfile", "--offline"], cwd=root, check=True, capture_output=True)
        write(
            root / "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = [
  { extension = "cargo" },
  { file = "VERSION", line = "{version}" },
]
""",
        )
        commit("initial", cwd=root)
        git("tag", "v0.1.0", cwd=root)
        git("commit", "-q", "--allow-empty", "-m", "fix: patch", cwd=root)

        env = self.ext_env()
        applied = self.call("release", "apply", cwd=root, env=env)
        self.assertEqual((applied.returncode, applied.stdout, applied.stderr), (0, "wrote version 0.1.1\n", ""))
        self.assertIn('version = "0.1.1"', (root / "Cargo.toml").read_text())
        self.assertEqual((root / "VERSION").read_text(), "0.1.1\n")
        check = subprocess.run(["cargo", "check", "--locked", "--offline"], cwd=root, capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stderr)

    # @mara verifies REQ-RELEASE-VERSION
    # @mara verifies REQ-RELEASE-DRY-RUN
    def test_rollback_on_later_extension_failure_dry_run_ambiguity_and_interleaved_error(self):
        # 1. Cargo + npm where npm has a malformed lockfile: apply fails AND rolls Cargo back to 0.1.0.
        root = self.init_repo("ext-rollback")
        write(root / "Cargo.toml", '[package]\nname = "demo-rb"\nversion = "0.1.0"\nedition = "2021"\n')
        write(root / "src/lib.rs", "pub fn f() {}\n")
        write(root / "package.json", '{"name": "demo-rb", "version": "0.1.0"}\n')
        write(root / "package-lock.json", "{corrupt")
        write(
            root / "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = [
  { extension = "cargo" },
  { extension = "npm" },
]
""",
        )
        commit("initial", cwd=root)
        git("tag", "v0.1.0", cwd=root)
        git("commit", "-q", "--allow-empty", "-m", "fix: bump", cwd=root)

        env = self.ext_env()
        failed = self.call("release", "apply", cwd=root, env=env)
        self.assertEqual(failed.returncode, 1)
        # Cargo.toml was rolled back to 0.1.0 so the repository stays consistent.
        self.assertIn('version = "0.1.0"', (root / "Cargo.toml").read_text())
        plan_after = self.call("release", "plan", "--json", cwd=root, env=env)
        self.assertEqual((plan_after.returncode, plan_after.stderr), (0, ""))
        self.assertEqual(json.loads(plan_after.stdout)["current"], "0.1.0")

        # 2. Dry-run and plan refuse deterministically ambiguous file replacement.
        ambig = self.init_repo("ambig-dry-run")
        write(ambig / "VERSION", "VERSION=1.0.0-linux\n")
        write(
            ambig / "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = { file = "VERSION", line = "VERSION={version}-linux" }
""",
        )
        commit("initial", cwd=ambig)
        git("tag", "v1.0.0", cwd=ambig)
        git("commit", "-q", "--allow-empty", "-m", "fix: next", cwd=ambig)
        dry = self.call("release", "apply", "--dry-run", "--version", "1.0.1-linux.1", cwd=ambig)
        self.assertEqual(dry.returncode, 2)
        self.assertIn("found 2 versions", dry.stderr)

        # 3. Interleaved file rules (A, B, A) report A (not B) when A's second line disagrees.
        inter = self.init_repo("interleaved")
        write(inter / "A", 'PRIMARY = "1.0.0"\nSECONDARY = "2.0.0"\n')
        write(inter / "B", 'VER = "1.0.0"\n')
        write(
            inter / "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = [
  { file = "A", line = 'PRIMARY = "{version}"' },
  { file = "B", line = 'VER = "{version}"' },
  { file = "A", line = 'SECONDARY = "{version}"' },
]
""",
        )
        commit("initial", cwd=inter)
        dis = self.call("release", "plan", cwd=inter)
        self.assertEqual(dis.returncode, 2)
        self.assertIn("A has 1.0.0, A has 2.0.0", dis.stderr)

    # @mara verifies REQ-RELEASE-VERSION
    # @mara verifies REQ-SIGNALS
    def test_verification_failure_rolls_back_files_and_sigterm_starts_no_rollback_extension(self):
        # 1. Mixed file + extension whose read-back strips prerelease: verification fails and rolls back BOTH.
        root = self.init_repo("verify-rollback")
        bin_dir = root / "bin"
        bin_dir.mkdir()
        ext = bin_dir / "dev-lossy"
        ext.write_text(
            "#!/bin/sh\n"
            "set -eu\n"
            'if [ $# -eq 1 ] && [ "$1" = "version" ]; then cat ext-ver; exit 0; fi\n'
            'if [ $# -eq 2 ] && [ "$1" = "version" ]; then printf "%s\\n" "${2%%-*}" > ext-ver; exit 0; fi\n'
            "exit 2\n"
        )
        ext.chmod(0o755)
        write(root / "ext-ver", "1.0.0\n")
        write(root / "VERSION", "1.0.0\n")
        write(
            root / "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = [
  { extension = "lossy" },
  { file = "VERSION", line = "{version}" },
]
""",
        )
        commit("initial", cwd=root)
        git("tag", "v1.0.0", cwd=root)
        git("commit", "-q", "--allow-empty", "-m", "fix: next", cwd=root)
        env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
        res = self.call("release", "apply", "--version", "1.0.1-rc.1", cwd=root, env=env)
        self.assertEqual(res.returncode, 2)
        self.assertIn("disagree", res.stderr)
        # Both VERSION and ext-ver are back at 1.0.0.
        self.assertEqual((root / "VERSION").read_text(), "1.0.0\n")
        self.assertEqual((root / "ext-ver").read_text(), "1.0.0\n")

        # 1b. Verification reader exiting nonzero also rolls back BOTH extension and file.
        ext.write_text(
            "#!/bin/sh\n"
            "set -eu\n"
            'if [ $# -eq 1 ] && [ "$1" = "version" ]; then v=$(cat ext-ver); if [ "$v" != "1.0.0" ]; then exit 7; fi; printf "%s\\n" "$v"; exit 0; fi\n'
            'if [ $# -eq 2 ] && [ "$1" = "version" ]; then printf "%s\\n" "$2" > ext-ver; exit 0; fi\n'
            "exit 2\n"
        )
        ext.chmod(0o755)
        res_exit = self.call("release", "apply", "--version", "1.0.1", cwd=root, env=env)
        self.assertEqual(res_exit.returncode, 7)
        self.assertEqual((root / "VERSION").read_text(), "1.0.0\n")
        self.assertEqual((root / "ext-ver").read_text(), "1.0.0\n")

        # Preview order for mixed sources shows set_version -> write file -> read_version.
        dry = self.call("release", "apply", "--dry-run", "--version", "1.0.1", cwd=root, env=env)
        self.assertEqual((dry.returncode, dry.stderr), (0, ""))
        self.assertLess(dry.stdout.index("set_version"), dry.stdout.index("write VERSION: 1.0.0 -> 1.0.1"))
        self.assertLess(dry.stdout.index("write VERSION: 1.0.0 -> 1.0.1"), dry.stdout.index("read_version"))

        # 2. SIGTERM during second extension must NOT spawn the first extension for rollback,
        # and must warn that the first extension was already updated.
        sig_repo = self.init_repo("sig-no-rollback")
        sig_bin = sig_repo / "bin"
        sig_bin.mkdir()
        log_file = sig_repo / "ext.log"
        ext1 = sig_bin / "dev-first"
        ext1.write_text(
            "#!/bin/sh\n"
            f'echo "first:$*" >> "{log_file}"\n'
            'if [ $# -eq 1 ]; then echo 1.0.0; fi\n'
        )
        ext1.chmod(0o755)
        ext2 = sig_bin / "dev-second"
        ext2.write_text(
            "#!/bin/sh\n"
            f'echo "second:$*" >> "{log_file}"\n'
            'if [ $# -eq 1 ]; then echo 1.0.0; exit 0; fi\n'
            'trap "exit 0" TERM\n'
            'echo ready >&2\n'
            'while :; do sleep 0.02; done\n'
        )
        ext2.chmod(0o755)
        write(
            sig_repo / "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = [
  { extension = "first" },
  { extension = "second" },
]
""",
        )
        commit("initial", cwd=sig_repo)
        git("tag", "v1.0.0", cwd=sig_repo)
        git("commit", "-q", "--allow-empty", "-m", "fix: next", cwd=sig_repo)
        sig_env = {**os.environ, "PATH": f"{sig_bin}:{os.environ['PATH']}"}
        proc = subprocess.Popen(
            [self.dev, "release", "apply"],
            cwd=sig_repo,
            env=sig_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(proc.stderr.readline(), "ready\n")
        proc.terminate()
        out, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 128 + 15)
        self.assertEqual(out, "")
        self.assertIn("stopped by signal after updating extension first to 1.0.1 and while running extension second (files may have changed); check git diff", err)
        # dev-first ran once for read and once for 1.0.1, NEVER a third time after SIGTERM.
        self.assertEqual(
            log_file.read_text().splitlines(),
            ["first:version", "second:version", "first:version 1.0.1", "second:version 1.0.1"],
        )

    # @mara verifies REQ-RELEASE-VERSION
    # @mara verifies REQ-RELEASE-NEVER
    def test_file_version_handles_zero_and_refuses_overlapping_rules_and_publish_disagreement(self):
        root = self.init_repo("zero-and-overlap")
        write(root / "VERSION", "0.0.0\n")
        write(
            root / "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = { file = "VERSION", line = "{version}" }
""",
        )
        commit("initial", cwd=root)
        # 0.0.0 is never released in plan, apply and publish.
        for action in ("plan", "apply", "publish"):
            ran = self.call("release", action, cwd=root)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertIn("this repository is not released", ran.stdout + ran.stderr)

        # Overlapping rules on the same file are refused during plan before any write.
        write(root / "VERSION", 'VERSION = "0.1.0"\n')
        write(
            root / "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = [
  { file = "VERSION", line = 'VERSION = "{version}"' },
  { file = "VERSION", line = '= "{version}"' },
]
""",
        )
        res = self.call("release", "plan", cwd=root)
        self.assertEqual(res.returncode, 2)
        self.assertIn("match the same text", res.stderr)

        # Disagreement across version files also stops `dev release publish` before checking remote/gh.
        write(root / "A", "0.1.0\n")
        write(root / "B", "0.2.0\n")
        write(
            root / "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = [
  { file = "A", line = "{version}" },
  { file = "B", line = "{version}" },
]
""",
        )
        pub = self.call("release", "publish", cwd=root)
        self.assertEqual(pub.returncode, 2)
        self.assertIn("disagree", pub.stderr)
