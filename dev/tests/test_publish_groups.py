"""End-to-end checks for multi-release `dev release publish`: topological ordering, `latest = true`,
scoped notes, multi-owner assets, unselected-dependency guards, stale-tag isolation, and resumability
across stop points with two or more releases."""
import json
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import time

from support import DevTest, commit, git


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def make_exec(path, text):
    write(path, text)
    path.chmod(0o755)
    return path


class PublishGroupsTest(DevTest):
    def make_repo(self, name):
        base = pathlib.Path(os.path.realpath(tempfile.mkdtemp(dir=self.dir.name, prefix=f"{name}-")))
        root = base / "repo"
        bare = base / "o/r.git"
        tools = base / "tools"
        root.mkdir(parents=True)
        tools.mkdir(parents=True)
        fake = pathlib.Path(__file__).with_name("fake_remote.py").read_text()
        for prog in ("gh", "ssh"):
            make_exec(tools / prog, f"#!{sys.executable} -ES\n{fake}")
        git("init", "-q", cwd=root)
        env = {
            **{k: v for k, v in os.environ.items() if not k.lower().startswith(("npm_", "pnpm_", "git_"))},
            "PATH": f"{tools}:{os.environ['PATH']}",
            "GIT_SSH_COMMAND": "ssh",
            "FAKE_BASE": str(base),
            "GH_REPO": "other/repository",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_ASKPASS": "false",
            "SSH_ASKPASS": "false",
        }
        env.pop("GH_HOST", None)
        return base, root, bare, tools, env

    def finish_setup(self, root, bare, message="feat: first"):
        head = commit(message, cwd=root)
        git("clone", "-q", "--bare", str(root), str(bare))
        git("remote", "add", "origin", "git@github.com:o/r.git", cwd=root)
        return head

    def merge_commit(self, root, bare, message="fix: next", **files):
        for rel, text in files.items():
            write(root / rel, text)
        git("add", "-A", cwd=root)
        git("commit", "-q", "--allow-empty", "-m", message, cwd=root)
        git("push", "-q", str(bare), "HEAD:refs/heads/main", cwd=root)
        return git("rev-parse", "HEAD", cwd=root)

    def github(self, base):
        p = base / "github.json"
        return json.loads(p.read_text()) if p.exists() else {"releases": [], "last": 0, "latest": None, "shown": []}

    def public_release(self, base, tag):
        found = [r for r in self.github(base)["releases"] if r["tag_name"] == tag and not r["draft"]]
        self.assertLessEqual(len(found), 1)
        return found[0] if found else None

    def remote_tag(self, bare, tag):
        return git("for-each-ref", "--format=%(objectname)", f"refs/tags/{tag}", cwd=bare)

    def inject_fault(self, base, fault):
        (base / "fault.json").write_text(json.dumps(fault))

    # @mara verifies REQ-RELEASE-OWN-VERSION
    # @mara verifies REQ-RELEASE-DEFAULTS
    # @mara verifies REQ-RELEASE-LATEST
    # @mara verifies REQ-RELEASE-PUBLISH
    # @mara verifies REQ-RELEASE-PUBLISH-DRY-RUN
    # @mara verifies ADR-RELEASE-TAG-GROUPS
    # @mara verifies ADR-RELEASE-FOLDER-ONLY
    def test_multi_release_publish_latest_scoped_notes_multi_owner_assets_and_dry_run(self):
        base, root, bare, tools, env = self.make_repo("multi-latest")
        log = base / "pub.log"
        make_exec(
            tools / "dev-fakeext",
            f"#!/bin/sh\n"
            f'echo "ext:$*:$DEV_VERSION:$DEV_PROJECT" >> "{log}"\n',
        )
        write(root / ".gitignore", "dist/\na/dist/\nb/out/\nc/out/\n")
        write(
            root / "dev.toml",
            f"""format = 1

[release]
tag = "v{{version}}"
version = {{ file = "VERSION", line = "{{version}}" }}
publish = {{ task = "publish" }}

[task.publish]
run = "sh -c 'echo root:$DEV_VERSION >> {log}'"
""",
        )
        write(root / "VERSION", "1.0.0\n")
        write(
            root / "a/dev.toml",
            """format = 1

[release]
tag = "a-v{version}"
version = { file = "VERSION", line = "{version}" }

[task.publish]
extension = "fakeext"
""",
        )
        write(root / "a/VERSION", "2.0.0\n")
        # b and c share one tag and each declares assets relative to its own directory.
        write(
            root / "b/dev.toml",
            f"""format = 1

[release]
tag = "bc-v{{version}}"
version = {{ file = "VERSION", line = "{{version}}" }}
assets = ["out/b.txt"]

[task.publish]
run = "sh -c 'echo b:$DEV_VERSION >> {log}'"
""",
        )
        write(root / "b/VERSION", "3.0.0\n")
        write(
            root / "c/dev.toml",
            f"""format = 1

[release]
tag = "bc-v{{version}}"
version = {{ file = "VERSION", line = "{{version}}" }}
assets = ["out/c.txt"]

[task.publish]
run = "sh -c 'echo c:$DEV_VERSION >> {log}'"
""",
        )
        write(root / "c/VERSION", "3.0.0\n")
        self.finish_setup(root, bare, message="chore: init")
        self.merge_commit(root, bare, message="feat: root feature", **{"root.txt": "1\n"})
        self.merge_commit(root, bare, message="feat: a feature", **{"a/f.txt": "1\n"})
        head = self.merge_commit(root, bare, message="feat: bc feature", **{"b/f.txt": "1\n"})

        # Missing assets in b/c stop before any change.
        no_assets = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(no_assets.returncode, 2, no_assets.stdout + no_assets.stderr)
        self.assertIn("b/out/b.txt", no_assets.stderr)
        self.assertEqual(self.github(base)["releases"], [])

        # Duplicate asset basename across b and c in the same shared release is refused before any change.
        write(root / "b/out/same.txt", "b\n")
        write(root / "c/out/same.txt", "c\n")
        write(root / "b/out/b.txt", "b-body\n")
        write(root / "c/out/c.txt", "c-body\n")
        self.merge_commit(
            root,
            bare,
            message="chore: dup asset check",
            **{
                "b/dev.toml": f'format = 1\n[release]\ntag = "bc-v{{version}}"\nversion = {{ file = "VERSION", line = "{{version}}" }}\nassets = ["out/same.txt"]\n[task.publish]\nrun = "sh -c \'echo b:$DEV_VERSION >> {log}\'"\n',
                "c/dev.toml": f'format = 1\n[release]\ntag = "bc-v{{version}}"\nversion = {{ file = "VERSION", line = "{{version}}" }}\nassets = ["out/same.txt"]\n[task.publish]\nrun = "sh -c \'echo c:$DEV_VERSION >> {log}\'"\n',
            },
        )
        dup = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(dup.returncode, 2, dup.stdout + dup.stderr)
        self.assertIn("two files in assets have the same name", dup.stderr)
        self.assertEqual(self.github(base)["releases"], [])

        # Restore distinct asset names.
        head = self.merge_commit(
            root,
            bare,
            message="chore: restore distinct assets",
            **{
                "b/dev.toml": f'format = 1\n[release]\ntag = "bc-v{{version}}"\nversion = {{ file = "VERSION", line = "{{version}}" }}\nassets = ["out/b.txt"]\n[task.publish]\nrun = "sh -c \'echo b:$DEV_VERSION >> {log}\'"\n',
                "c/dev.toml": f'format = 1\n[release]\ntag = "bc-v{{version}}"\nversion = {{ file = "VERSION", line = "{{version}}" }}\nassets = ["out/c.txt"]\n[task.publish]\nrun = "sh -c \'echo c:$DEV_VERSION >> {log}\'"\n',
            },
        )

        # Dry-run shows every release, runs extension dry-run for `a`, and creates no tags or GH releases.
        dry = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertIn("release v{version} (root)", dry.stdout)
        self.assertIn("release a-v{version} (a)", dry.stdout)
        self.assertIn("release bc-v{version} (b, c)", dry.stdout)
        self.assertEqual(log.read_text().splitlines(), ["ext:publish --dry-run:2.0.0:a"])
        self.assertEqual(self.github(base)["releases"], [])
        self.assertEqual(self.remote_tag(bare, "v1.0.0"), "")

        # Real publish releases all three; ONLY root becomes `latest` on GitHub!
        log.unlink()
        pub = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(pub.returncode, 0, pub.stdout + pub.stderr)
        self.assertIn("released v1.0.0:", pub.stdout)
        self.assertIn("released a-v2.0.0:", pub.stdout)
        self.assertIn("released bc-v3.0.0:", pub.stdout)
        self.assertEqual(self.remote_tag(bare, "v1.0.0"), head)
        self.assertEqual(self.remote_tag(bare, "a-v2.0.0"), head)
        self.assertEqual(self.remote_tag(bare, "bc-v3.0.0"), head)

        gh = self.github(base)
        self.assertEqual(gh["latest"], "v1.0.0")
        r_root = self.public_release(base, "v1.0.0")
        r_a = self.public_release(base, "a-v2.0.0")
        r_bc = self.public_release(base, "bc-v3.0.0")
        self.assertEqual(r_root["make_latest"], "true")
        self.assertEqual(r_a["make_latest"], "false")
        self.assertEqual(r_bc["make_latest"], "false")
        # Each release has ONLY its own folder's commits in its notes.
        self.assertIn("root feature", r_root["body"])
        self.assertNotIn("a feature", r_root["body"])
        self.assertIn("a feature", r_a["body"])
        self.assertNotIn("root feature", r_a["body"])
        self.assertIn("bc feature", r_bc["body"])
        self.assertNotIn("a feature", r_bc["body"])
        # Shared group uploaded assets from both b and c.
        self.assertEqual(sorted(x["name"] for x in r_bc["assets"]), ["b.txt", "c.txt"])

        # Re-running publish skips all three and runs no publish task again.
        before_log = log.read_text()
        again = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        self.assertEqual(again.stdout, "")
        self.assertEqual(log.read_text(), before_log)
        self.assertIn("v1.0.0 is finished already", again.stderr)
        self.assertIn("a-v2.0.0 is finished already", again.stderr)
        self.assertIn("bc-v3.0.0 is finished already", again.stderr)

        # Now test root WITHOUT tag (defaults-only) + explicit `latest = true` on one project vs none.
        base2, root2, bare2, _, env2 = self.make_repo("defaults-latest")
        write(root2 / "dev.toml", 'format = 1\n[release]\nversion = { file = "VERSION", line = "{version}" }\npublish = { task = "publish" }\n')
        write(root2 / "app/dev.toml", 'format = 1\n[release]\ntag = "app-v{version}"\nlatest = true\n[task.publish]\nrun = "true"\n')
        write(root2 / "app/VERSION", "1.0.0\n")
        write(root2 / "lib/dev.toml", 'format = 1\n[release]\ntag = "lib-v{version}"\n[task.publish]\nrun = "true"\n')
        write(root2 / "lib/VERSION", "2.0.0\n")
        # Unrelated project with NO [release] and its own `publish` task is NOT blocked from direct calls!
        write(root2 / "docs/dev.toml", 'format = 1\n[task.publish]\nrun = "echo docs-ok"\n')
        self.finish_setup(root2, bare2)
        docs_direct = self.call("publish", "--project", "docs", cwd=root2, env=env2)
        self.assertEqual((docs_direct.returncode, docs_direct.stdout), (0, "docs-ok\n"), docs_direct.stderr)
        app_direct = self.call("publish", "--project", "app", cwd=root2, env=env2)
        self.assertEqual(app_direct.returncode, 2)
        self.assertIn("runs only as part of a release", app_direct.stderr)

        # Publish only lib first from inside lib/ -> `latest` MUST remain None!
        pub_lib = self.call("release", "publish", cwd=root2 / "lib", env=env2)
        self.assertEqual(pub_lib.returncode, 0, pub_lib.stdout + pub_lib.stderr)
        self.assertIsNone(self.github(base2)["latest"])
        self.assertEqual(self.public_release(base2, "lib-v2.0.0")["make_latest"], "false")

        # Publish app -> app has `latest = true`, so GitHub `latest` becomes `app-v1.0.0`!
        pub_app = self.call("release", "publish", "--project", "app", cwd=root2, env=env2)
        self.assertEqual(pub_app.returncode, 0, pub_app.stdout + pub_app.stderr)
        self.assertEqual(self.github(base2)["latest"], "app-v1.0.0")
        self.assertEqual(self.public_release(base2, "app-v1.0.0")["make_latest"], "true")

    # @mara verifies REQ-RELEASE-OWN-VERSION
    # @mara verifies REQ-RELEASE-PUBLISH-TASKS
    # @mara verifies ADR-RELEASE-STOP-ON-UNSELECTED
    def test_cross_release_needs_ordering_unselected_guard_failure_skip_and_zero_dep(self):
        base, root, bare, _, env = self.make_repo("cross-needs")
        log = base / "order.log"
        write(root / "dev.toml", 'format = 1\n[release]\nversion = { file = "VERSION", line = "{version}" }\npublish = { task = "publish" }\n')
        # `b` comes lexicographically AFTER `a`, so name it `aa_app` depending on `zz_core` to prove
        # topological ordering beats alphabetical order!
        write(
            root / "aa_app/dev.toml",
            f"""format = 1
[release]
tag = "app-v{{version}}"
[task.pack]
run = "sh -c 'echo app-pack:$DEV_VERSION >> {log}'"
[task.publish]
needs = ["pack", {{ project = "zz_core", task = "publish" }}]
run = "sh -c 'echo app-pub:$DEV_VERSION >> {log}'"
""",
        )
        write(root / "aa_app/VERSION", "2.0.0\n")
        write(
            root / "zz_core/dev.toml",
            f"""format = 1
[release]
tag = "core-v{{version}}"
[task.publish]
run = "sh -c 'echo core-pub:$DEV_VERSION >> {log}; [ ! -e {base}/fail-core ]'"
""",
        )
        write(root / "zz_core/VERSION", "1.0.0\n")
        write(
            root / "indep/dev.toml",
            f"""format = 1
[release]
tag = "indep-v{{version}}"
[task.publish]
run = "sh -c 'echo indep-pub:$DEV_VERSION >> {log}'"
""",
        )
        write(root / "indep/VERSION", "3.0.0\n")
        self.finish_setup(root, bare)

        # 1. `plan` for `aa_app` does NOT include foreign `zz_core: publish`.
        plan = json.loads(self.call("release", "plan", "--json", "--project", "aa_app", cwd=root, env=env).stdout)
        app_tasks = [(s.get("project"), s["task"]) for s in plan["releases"][0]["publish"]]
        self.assertEqual(app_tasks, [("aa_app", "pack"), (None, "tag"), ("aa_app", "publish"), (None, "github_release")])

        # 2. Arguments after `--` refused when selecting multiple releases.
        bad_args = self.call("release", "publish", "--dry-run", "--project", "zz_core", "--project", "indep", "--", "--flag", cwd=root, env=env)
        self.assertEqual(bad_args.returncode, 2)
        self.assertIn("need one release", bad_args.stderr)

        # 3. ADR-RELEASE-STOP-ON-UNSELECTED: selecting only `aa_app` while `zz_core` is unfinished stops before ANY change.
        unsel = self.call("release", "publish", "--project", "aa_app", cwd=root, env=env)
        self.assertEqual(unsel.returncode, 2, unsel.stdout + unsel.stderr)
        self.assertIn("release core-v{version} (zz_core)", unsel.stderr)
        self.assertIn("not finished yet", unsel.stderr)
        self.assertFalse(log.exists())
        self.assertEqual(self.remote_tag(bare, "app-v2.0.0"), "")

        # 4. If `zz_core` fails during publish: `aa_app` is SKIPPED, independent `indep` STILL publishes, exit nonzero!
        (base / "fail-core").touch()
        partial = self.call("release", "publish", cwd=root, env=env)
        self.assertNotEqual(partial.returncode, 0)
        self.assertIn("skipping release app-v{version} (aa_app): it needs release core-v{version} (zz_core)", partial.stderr)
        self.assertIn("released indep-v3.0.0:", partial.stdout)
        self.assertEqual(self.remote_tag(bare, "app-v2.0.0"), "")
        self.assertIsNotNone(self.public_release(base, "indep-v3.0.0"))
        self.assertIsNone(self.public_release(base, "core-v1.0.0"))

        # 5. Fix `zz_core` and rerun `dev release publish`: `indep` is skipped (already finished),
        # `zz_core` finishes BEFORE `aa_app`, and `zz_core: publish` runs ONLY ONCE with 1.0.0!
        (base / "fail-core").unlink()
        log.unlink()
        done = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(
            log.read_text().splitlines(),
            ["core-pub:1.0.0", "app-pack:2.0.0", "app-pub:2.0.0"],
        )
        self.assertIsNotNone(self.public_release(base, "core-v1.0.0"))
        self.assertIsNotNone(self.public_release(base, "app-v2.0.0"))

        # 6. Bump `aa_app` to 2.1.0 while `zz_core` (1.0.0) is already finished on GitHub:
        # `dev release publish --project aa_app` proceeds WITHOUT re-running `zz_core: publish`!
        self.merge_commit(root, bare, message="feat: bump app", **{"aa_app/VERSION": "2.1.0\n"})
        log.unlink()
        only_app = self.call("release", "publish", "--project", "aa_app", cwd=root, env=env)
        self.assertEqual(only_app.returncode, 0, only_app.stdout + only_app.stderr)
        self.assertEqual(log.read_text().splitlines(), ["app-pack:2.1.0", "app-pub:2.1.0"])
        self.assertIsNotNone(self.public_release(base, "app-v2.1.0"))

        # 7. If `zz_core` is 0.0.0 (never released) and `aa_app` is bumped to 2.2.0, publishing refuses before any change.
        self.merge_commit(root, bare, message="chore: zero core", **{"zz_core/VERSION": "0.0.0\n", "aa_app/VERSION": "2.2.0\n"})
        zero_dep = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(zero_dep.returncode, 2, zero_dep.stdout + zero_dep.stderr)
        self.assertIn("0.0.0", zero_dep.stderr)
        self.assertEqual(self.remote_tag(bare, "app-v2.2.0"), "")

    # @mara verifies REQ-RELEASE-OWN-VERSION
    # @mara verifies REQ-RELEASE-TAG-COMMIT
    # @mara verifies ADR-RELEASE-SKIP-STALE
    def test_stale_tag_on_earlier_commit_blocks_self_and_dependents_while_independent_publishes(self):
        base, root, bare, _, env = self.make_repo("stale-tag")
        log = base / "stale.log"
        write(root / "dev.toml", 'format = 1\n[release]\nversion = { file = "VERSION", line = "{version}" }\npublish = { task = "publish" }\n')
        write(
            root / "a/dev.toml",
            f'format = 1\n[release]\ntag = "a-v{{version}}"\n[task.publish]\nrun = "sh -c \'echo a:$DEV_VERSION >> {log}; [ ! -e {base}/fail-a ]\'"\n',
        )
        write(root / "a/VERSION", "1.0.0\n")
        write(
            root / "b/dev.toml",
            f'format = 1\n[release]\ntag = "b-v{{version}}"\n[task.publish]\nneeds = [{{ project = "a", task = "publish" }}]\nrun = "sh -c \'echo b:$DEV_VERSION >> {log}\'"\n',
        )
        write(root / "b/VERSION", "1.0.0\n")
        write(
            root / "c/dev.toml",
            f'format = 1\n[release]\ntag = "c-v{{version}}"\n[task.publish]\nrun = "sh -c \'echo c:$DEV_VERSION >> {log}\'"\n',
        )
        write(root / "c/VERSION", "1.0.0\n")
        c1 = self.finish_setup(root, bare, message="feat: c1")

        # On C1, push `a-v1.0.0` then fail `a`'s publish so `a-v1.0.0` is tagged on C1 without a GitHub release.
        (base / "fail-a").touch()
        first = self.call("release", "publish", "--project", "a", cwd=root, env=env)
        self.assertNotEqual(first.returncode, 0)
        self.assertEqual(self.remote_tag(bare, "a-v1.0.0"), c1)
        self.assertIsNone(self.public_release(base, "a-v1.0.0"))
        (base / "fail-a").unlink()

        # Commit C2 lands on main.
        c2 = self.merge_commit(root, bare, message="fix: c2", **{"c/x.txt": "1\n"})

        # Dry-run on C2 names tag and C1, tells user to run `dev release plan` on C1 (no guessed runnable publish command), skips `b`, and previews `c`.
        dry = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(dry.returncode, 2, dry.stdout + dry.stderr)
        self.assertIn("a-v1.0.0", dry.stderr)
        self.assertIn(c1, dry.stderr)
        self.assertIn("dev release plan", dry.stderr)
        self.assertIn("--dry-run", dry.stderr)
        self.assertNotIn("git checkout", dry.stderr)
        self.assertIn("skipping release b-v{version} (b)", dry.stderr)
        self.assertIn("release c-v{version} (c)", dry.stdout)

        # Real publish on C2: refuses `a` (naming a-v1.0.0 and C1 without a guessed command), skips `b`, publishes `c` on C2, exits nonzero!
        pub_c2 = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(pub_c2.returncode, 2, pub_c2.stdout + pub_c2.stderr)
        self.assertIn("a-v1.0.0", pub_c2.stderr)
        self.assertIn(c1, pub_c2.stderr)
        self.assertIn("dev release plan", pub_c2.stderr)
        self.assertNotIn("git checkout", pub_c2.stderr)
        self.assertIn("skipping release b-v{version} (b)", pub_c2.stderr)
        self.assertIn("released c-v1.0.0:", pub_c2.stdout)
        self.assertEqual(self.remote_tag(bare, "a-v1.0.0"), c1)
        self.assertEqual(self.remote_tag(bare, "b-v1.0.0"), "")
        self.assertEqual(self.remote_tag(bare, "c-v1.0.0"), c2)

        # Follow the advice: checkout C1, confirm with `dev release plan --project a`, and publish ONLY `a` on C1!
        git("checkout", "-q", c1, cwd=root)
        plan_c1 = self.call("release", "plan", "--project", "a", cwd=root, env=env)
        self.assertEqual(plan_c1.returncode, 0, plan_c1.stderr)
        self.assertIn("release a-v{version} (a)", plan_c1.stdout)
        pub_c1 = self.call("release", "publish", "--project", "a", cwd=root, env=env)
        self.assertEqual(pub_c1.returncode, 0, pub_c1.stdout + pub_c1.stderr)
        self.assertIn("released a-v1.0.0:", pub_c1.stdout)
        self.assertEqual(self.remote_tag(bare, "a-v1.0.0"), c1)
        self.assertIsNotNone(self.public_release(base, "a-v1.0.0"))

        # Return to C2 and run `dev release publish`: skips finished `a` and `c`, publishes `b` on C2!
        git("checkout", "-q", "main", cwd=root)
        finish = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(finish.returncode, 0, finish.stdout + finish.stderr)
        self.assertIn("released b-v1.0.0:", finish.stdout)
        self.assertEqual(self.remote_tag(bare, "b-v1.0.0"), c2)
        self.assertIsNotNone(self.public_release(base, "b-v1.0.0"))

    # @mara verifies REQ-RELEASE-OWN-VERSION
    # @mara verifies REQ-RELEASE-RESUME
    # @mara verifies REQ-RELEASE-TAG-COMMIT
    # @mara verifies REQ-SIGNALS
    def test_two_release_stop_and_resume_at_every_point_including_first_done_second_failed(self):
        base, root, bare, _, env = self.make_repo("two-resume")
        log = base / "events.log"
        write(root / ".gitignore", "a/dist/\nb/dist/\n")
        write(root / "dev.toml", 'format = 1\n[release]\nversion = { file = "VERSION", line = "{version}" }\npublish = { task = "publish" }\n')
        write(
            root / "a/dev.toml",
            f"""format = 1
[release]
tag = "a-v{{version}}"
assets = ["dist/a.bin"]
[task.pack]
run = "sh -c 'mkdir -p dist; echo a-$DEV_VERSION > dist/a.bin; echo a-pack:$DEV_VERSION >> {log}; [ ! -e {base}/fail-a-pack ]'"
[task.publish]
needs = ["pack"]
run = "sh -c 'echo a-pub:$DEV_VERSION >> {log}'"
""",
        )
        write(root / "a/VERSION", "1.0.0\n")
        write(
            root / "b/dev.toml",
            f"""format = 1
[release]
tag = "b-v{{version}}"
assets = ["dist/b.bin"]
[task.pack]
run = "sh -c 'mkdir -p dist; echo b-$DEV_VERSION > dist/b.bin; echo b-pack:$DEV_VERSION >> {log}'"
[task.publish]
needs = ["pack"]
run = "sh -c 'echo b-pub:$DEV_VERSION >> {log}; if [ -e {base}/hold-b ]; then echo ready >&2; exec sleep 30; fi; [ ! -e {base}/fail-b-pub ]'"
""",
        )
        write(root / "b/VERSION", "1.0.0\n")
        write(
            root / "c/dev.toml",
            f'format = 1\n[release]\ntag = "c-v{{version}}"\n[task.publish]\nrun = "sh -c \'echo c-pub:$DEV_VERSION >> {log}\'"\n',
        )
        write(root / "c/VERSION", "1.0.0\n")
        self.finish_setup(root, bare)

        # Point 1 (pre-tag failure on `a`): `a` creates NO tag, `b` and `c` finish; rerun skips `b` & `c` and finishes `a`!
        (base / "fail-a-pack").touch()
        p1 = self.call("release", "publish", cwd=root, env=env)
        self.assertNotEqual(p1.returncode, 0)
        self.assertEqual(self.remote_tag(bare, "a-v1.0.0"), "")
        self.assertIsNotNone(self.public_release(base, "b-v1.0.0"))
        self.assertIsNotNone(self.public_release(base, "c-v1.0.0"))
        (base / "fail-a-pack").unlink()
        log.unlink()
        p1_resume = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(p1_resume.returncode, 0, p1_resume.stdout + p1_resume.stderr)
        self.assertEqual(log.read_text().splitlines(), ["a-pack:1.0.0", "a-pub:1.0.0"])
        self.assertIsNotNone(self.public_release(base, "a-v1.0.0"))

        # Point 2 (first release DONE, second fails during post-tag publish after pushing tag):
        # rerun skips first release completely, skips second's push, finishes second!
        h2 = self.merge_commit(root, bare, message="fix: v1.0.1", **{"a/VERSION": "1.0.1\n", "b/VERSION": "1.0.1\n"})
        (base / "fail-b-pub").touch()
        log.unlink()
        p2 = self.call("release", "publish", "--project", "a", "--project", "b", cwd=root, env=env)
        self.assertNotEqual(p2.returncode, 0)
        self.assertIn("released a-v1.0.1:", p2.stdout)
        self.assertEqual(self.remote_tag(bare, "a-v1.0.1"), h2)
        self.assertEqual(self.remote_tag(bare, "b-v1.0.1"), h2)
        self.assertIsNotNone(self.public_release(base, "a-v1.0.1"))
        self.assertIsNone(self.public_release(base, "b-v1.0.1"))
        self.assertIn("dev release publish --project a --project b", p2.stderr)
        (base / "fail-b-pub").unlink()
        log.unlink()
        p2_resume = self.call("release", "publish", "--project", "a", "--project", "b", cwd=root, env=env)
        self.assertEqual(p2_resume.returncode, 0, p2_resume.stdout + p2_resume.stderr)
        # `a` was NEVER published a second time!
        self.assertEqual(log.read_text().splitlines(), ["b-pack:1.0.1", "b-pub:1.0.1"])
        self.assertIsNotNone(self.public_release(base, "b-v1.0.1"))

        # Point 3 (first release DONE, second fails on GitHub asset upload -> draft stays hidden, rerun completes):
        self.merge_commit(root, bare, message="fix: v1.0.2", **{"a/VERSION": "1.0.2\n", "b/VERSION": "1.0.2\n"})
        # Skip 1st upload (`a`), fail 2nd upload (`b`) before uploading!
        self.inject_fault(base, {"call": "upload", "skip": 1, "before": True})
        log.unlink()
        p3 = self.call("release", "publish", "--project", "a", "--project", "b", cwd=root, env=env)
        self.assertNotEqual(p3.returncode, 0)
        self.assertIsNotNone(self.public_release(base, "a-v1.0.2"))
        self.assertIsNone(self.public_release(base, "b-v1.0.2"))
        log.unlink()
        p3_resume = self.call("release", "publish", "--project", "a", "--project", "b", cwd=root, env=env)
        self.assertEqual(p3_resume.returncode, 0, p3_resume.stdout + p3_resume.stderr)
        self.assertEqual(log.read_text().splitlines(), ["b-pack:1.0.2", "b-pub:1.0.2"])
        self.assertIsNotNone(self.public_release(base, "b-v1.0.2"))

        # Point 4 (first release DONE, second loses GitHub `show` answer after GitHub already published it):
        # `go_on_group` detects it immediately via `finished_group` and exits 0 without publishing twice!
        self.merge_commit(root, bare, message="fix: v1.0.3", **{"a/VERSION": "1.0.3\n", "b/VERSION": "1.0.3\n"})
        self.inject_fault(base, {"call": "show", "skip": 1, "after": True})
        log.unlink()
        p4 = self.call("release", "publish", "--project", "a", "--project", "b", cwd=root, env=env)
        self.assertEqual(p4.returncode, 0, p4.stdout + p4.stderr)
        self.assertIsNotNone(self.public_release(base, "a-v1.0.3"))
        self.assertIsNotNone(self.public_release(base, "b-v1.0.3"))
        self.assertEqual(log.read_text().splitlines(), ["a-pack:1.0.3", "a-pub:1.0.3", "b-pack:1.0.3", "b-pub:1.0.3"])

        # Point 5 (first release DONE, SIGTERM during second release stops immediately without starting third `c`):
        # rerun skips `a` and finishes `b` and `c`!
        self.merge_commit(root, bare, message="fix: v1.0.4", **{"a/VERSION": "1.0.4\n", "b/VERSION": "1.0.4\n", "c/VERSION": "1.0.4\n"})
        (base / "hold-b").touch()
        log.unlink()
        proc = subprocess.Popen(
            [self.dev, "release", "publish"],
            cwd=root,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(proc.stderr.readline(), "ready\n")
        proc.terminate()
        out, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 128 + signal.SIGTERM)
        self.assertIn("released a-v1.0.4:", out)
        self.assertIn("a signal stopped b: publish", err)
        # Third release `c` MUST NOT have started after SIGTERM!
        self.assertEqual(self.remote_tag(bare, "c-v1.0.4"), "")
        self.assertNotIn("c-pub:1.0.4", log.read_text())

        (base / "hold-b").unlink()
        log.unlink()
        p5_resume = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(p5_resume.returncode, 0, p5_resume.stdout + p5_resume.stderr)
        self.assertEqual(log.read_text().splitlines(), ["b-pack:1.0.4", "b-pub:1.0.4", "c-pub:1.0.4"])
        self.assertIsNotNone(self.public_release(base, "b-v1.0.4"))
        self.assertIsNotNone(self.public_release(base, "c-v1.0.4"))

    # @mara verifies REQ-RELEASE-OWN-VERSION
    # @mara verifies REQ-RELEASE-DEFAULTS
    # @mara verifies REQ-RELEASE-RESUME
    # @mara verifies REQ-RELEASE-TAG-COMMIT
    # @mara verifies ADR-RELEASE-SKIP-STALE
    def test_review_hardening_mixed_publish_tag_race_regrouping_variants_and_overlapping_globs(self):
        # 1. Mixing command-form publish with publish = { task = ... } in one release is refused by doctor & publish.
        base, root, bare, _, env = self.make_repo("mixed-pub")
        write(root / "dev.toml", 'format = 1\n[release]\ntag = "v{version}"\nversion = { file = "VERSION", line = "{version}" }\npublish = { task = "ship" }\n[task.ship]\nrun = "true"\n')
        write(root / "VERSION", "1.0.0\n")
        write(root / "a/dev.toml", 'format = 1\n[release]\npublish = "echo a {version}"\n')
        write(root / "b/dev.toml", 'format = 1\n[task.ship]\nrun = "true"\n')
        self.finish_setup(root, bare)
        doc = self.call("doctor", cwd=root, env=env)
        self.assertEqual(doc.returncode, 2)
        self.assertIn("combines command-form publish with publish = { task = ... }", doc.stderr)
        pub = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(pub.returncode, 2)
        self.assertIn("combines command-form publish with publish = { task = ... }", pub.stderr)

        # 2. Cross-release need targeting a variant of another release's publish task is refused (not silently dropped).
        write(root / "dev.toml", 'format = 1\n[release]\nversion = { file = "VERSION", line = "{version}" }\npublish = { task = "ship" }\n')
        write(root / "a/dev.toml", 'format = 1\n[release]\ntag = "a-v{version}"\n[task.ship]\nneeds = [{ project = "b", task = "ship", variant = "mirror" }]\nrun = "true"\n')
        write(root / "a/VERSION", "1.0.0\n")
        write(root / "b/dev.toml", 'format = 1\n[release]\ntag = "b-v{version}"\n[task.ship]\nrun = "true"\n[task.ship.variant.mirror]\nrun = "false"\n')
        write(root / "b/VERSION", "1.0.0\n")
        doc_var = self.call("doctor", cwd=root, env=env)
        self.assertEqual(doc_var.returncode, 2)
        self.assertIn("cannot need variant mirror", doc_var.stderr)
        pub_var = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(pub_var.returncode, 2)
        self.assertIn("cannot need variant mirror", pub_var.stderr)

        # 3. Tag race during push in multi-release names tag + C1 and prints no runnable command that could publish another release.
        base2, root2, bare2, tools2, env2 = self.make_repo("tag-race")
        write(root2 / "dev.toml", 'format = 1\n[release]\nversion = { file = "VERSION", line = "{version}" }\n')
        write(root2 / "a/dev.toml", 'format = 1\n[release]\ntag = "a-v{version}"\npublish = "echo a {version} {args}"\n')
        write(root2 / "a/VERSION", "1.0.0\n")
        write(root2 / "b/dev.toml", 'format = 1\n[release]\ntag = "b-v{version}"\npublish = "echo b {version}"\n')
        write(root2 / "b/VERSION", "1.0.0\n")
        c1 = self.finish_setup(root2, bare2, message="feat: c1")
        self.merge_commit(root2, bare2, message="fix: c2", **{"a/x.txt": "1\n"})
        self.inject_fault(base2, {"call": "push", "run": f"git -C {bare2} tag a-v1.0.0 {c1}"})
        raced = self.call("release", "publish", "--project", "a", "--", "x y", cwd=root2, env=env2)
        self.assertEqual(raced.returncode, 2, raced.stdout + raced.stderr)
        self.assertIn("a-v1.0.0", raced.stderr)
        self.assertIn(c1, raced.stderr)
        self.assertIn("dev release plan", raced.stderr)
        self.assertNotIn("git checkout", raced.stderr)

        # 4. Stale-tag recovery after regrouping `a` into `b`'s tag never prints a runnable command that could publish `a` on C1.
        git("tag", "b-v1.0.0", c1, cwd=bare2)
        self.merge_commit(
            root2,
            bare2,
            message="chore: regroup a into b",
            **{"a/dev.toml": 'format = 1\n[release]\ntag = "b-v{version}"\npublish = "echo a {version}"\n'},
        )
        for sel in (("--project", "a"), ("--project", "b"), ()):
            res = self.call("release", "publish", *sel, cwd=root2, env=env2)
            self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
            self.assertIn("b-v1.0.0", res.stderr)
            self.assertIn(c1, res.stderr)
            self.assertIn("dev release plan", res.stderr)
            self.assertNotIn("git checkout", res.stderr)

        # 5. A finished release with glob assets (`dist/*.zip`) stays finished when an unrelated ignored
        # local file (`dist/extra.zip`) is added on the same commit (never republishes or uploads extra.zip).
        base3, root3, bare3, tools3, env3 = self.make_repo("finished-glob")
        pub_log = base3 / "pub.log"
        write(root3 / ".gitignore", "a/dist/\n")
        write(root3 / "dev.toml", 'format = 1\n[release]\nversion = { file = "VERSION", line = "{version}" }\n')
        write(root3 / "a/dev.toml", f'format = 1\n[release]\ntag = "a-v{{version}}"\nassets = ["dist/*.zip"]\npublish = "sh -c \'echo pub:$1 >> {pub_log}\' _ {{version}}"\n')
        write(root3 / "a/VERSION", "1.0.0\n")
        self.finish_setup(root3, bare3)
        write(root3 / "a/dist/release.zip", "aaa\n")
        first_pub = self.call("release", "publish", cwd=root3, env=env3)
        self.assertEqual(first_pub.returncode, 0, first_pub.stdout + first_pub.stderr)
        write(root3 / "a/dist/extra.zip", "bbb\n")
        rerun = self.call("release", "publish", cwd=root3, env=env3)
        self.assertEqual(rerun.returncode, 0, rerun.stdout + rerun.stderr)
        self.assertEqual(rerun.stdout, "")
        self.assertIn("a-v1.0.0 is finished already", rerun.stderr)
        self.assertEqual(pub_log.read_text().splitlines(), ["pub:1.0.0"])
        self.assertEqual([x["name"] for x in self.public_release(base3, "a-v1.0.0")["assets"]], ["release.zip"])

        # 6. Cancellation during the first release's GitHub `show` call — even when `gh` traps SIGTERM
        # and exits 0 — must cancel the run and NEVER start the second release!
        base4, root4, bare4, tools4, env4 = self.make_repo("sig-show")
        real_dir = base4 / "real-tools"
        real_dir.mkdir()
        real_fake_gh = real_dir / "gh"
        (tools4 / "gh").rename(real_fake_gh)
        ready_marker = base4 / "show-ready"
        make_exec(
            tools4 / "gh",
            f"""#!{sys.executable} -ES
import os, pathlib, signal, subprocess, sys, time
is_show = "--method" in sys.argv and "PATCH" in sys.argv and any("draft=false" in w for w in sys.argv)
if is_show:
    got_term = [False]
    signal.signal(signal.SIGTERM, lambda *_: got_term.__setitem__(0, True))
    r = subprocess.run([{str(real_fake_gh)!r}, *sys.argv[1:]], capture_output=True, text=True)
    pathlib.Path({str(ready_marker)!r}).write_text("ready")
    deadline = time.monotonic() + 10.0
    while not got_term[0] and time.monotonic() < deadline:
        time.sleep(0.01)
    sys.stdout.write(r.stdout)
    sys.exit(r.returncode)
os.execv({str(real_fake_gh)!r}, [{str(real_fake_gh)!r}, *sys.argv[1:]])
""",
        )
        log4 = base4 / "sig4.log"
        write(root4 / "dev.toml", 'format = 1\n[release]\nversion = { file = "VERSION", line = "{version}" }\n')
        write(root4 / "a/dev.toml", f'format = 1\n[release]\ntag = "a-v{{version}}"\npublish = "sh -c \'echo a:$1 >> {log4}\' _ {{version}}"\n')
        write(root4 / "a/VERSION", "1.0.0\n")
        write(root4 / "b/dev.toml", f'format = 1\n[release]\ntag = "b-v{{version}}"\npublish = "sh -c \'echo b:$1 >> {log4}\' _ {{version}}"\n')
        write(root4 / "b/VERSION", "1.0.0\n")
        self.finish_setup(root4, bare4)
        proc = subprocess.Popen(
            [self.dev, "release", "publish"],
            cwd=root4,
            env=env4,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.monotonic() + 10.0
        while not ready_marker.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(ready_marker.exists(), "fake gh never reached show")
        proc.terminate()
        out4, err4 = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 128 + signal.SIGTERM, out4 + err4)
        self.assertIn("released a-v1.0.0:", out4)
        self.assertIn("remaining releases did not start", err4)
        self.assertIsNotNone(self.public_release(base4, "a-v1.0.0"))
        self.assertIsNone(self.public_release(base4, "b-v1.0.0"))
        self.assertEqual(self.remote_tag(bare4, "b-v1.0.0"), "")
        self.assertEqual(log4.read_text().splitlines(), ["a:1.0.0"])

        # Resume for the final remaining release `b`, and send SIGTERM during its `show` too:
        # must STILL exit 128 + SIGTERM even though `b` is the final release and `gh` trapped SIGTERM.
        ready_marker.unlink()
        proc_last = subprocess.Popen(
            [self.dev, "release", "publish"],
            cwd=root4,
            env=env4,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.monotonic() + 10.0
        while not ready_marker.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(ready_marker.exists(), "fake gh never reached show on final release")
        proc_last.terminate()
        out_last, err_last = proc_last.communicate(timeout=10)
        self.assertEqual(proc_last.returncode, 128 + signal.SIGTERM, out_last + err_last)
        self.assertIn("released b-v1.0.0:", out_last)
        self.assertIn("stopped by signal after releasing b-v1.0.0", err_last)
        self.assertIsNotNone(self.public_release(base4, "b-v1.0.0"))
