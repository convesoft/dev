"""Checks task-based release publishing (`publish = { task = "NAME" }`), monorepo scoping, failure/resume at every phase, and `dev-npm` / `dev-cargo` end-to-end integration."""
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from cargo_registry import CargoRegistry
from support import DevTest, commit, git, queue_environment


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def make_exec(path, text):
    write(path, text)
    path.chmod(0o755)
    return path


CURL_WRAPPER = """#!{python} -IS
import json, os, sys
with open({log!r}, "a") as f:
    print(json.dumps({{"cmd": "curl", "argv": sys.argv[1:]}}), file=f)
args = [w.replace("https://index.crates.io/", {url!r}) for w in sys.argv[1:]]
os.execv({real_curl!r}, [{real_curl!r}, *args])
"""

CARGO_WRAPPER = """#!{python} -IS
import json, os, sys
with open({log!r}, "a") as f:
    print(json.dumps({{"cmd": "cargo", "argv": sys.argv[1:], "dev_version": os.environ.get("DEV_VERSION"), "dev_project": os.environ.get("DEV_PROJECT")}}), file=f)
if len(sys.argv) > 1 and sys.argv[1] == "metadata":
    os.execv({real_cargo!r}, [{real_cargo!r}, *sys.argv[1:]])
if len(sys.argv) > 1 and sys.argv[1] == "publish":
    sys.exit(int(os.environ.get("FAKE_CARGO_EXIT", "0")))
os.execv({real_cargo!r}, [{real_cargo!r}, *sys.argv[1:]])
"""

# Passes `pack` and `--version` to real `npm`, and serves `view`, `dist-tag` and `publish`
# against a local JSON registry file so nothing ever reaches the network.
NPM_WRAPPER = """#!{python} -IS
import base64, hashlib, json, os, pathlib, sys, tarfile
state_path = pathlib.Path({state!r})
uploads_path = pathlib.Path({uploads!r})
args = sys.argv[1:]
if args == ["--version"] or (args and args[0] == "pack"):
    os.execv({real_npm!r}, [{real_npm!r}, *args])
packages = json.loads(state_path.read_text()) if state_path.exists() else {{}}
words = [w for w in args[1:] if not w.startswith("--")]
options = dict(w.partition("=")[::2] for w in args[1:] if w.startswith("--"))
cmd = args[0] if args else ""
if cmd == "view":
    spec, field = words[0], words[1]
    name, _, ver = spec[1:].partition("@")
    name = spec[0] + name
    vers = packages.get(name, {{}})
    if not vers or ver not in vers:
        print(json.dumps({{"error": {{"code": "E404", "summary": "Not Found"}}}}))
        sys.exit(1)
    if field == "dist.integrity":
        print(json.dumps(vers[ver]["integrity"]))
        sys.exit(0)
    sys.exit(1)
if cmd == "dist-tag" and words[:1] == ["ls"]:
    name = words[1]
    vers = packages.get(name, {{}})
    if not vers:
        print(json.dumps({{"error": {{"code": "E404", "summary": "Not Found"}}}}))
        sys.exit(1)
    tags = {{}}
    for v, info in vers.items():
        tags[info["tag"]] = v
    for tag, v in tags.items():
        print(f"{{tag}}: {{v}}")
    sys.exit(0)
if cmd == "publish":
    tgz = pathlib.Path(words[0])
    with tarfile.open(tgz) as tar:
        manifest = json.load(tar.extractfile("package/package.json"))
    name, ver = manifest["name"], manifest["version"]
    dry = options.get("--dry-run") == "true"
    with open(uploads_path, "a") as f:
        print(json.dumps({{"name": name, "version": ver, "dry_run": dry, "tag": options.get("--tag")}}), file=f)
    if not dry:
        digest = "sha512-" + base64.b64encode(hashlib.sha512(tgz.read_bytes()).digest()).decode()
        packages.setdefault(name, {{}})[ver] = {{"integrity": digest, "tag": options.get("--tag", "latest")}}
        state_path.write_text(json.dumps(packages))
    sys.exit(0)
os.execv({real_npm!r}, [{real_npm!r}, *args])
"""


class ReleasePublishTasksTest(DevTest):
    def make_repo(self, name):
        """Creates a Git checkout paired with a local bare remote and fake `gh`/`ssh`."""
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

    # @mara verifies REQ-RELEASE-PUBLISH-TASKS
    # @mara verifies ADR-RELEASE-TASKS
    # @mara verifies REQ-RELEASE-PLAN
    # @mara verifies REQ-RELEASE-PUBLISH-DRY-RUN
    # @mara verifies REQ-RELEASE-DEFAULTS
    # @mara verifies REQ-RELEASE-SECTION
    # @mara verifies REQ-EXTENSION-INPUTS
    def test_plan_dry_run_order_overrides_and_direct_call_refusal(self):
        base, root, bare, tools, env = self.make_repo("plan-dry")
        log = base / "events.log"
        # A release must never ask for a reusable description, even during a dry run.
        make_exec(tools / "dev-fakeext.inputs-v1", f'#!/bin/sh\necho described >> "{log}"\n')
        make_exec(
            tools / "dev-fakeext",
            f"#!/bin/sh\n"
            f'echo "fakeext:$*:$DEV_VERSION:$DEV_PROJECT:$PWD" >> "{log}"\n'
            f'echo "fakeext ran $*"\n'
            f'[ ! -e "{base}/fail-ext" ]\n',
        )
        write(root / ".gitignore", "dist/\n")
        write(root / "VERSION", "0.1.0\n")
        write(
            root / "dev.toml",
            """format = 1

[release]
tag = "v{version}"
version = { file = "VERSION", line = "{version}" }
publish = { task = "publish" }
assets = ["dist/bundle.tar.gz"]

[task.all_pub]
needs = [{ project = "packages/a", task = "publish" }]
""",
        )
        write(
            root / "packages/a/dev.toml",
            f"""format = 1

[task.pack]
run = "sh -c 'echo pack:{{version}}:$DEV_VERSION >> {log}'"

[task.publish]
extension = "fakeext"
needs = ["pack"]
""",
        )
        write(
            root / "packages/b/dev.toml",
            f"""format = 1

[task.publish]
needs = [{{ project = "packages/a", task = "publish" }}]
run = "sh -c 'echo pub-b:{{version}}:$DEV_VERSION >> {log}'"
""",
        )
        write(
            root / "services/mail/dev.toml",
            f"""format = 1

[release]
publish = {{ task = "send" }}

[task.send]
run = "sh -c 'echo mail-send:{{version}}:$DEV_VERSION >> {log}'"

[task.publish]
run = "sh -c 'echo mail-ordinary-publish >> {log}'"
""",
        )
        write(
            root / "internal/dev.toml",
            """format = 1
[task.test]
run = "true"
""",
        )
        self.finish_setup(root, bare)

        # 1. `dev release plan --json` shows pre-tag -> tag -> post-tag (ordered by needs) -> github_release.
        plan_json = self.call("release", "plan", "--json", cwd=root, env=env)
        self.assertEqual((plan_json.returncode, plan_json.stderr), (0, ""))
        data = json.loads(plan_json.stdout)
        steps = data["publish"]
        labels = [(s.get("project"), s["task"]) for s in steps]
        self.assertEqual(
            labels,
            [
                ("packages/a", "pack"),
                (None, "tag"),
                ("packages/a", "publish"),
                ("packages/b", "publish"),
                ("services/mail", "send"),
                (None, "github_release"),
            ],
        )
        idx = {label: i for i, label in enumerate(labels)}
        self.assertEqual(steps[idx[(None, "tag")]]["after"], [idx[("packages/a", "pack")]])
        self.assertEqual(steps[idx[("packages/a", "publish")]]["after"], [idx[(None, "tag")]])
        self.assertEqual(steps[idx[("packages/b", "publish")]]["after"], [idx[("packages/a", "publish")]])
        self.assertEqual(steps[idx[("services/mail", "send")]]["after"], [idx[(None, "tag")]])
        self.assertEqual(
            sorted(steps[idx[(None, "github_release")]]["after"]),
            sorted([idx[("packages/b", "publish")], idx[("services/mail", "send")]]),
        )
        # Every release task receives DEV_VERSION and substituted {version} in run.
        self.assertEqual(steps[idx[("packages/a", "pack")]]["env"]["DEV_VERSION"], "0.1.0")
        self.assertEqual(steps[idx[("packages/a", "publish")]]["env"]["DEV_VERSION"], "0.1.0")
        self.assertEqual(steps[idx[("packages/a", "publish")]]["env"]["DEV_PROJECT"], "packages/a")
        self.assertIn("pub-b:0.1.0:$DEV_VERSION", steps[idx[("packages/b", "publish")]]["run"][0][2])

        # Text plan also shows pre-tag pack before tag and publish tasks after tag.
        plan_text = self.call("release", "plan", cwd=root, env=env)
        self.assertEqual((plan_text.returncode, plan_text.stderr), (0, ""))
        self.assertLess(plan_text.stdout.index("packages/a: pack"), plan_text.stdout.index("\ntag\n"))
        self.assertLess(plan_text.stdout.index("\ntag\n"), plan_text.stdout.index("packages/a: publish"))

        # 2. `dev release publish --dry-run` runs ONLY extension publish tasks with --dry-run,
        # names missing pre-tag assets on stderr, and changes nothing.
        dry = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("fakeext ran publish --dry-run", dry.stdout)
        self.assertIn("assets not present yet", dry.stderr)
        self.assertIn("dist/bundle.tar.gz", dry.stderr)
        self.assertEqual(
            log.read_text().splitlines(),
            [f"fakeext:publish --dry-run:0.1.0:packages/a:{root / 'packages/a'}"],
        )
        self.assertEqual(self.remote_tag(bare, "v0.1.0"), "")
        self.assertIsNone(self.public_release(base, "v0.1.0"))

        # Failing extension dry-run fails `dev release publish --dry-run`.
        (base / "fail-ext").write_text("boom")
        dry_fail = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(dry_fail.returncode, 1)
        self.assertIn("packages/a: publish: dry-run failed with status 1", dry_fail.stderr)
        (base / "fail-ext").unlink()

        # 3. Direct calls of release publish tasks (including via --plan and groups) are refused,
        # and the message names preview commands too so `--plan` users never trigger a live release.
        log.unlink()
        for words in (
            ("publish",),
            ("publish", "--project", "packages/a"),
            ("publish", "--project", "packages/b", "--plan"),
            ("send", "--project", "services/mail"),
            ("all_pub",),
        ):
            with self.subTest(direct=words):
                refused = self.call(*words, cwd=root, env=env)
                self.assertEqual(refused.returncode, 2, refused.stdout + refused.stderr)
                self.assertIn("dev release publish", refused.stderr)
                self.assertIn("dev release publish --dry-run", refused.stderr)
        self.assertFalse(log.exists())

        # `dev publish --help` (multi-project) shows a usable release invocation.
        helped = self.call("publish", "--help", cwd=root, env=env)
        self.assertEqual(helped.returncode, 0, helped.stderr)
        self.assertIn("dev release publish [--dry-run]", helped.stdout)
        helped_only_release = self.call("publish", "--help", "--project", "packages/a", "--project", "packages/b", cwd=root, env=env)
        self.assertEqual(helped_only_release.returncode, 0, helped_only_release.stderr)
        self.assertIn("Example: dev release publish --dry-run", helped_only_release.stdout)

        # `services/mail: publish` is NOT its release publish task (it overrode to `send`), so direct call works.
        ordinary = self.call("publish", "--project", "services/mail", cwd=root, env=env)
        self.assertEqual(ordinary.returncode, 0, ordinary.stderr)
        self.assertEqual(log.read_text().splitlines(), ["mail-ordinary-publish"])

    # @mara verifies REQ-RELEASE-PUBLISH-TASKS
    # @mara verifies REQ-RELEASE-ARGUMENTS
    # @mara verifies REQ-PROJECT-ARGUMENTS
    def test_refuses_ambiguous_args_missing_tasks_groups_long_running_and_missing_ext(self):
        base, root, bare, tools, env = self.make_repo("refusals")
        write(root / "VERSION", "0.1.0\n")
        write(
            root / "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = { file = "VERSION", line = "{version}" }
publish = { task = "publish" }
""",
        )
        write(root / "a/dev.toml", 'format = 1\n[task.publish]\nrun = "echo a"\n')
        write(root / "b/dev.toml", 'format = 1\n[task.publish]\nrun = "echo b"\n')
        self.finish_setup(root, bare)

        # Arguments after -- refused when several projects have the publish task.
        amb = self.call("release", "publish", "--dry-run", "--", "--tag", "beta", cwd=root, env=env)
        self.assertEqual(amb.returncode, 2)
        self.assertIn("a, b", amb.stderr)

        # Neither root nor any project declares the named publish task -> refused before any change.
        self.merge_commit(root, bare, **{"dev.toml": 'format = 1\n[release]\ntag = "v{version}"\nversion = { file = "VERSION", line = "{version}" }\npublish = { task = "ship" }\n'})
        missing = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(missing.returncode, 2)
        self.assertIn("no task named ship", missing.stderr)

        # Project explicitly overriding publish = { task = "missing" } without that task -> refused.
        self.merge_commit(root, bare, **{"a/dev.toml": 'format = 1\n[release]\npublish = { task = "missing" }\n'})
        proj_miss = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(proj_miss.returncode, 2)
        self.assertIn("project a declares publish", proj_miss.stderr)

        # Commandless group as publish task -> refused.
        self.merge_commit(
            root,
            bare,
            **{
                "dev.toml": 'format = 1\n[release]\ntag = "v{version}"\nversion = { file = "VERSION", line = "{version}" }\npublish = { task = "publish" }\n',
                "a/dev.toml": 'format = 1\n[task.sub]\nrun = "true"\n[task.publish]\nneeds = ["sub"]\n',
                "b/dev.toml": 'format = 1\n[task.noop]\nrun = "true"\n',
            },
        )
        grp = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(grp.returncode, 2)
        self.assertIn("group with no commands", grp.stderr)

        # `long_running` task in release graph -> refused.
        self.merge_commit(
            root,
            bare,
            **{"a/dev.toml": 'format = 1\n[task.publish]\nrun = "true"\nweight = "long_running"\n'},
        )
        lr = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(lr.returncode, 2)
        self.assertIn("long_running", lr.stderr)

        # Missing extension binary fails with 127 BEFORE any pre-tag task or tag runs.
        marker = base / "pre-ran"
        self.merge_commit(
            root,
            bare,
            **{"a/dev.toml": f'format = 1\n[task.prep]\nrun = "touch {marker}"\n[task.publish]\nextension = "ghost"\nneeds = ["prep"]\n'},
        )
        ghost = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(ghost.returncode, 127)
        self.assertIn("cannot find the program dev-ghost", ghost.stderr)
        self.assertFalse(marker.exists())
        self.assertEqual(self.remote_tag(bare, "v0.1.0"), "")

        # Single publish task accepts `--` args, keeps `{version}` inside caller args literally,
        # substitutes `{version}` in declared run, and does NOT pass caller args to pre-tag needs.
        out_log = base / "single-args.log"
        self.merge_commit(
            root,
            bare,
            **{
                "a/dev.toml": (
                    f'format = 1\n'
                    f'[task.prep]\nrun = "sh -c \'echo prep:{{version}}:$# >> {out_log}\'"\n'
                    f'[task.publish]\nneeds = ["prep"]\nrun = "sh -c \'echo pub:{{version}}:$* >> {out_log}\' --"\n'
                )
            },
        )
        ok = self.call("release", "publish", "--", "keep-{version}", cwd=root, env=env)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(out_log.read_text().splitlines(), ["prep:0.1.0:0", "pub:0.1.0:keep-{version}"])

    # @mara verifies REQ-RELEASE-PUBLISH-TASKS
    # @mara verifies REQ-RELEASE-RESUME
    # @mara verifies REQ-RELEASE-ASSETS
    # @mara verifies REQ-RELEASE-MERGED
    def test_stop_and_resume_at_every_phase_including_parallel_partial_failure(self):
        base, root, bare, tools, env = self.make_repo("resume")
        # Enable 2 queue slots so independent publish tasks truly run side by side.
        qdir = base / "queue"
        qcfg = queue_environment(str(qdir), "slots = 2\n")
        qenv = {**env, "XDG_CONFIG_HOME": qcfg["XDG_CONFIG_HOME"], "DEV_RUNTIME_DIR": qcfg["DEV_RUNTIME_DIR"]}

        state_dir = base / "state"
        state_dir.mkdir()
        write(root / ".gitignore", "dist/\n")
        write(root / "VERSION", "0.1.0\n")

        # Pre-tag script: fails if `fail-pre` exists, dirties checkout if `dirty-pre` exists,
        # creates dist/app.tgz unless `omit-asset` exists.
        pre_script = make_exec(
            base / "pre.sh",
            f"""#!/bin/sh
set -e
echo "pre:$DEV_VERSION" >> "{state_dir}/pre.log"
if [ -e "{state_dir}/fail-pre" ]; then exit 7; fi
if [ -e "{state_dir}/dirty-pre" ]; then echo dirty > untracked.txt; fi
if [ ! -e "{state_dir}/omit-asset" ]; then
  mkdir -p dist
  echo "bundle-$DEV_VERSION" > dist/app.tgz
fi
""",
        )

        # Idempotent parallel publish scripts for A, B, and C (C needs B).
        # When `sync-b-fails` exists: A signals it started, waits for B to fail, then finishes cleanly!
        # That proves B failing does NOT kill A halfway.
        pub_a = make_exec(
            base / "pub_a.sh",
            f"""#!/bin/sh
set -e
if [ -e "{state_dir}/published-a-$DEV_VERSION" ]; then
  echo "skip-a:$DEV_VERSION" >> "{state_dir}/pub.log"
  exit 0
fi
touch "{state_dir}/a-started"
if [ -e "{state_dir}/sync-b-fails" ]; then
  i=0
  while [ ! -e "{state_dir}/b-failed" ] && [ "$i" -lt 200 ]; do
    sleep 0.02
    i=$((i + 1))
  done
  if [ ! -e "{state_dir}/b-failed" ]; then exit 99; fi
  sleep 0.05
fi
echo "pub-a:$DEV_VERSION" >> "{state_dir}/pub.log"
touch "{state_dir}/published-a-$DEV_VERSION"
""",
        )
        pub_b = make_exec(
            base / "pub_b.sh",
            f"""#!/bin/sh
set -e
if [ -e "{state_dir}/published-b-$DEV_VERSION" ]; then
  echo "skip-b:$DEV_VERSION" >> "{state_dir}/pub.log"
  exit 0
fi
if [ -e "{state_dir}/sync-b-fails" ]; then
  i=0
  while [ ! -e "{state_dir}/a-started" ] && [ "$i" -lt 200 ]; do
    sleep 0.02
    i=$((i + 1))
  done
  if [ ! -e "{state_dir}/a-started" ]; then exit 98; fi
  touch "{state_dir}/b-failed"
  exit 9
fi
if [ -e "{state_dir}/hold-b" ]; then
  touch "{state_dir}/b-held"
  sleep 10
fi
echo "pub-b:$DEV_VERSION" >> "{state_dir}/pub.log"
touch "{state_dir}/published-b-$DEV_VERSION"
""",
        )
        pub_c = make_exec(
            base / "pub_c.sh",
            f"""#!/bin/sh
set -e
if [ -e "{state_dir}/published-c-$DEV_VERSION" ]; then
  echo "skip-c:$DEV_VERSION" >> "{state_dir}/pub.log"
  exit 0
fi
echo "pub-c:$DEV_VERSION" >> "{state_dir}/pub.log"
touch "{state_dir}/published-c-$DEV_VERSION"
""",
        )

        write(
            root / "dev.toml",
            """format = 1

[release]
tag = "v{version}"
version = { file = "VERSION", line = "{version}" }
publish = { task = "publish" }
assets = ["dist/app.tgz"]
""",
        )
        write(
            root / "packages/a/dev.toml",
            f'format = 1\n[task.pack]\nrun = "{pre_script}"\ncwd = "../.."\n[task.publish]\nneeds = ["pack"]\nrun = "{pub_a}"\n',
        )
        write(
            root / "packages/b/dev.toml",
            f'format = 1\n[task.publish]\nneeds = [{{ project = "packages/a", task = "pack" }}]\nrun = "{pub_b}"\n',
        )
        write(
            root / "packages/c/dev.toml",
            f'format = 1\n[task.publish]\nneeds = [{{ project = "packages/b", task = "publish" }}]\nrun = "{pub_c}"\n',
        )
        self.finish_setup(root, bare)

        # Point 1: Pre-tag task fails -> NO tag created.
        (state_dir / "fail-pre").touch()
        r1 = self.call("release", "publish", cwd=root, env=qenv)
        self.assertEqual(r1.returncode, 7)
        self.assertEqual(self.remote_tag(bare, "v0.1.0"), "")
        self.assertIsNone(self.public_release(base, "v0.1.0"))
        (state_dir / "fail-pre").unlink()

        # Point 2: Pre-tag succeeds, but declared asset is missing -> NO tag created.
        (state_dir / "omit-asset").touch()
        r2 = self.call("release", "publish", cwd=root, env=qenv)
        self.assertEqual(r2.returncode, 1)
        self.assertIn("no file for dist/app.tgz", r2.stderr)
        self.assertEqual(self.remote_tag(bare, "v0.1.0"), "")
        (state_dir / "omit-asset").unlink()

        # Point 3: Pre-tag leaves an untracked non-ignored file -> stops BEFORE tag.
        (state_dir / "dirty-pre").touch()
        r3 = self.call("release", "publish", cwd=root, env=qenv)
        self.assertEqual(r3.returncode, 1)
        self.assertIn("uncommitted changes", r3.stderr)
        self.assertEqual(self.remote_tag(bare, "v0.1.0"), "")
        (root / "untracked.txt").unlink()
        (state_dir / "dirty-pre").unlink()

        # Point 4: Tag succeeds; A and B publish side by side; B fails with exit 9 while A is still running!
        # A MUST finish cleanly, C MUST be skipped, NO GitHub release created, and exit status is 9.
        (state_dir / "sync-b-fails").touch()
        r4 = self.call("release", "publish", cwd=root, env=qenv)
        self.assertEqual(r4.returncode, 9, r4.stdout + r4.stderr)
        self.assertIn("publishing failed for packages/b: publish", r4.stderr)
        self.assertIn("skipped packages/c: publish", r4.stderr)
        self.assertIn("packages/a: publish succeeded", r4.stderr)
        self.assertTrue((state_dir / "published-a-0.1.0").exists(), "sibling A was stopped before finishing")
        self.assertFalse((state_dir / "published-b-0.1.0").exists())
        self.assertFalse((state_dir / "published-c-0.1.0").exists())
        self.assertIsNone(self.public_release(base, "v0.1.0"))
        self.assertNotEqual(self.remote_tag(bare, "v0.1.0"), "")
        (state_dir / "sync-b-fails").unlink()

        # Point 5: Resume finishes B and C without republishing A, then fails on GitHub `show`.
        (base / "fault.json").write_text(json.dumps({"call": "show", "before": 1}))
        r5 = self.call("release", "publish", cwd=root, env=qenv)
        self.assertEqual(r5.returncode, 1)
        self.assertIsNone(self.public_release(base, "v0.1.0"))
        self.assertTrue((state_dir / "published-b-0.1.0").exists())
        self.assertTrue((state_dir / "published-c-0.1.0").exists())

        # Final resume: A, B, C all skip re-publishing (each published ONCE), GitHub release finishes!
        r6 = self.call("release", "publish", cwd=root, env=qenv)
        self.assertEqual(r6.returncode, 0, r6.stderr)
        rel = self.public_release(base, "v0.1.0")
        self.assertIsNotNone(rel)
        self.assertEqual([a["name"] for a in rel["assets"]], ["app.tgz"])
        pub_lines = (state_dir / "pub.log").read_text().splitlines()
        self.assertEqual(pub_lines.count("pub-a:0.1.0"), 1)
        self.assertEqual(pub_lines.count("pub-b:0.1.0"), 1)
        self.assertEqual(pub_lines.count("pub-c:0.1.0"), 1)

        # Point 6: Rerun after release is finished runs NO pre-tag or publish tasks.
        pre_before = (state_dir / "pre.log").read_text()
        pub_before = (state_dir / "pub.log").read_text()
        r7 = self.call("release", "publish", cwd=root, env=qenv)
        self.assertEqual(r7.returncode, 0, r7.stderr)
        self.assertIn("finished already", r7.stderr)
        self.assertEqual((state_dir / "pre.log").read_text(), pre_before)
        self.assertEqual((state_dir / "pub.log").read_text(), pub_before)

        # Point 7: SIGTERM during post-tag publish on 0.2.0 stops cleanly without creating a GitHub release,
        # and a second call finishes the release.
        self.merge_commit(root, bare, message="feat: second", VERSION="0.2.0\n")
        (state_dir / "hold-b").touch()
        proc = subprocess.Popen(
            [self.dev, "release", "publish"],
            cwd=root,
            env=qenv,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.monotonic() + 15
        while not (state_dir / "b-held").exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue((state_dir / "b-held").exists(), "publish B never started")
        proc.send_signal(signal.SIGTERM)
        _, sig_err = proc.communicate(timeout=15)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("not finished", sig_err)
        self.assertIsNone(self.public_release(base, "v0.2.0"))
        (state_dir / "hold-b").unlink()
        r8 = self.call("release", "publish", cwd=root, env=qenv)
        self.assertEqual(r8.returncode, 0, r8.stderr)
        self.assertIsNotNone(self.public_release(base, "v0.2.0"))

    # @mara verifies REQ-RELEASE-PUBLISH-TASKS
    # @mara verifies REQ-NPM-PROJECTS
    # @mara verifies REQ-NPM-PACK
    # @mara verifies REQ-NPM-PUBLISH
    def test_real_dev_npm_root_and_two_projects_end_to_end(self):
        base, root, bare, tools, env = self.make_repo("npm-mono")
        npm_state = base / "npm-state.json"
        npm_uploads = base / "npm-uploads.jsonl"
        real_npm = shutil.which("npm")
        self.assertIsNotNone(real_npm)
        make_exec(
            tools / "npm",
            NPM_WRAPPER.format(python=sys.executable, real_npm=real_npm, state=str(npm_state), uploads=str(npm_uploads)),
        )
        env["PATH"] = f"{tools}:{os.path.dirname(os.environ['DEV_NPM'])}:{env['PATH']}"

        write(root / ".gitignore", "dist/\npackages/*/dist/\n")
        write(root / "LICENSE-MIT", "MIT\n")
        write(root / "README.md", "root\n")
        write(root / "VERSION", "1.0.0\n")
        write(
            root / "dev.toml",
            """format = 1

[release]
tag = "v{version}"
version = { file = "VERSION", line = "{version}" }
publish = { task = "publish" }

[extension.npm]
license = "MIT"

[[extension.npm.package]]
name = "@me/root"
from = "."

[task.pack]
extension = "npm"

[task.publish]
extension = "npm"
needs = ["pack"]
""",
        )
        write(root / "package.json", json.dumps({"name": "@me/root", "version": "0.0.0", "main": "index.js", "files": ["index.js"]}))
        write(root / "index.js", "export default 0\n")
        for proj, pkg in (("packages/a", "@me/a"), ("packages/b", "@me/b")):
            write(
                root / f"{proj}/dev.toml",
                f"""format = 1

[[extension.npm.package]]
name = "{pkg}"
from = "."

[task.pack]
extension = "npm"

[task.publish]
extension = "npm"
needs = ["pack"]
""",
            )
            write(root / f"{proj}/package.json", json.dumps({"name": pkg, "version": "0.0.0", "main": "index.js", "files": ["index.js"]}))
            write(root / f"{proj}/index.js", "export default 1\n")
            write(root / f"{proj}/README.md", f"{pkg}\n")
        self.finish_setup(root, bare)

        # Dry-run before pack fails clearly saying tarballs were not checked (never counts as a pass)
        # and prints a working pack command with the folder to run it in (DEV_PROJECT="" at the
        # monorepo root so root packing stays scoped to root packages, and plain in project folders).
        dry_before = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(dry_before.returncode, 1)
        self.assertIn("were not checked", dry_before.stderr)
        self.assertIn(f'Run `DEV_PROJECT="" dev-npm pack 1.0.0` in {root} first.', dry_before.stderr)
        self.assertIn(f"Run `dev-npm pack 1.0.0` in {root / 'packages/a'} first.", dry_before.stderr)
        self.assertIn(f"Run `dev-npm pack 1.0.0` in {root / 'packages/b'} first.", dry_before.stderr)

        # Real `dev release publish` packs each scope separately and publishes all 3 packages once.
        ran = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertEqual([f.name for f in (root / "dist/npm").iterdir()], ["me-root-1.0.0.tgz"])
        self.assertEqual([f.name for f in (root / "packages/a/dist/npm").iterdir()], ["me-a-1.0.0.tgz"])
        self.assertEqual([f.name for f in (root / "packages/b/dist/npm").iterdir()], ["me-b-1.0.0.tgz"])
        published = json.loads(npm_state.read_text())
        self.assertEqual(sorted(published.keys()), ["@me/a", "@me/b", "@me/root"])
        uploads = [json.loads(line) for line in npm_uploads.read_text().splitlines() if line.strip()]
        self.assertEqual(
            sorted((u["name"], u["version"], u["dry_run"]) for u in uploads),
            [("@me/a", "1.0.0", False), ("@me/b", "1.0.0", False), ("@me/root", "1.0.0", False)],
        )
        self.assertIsNotNone(self.public_release(base, "v1.0.0"))

        # On a new version 1.1.0, dry-run before repacking names the exact working pack commands
        # for the stale 1.0.0 tarballs, and following those exact commands makes dry-run succeed.
        self.merge_commit(root, bare, message="feat: next", VERSION="1.1.0\n")
        dry_stale = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(dry_stale.returncode, 1)
        self.assertIn("has the version 1.0.0, not 1.1.0.", dry_stale.stderr)
        self.assertIn(f'Run `DEV_PROJECT="" dev-npm pack 1.1.0` in {root} first.', dry_stale.stderr)
        self.assertIn(f"Run `dev-npm pack 1.1.0` in {root / 'packages/a'} first.", dry_stale.stderr)
        self.assertIn(f"Run `dev-npm pack 1.1.0` in {root / 'packages/b'} first.", dry_stale.stderr)

        # Follow the exact suggested pack commands in each folder and verify dry-run now passes.
        dev_npm = shutil.which("dev-npm", path=env["PATH"])
        assert dev_npm is not None
        for cmd_cwd, extra_env in (
            (root, {"DEV_PROJECT": ""}),
            (root / "packages/a", {}),
            (root / "packages/b", {}),
        ):
            packed = subprocess.run(
                [dev_npm, "pack", "1.1.0"],
                cwd=cmd_cwd,
                env={**env, **extra_env},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(packed.returncode, 0, packed.stderr)
        npm_uploads.unlink()
        dry_after = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(dry_after.returncode, 0, dry_after.stderr)
        dry_uploads = [json.loads(line) for line in npm_uploads.read_text().splitlines() if line.strip()]
        self.assertEqual(
            sorted((u["name"], u["version"], u["dry_run"]) for u in dry_uploads),
            [("@me/a", "1.1.0", True), ("@me/b", "1.1.0", True), ("@me/root", "1.1.0", True)],
        )
        published_after = json.loads(npm_state.read_text())
        for pkg in ("@me/root", "@me/a", "@me/b"):
            self.assertNotIn("1.1.0", published_after[pkg])

        # Root extension task running with custom cwd inside a project without npm packages still
        # preserves DEV_PROJECT="" in its pack hint so running the printed command succeeds.
        ui = root / "apps/ui"
        write(ui / "dev.toml", 'format = 1\n[task.test]\nrun = "true"\n')
        root_custom_cwd = subprocess.run(
            [dev_npm, "publish", "--dry-run"],
            cwd=ui,
            env={**env, "DEV_VERSION": "1.1.0", "DEV_PROJECT": ""},
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(root_custom_cwd.returncode, 1)
        self.assertIn(f'Run `DEV_PROJECT="" dev-npm pack 1.1.0` in {ui} first.', root_custom_cwd.stderr)
        self.assertEqual(self.remote_tag(bare, "v1.1.0"), "")

    # @mara verifies REQ-RELEASE-VERSION
    # @mara verifies REQ-RELEASE-PUBLISH-TASKS
    # @mara verifies REQ-CARGO-VERSION
    # @mara verifies REQ-CARGO-PUBLISH
    def test_real_dev_cargo_version_and_publish_task_end_to_end(self):
        base, root, bare, tools, env = self.make_repo("cargo-e2e")
        cargo_reg = CargoRegistry()
        self.addCleanup(cargo_reg.close)
        npm_state = base / "npm-state.json"
        npm_uploads = base / "npm-uploads.jsonl"

        calls_log = base / "cargo-calls.jsonl"
        real_curl = shutil.which("curl")
        real_cargo = shutil.which("cargo")
        real_npm = shutil.which("npm")
        self.assertIsNotNone(real_curl)
        self.assertIsNotNone(real_cargo)
        self.assertIsNotNone(real_npm)

        make_exec(tools / "curl", CURL_WRAPPER.format(python=sys.executable, log=str(calls_log), url=cargo_reg.url, real_curl=real_curl))
        make_exec(tools / "cargo", CARGO_WRAPPER.format(python=sys.executable, log=str(calls_log), real_cargo=real_cargo))
        make_exec(
            tools / "npm",
            NPM_WRAPPER.format(python=sys.executable, real_npm=real_npm, state=str(npm_state), uploads=str(npm_uploads)),
        )

        env.update(
            PATH=os.pathsep.join([
                str(tools),
                os.path.dirname(os.environ["DEV_CARGO"]),
                os.path.dirname(os.environ["DEV_NPM"]),
                env["PATH"],
            ]),
            RUSTUP_HOME=os.environ.get("RUSTUP_HOME", os.path.expanduser("~/.rustup")),
            CARGO_HOME=str(base / "cargo-home"),
        )

        write(root / ".gitignore", "target/\npackages/*/dist/\n")
        write(root / "LICENSE-MIT", "MIT\n")
        write(
            root / "dev.toml",
            """format = 1

[release]
tag = "v{version}"
version = { extension = "cargo" }
publish = { task = "publish" }

[extension.npm]
license = "MIT"

[task.publish]
extension = "cargo"
""",
        )
        write(
            root / "Cargo.toml",
            """[package]
name = "demo-cargo-release"
version = "0.1.0"
edition = "2021"
license = "MIT"
description = "demo"
""",
        )
        write(root / "src/lib.rs", "pub fn ok() -> u32 { 1 }\n")
        write(
            root / "packages/web/dev.toml",
            """format = 1

[[extension.npm.package]]
name = "@me/web"
from = "."

[task.pack]
extension = "npm"

[task.publish]
extension = "npm"
needs = ["pack"]
""",
        )
        write(root / "packages/web/package.json", json.dumps({"name": "@me/web", "version": "0.0.0", "main": "index.js", "files": ["index.js"]}))
        write(root / "packages/web/index.js", "export default 1\n")
        write(root / "packages/web/README.md", "web\n")
        self.finish_setup(root, bare)

        # 1. `dev release apply` writes 0.2.0 via `dev-cargo version 0.2.0` after a feat commit.
        self.merge_commit(root, bare, message="feat: ready")
        plan = self.call("release", "plan", "--version", "0.2.0", cwd=root, env=env)
        self.assertEqual((plan.returncode, plan.stderr), (0, ""))
        self.assertIn("dev-cargo version 0.2.0", plan.stdout)
        self.assertIn("dev-cargo publish", plan.stdout)
        self.assertIn("dev-npm pack", plan.stdout)
        self.assertIn("dev-npm publish", plan.stdout)

        applied = self.call("release", "apply", "--version", "0.2.0", cwd=root, env=env)
        self.assertEqual((applied.returncode, applied.stderr), (0, ""))
        self.assertIn('version = "0.2.0"', (root / "Cargo.toml").read_text())
        self.merge_commit(root, bare, message="chore: release 0.2.0")

        # 2. After packing web, `dev release publish --dry-run` calls BOTH `dev-cargo publish --dry-run`
        # and `dev-npm publish --dry-run` with DEV_VERSION=0.2.0 and changes nothing.
        packed = self.call("pack", cwd=root, env={**env, "DEV_VERSION": "0.2.0"})
        self.assertEqual(packed.returncode, 0, packed.stderr)
        dry = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        calls = [json.loads(line) for line in calls_log.read_text().splitlines() if line.strip()]
        cargo_pubs = [c for c in calls if c["cmd"] == "cargo" and c["argv"][:1] == ["publish"]]
        self.assertEqual(len(cargo_pubs), 1)
        self.assertIn("--dry-run", cargo_pubs[0]["argv"])
        self.assertEqual(cargo_pubs[0]["dev_version"], "0.2.0")
        self.assertEqual(self.remote_tag(bare, "v0.2.0"), "")
        self.assertFalse(npm_state.exists())

        # 3. Real `dev release publish` publishes BOTH Cargo crate and npm package, plus GitHub release!
        calls_log.unlink()
        pub = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(pub.returncode, 0, pub.stdout + pub.stderr)
        calls2 = [json.loads(line) for line in calls_log.read_text().splitlines() if line.strip()]
        cargo_pubs2 = [c for c in calls2 if c["cmd"] == "cargo" and c["argv"][:1] == ["publish"]]
        self.assertEqual(len(cargo_pubs2), 1)
        self.assertNotIn("--dry-run", cargo_pubs2[0]["argv"])
        self.assertEqual(cargo_pubs2[0]["dev_version"], "0.2.0")
        self.assertIn("0.2.0", json.loads(npm_state.read_text())["@me/web"])
        self.assertIsNotNone(self.public_release(base, "v0.2.0"))

    # @mara verifies REQ-RELEASE-PUBLISH-TASKS
    # @mara verifies REQ-RELEASE-MERGED
    # @mara verifies REQ-RELEASE-PUBLISH-DRY-RUN
    # @mara verifies REQ-RELEASE-ASSETS
    def test_review_hardening_variants_queue_toctou_forwarded_flags_finished_and_assets(self):
        base, root, bare, tools, env = self.make_repo("hardening")
        ext_log = base / "ext.log"
        make_exec(
            tools / "dev-fakeext",
            f"#!/bin/sh\necho \"$*:$DEV_VERSION\" >> \"{ext_log}\"\n",
        )
        write(root / ".gitignore", "dist/\n")
        write(root / "VERSION", "0.1.0\n")
        write(root / "dist/NAME", "real asset named NAME\n")
        write(
            root / "dev.toml",
            """format = 1

[release]
tag = "v{version}"
version = { file = "VERSION", line = "{version}" }
publish = { task = "publish" }
assets = ["dist/future.zip", "dist/NAME"]
""",
        )
        write(
            root / "a/dev.toml",
            """format = 1

[task.pack]
run = "true"

[task.publish]
extension = "fakeext"
needs = ["pack"]

[task.publish.variant.beta]
args = ["--beta"]
""",
        )
        write(
            root / "b/dev.toml",
            """format = 1

[task.publish]
needs = [{ project = "a", task = "publish", variant = "beta" }]
run = "true"
""",
        )
        self.finish_setup(root, bare)

        # 1. Publish variant `a: publish --variant beta` stays AFTER `tag` (never in pre-tag!)
        # and is checked by `dev release publish --dry-run`.
        plan_json = json.loads(self.call("release", "plan", "--json", cwd=root, env=env).stdout)
        labels = [(s.get("project"), s["task"], s.get("variant")) for s in plan_json["publish"]]
        tag_pos = labels.index((None, "tag", None))
        beta_pos = labels.index(("a", "publish", "beta"))
        self.assertGreater(beta_pos, tag_pos, f"publish variant ran before tag: {labels}")

        # 2. Missing asset placeholder `dist/future.zip` does NOT collide with real file `dist/NAME`.
        dry = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertIn("dist/future.zip", dry.stderr)
        lines = ext_log.read_text().splitlines()
        self.assertIn("publish --dry-run:0.1.0", lines)
        self.assertIn("publish --beta --dry-run:0.1.0", lines)

        # 3. Dry-run refuses when the checkout commit changes during preflight, without running the extension.
        ext_log.unlink()
        (base / "fault.json").write_text(json.dumps({
            "call": "name",
            "run": f"git -C '{root}' -c user.name=t -c user.email=t@example.invalid commit -q --allow-empty -m 'fix: drift'",
        }))
        dry_drift = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(dry_drift.returncode, 1)
        self.assertIn("checkout is now at the commit", dry_drift.stderr)
        self.assertFalse(ext_log.exists(), "extension ran after commit drifted")
        git("reset", "-q", "--hard", "HEAD~1", cwd=root)

        # 4. Forwarded `--dry-run`, `--help`, `--version` to an extension publish task are refused.
        self.merge_commit(
            root,
            bare,
            **{
                "dev.toml": 'format = 1\n[release]\ntag = "v{version}"\nversion = { file = "VERSION", line = "{version}" }\npublish = { task = "publish" }\n',
                "b/dev.toml": 'format = 1\n[task.noop]\nrun = "true"\n',
            },
        )
        for bad_flag in ("--dry-run", "--help", "-h", "--version", "-V"):
            with self.subTest(bad_flag=bad_flag):
                refused = self.call("release", "publish", "--", bad_flag, cwd=root, env=env)
                self.assertEqual(refused.returncode, 2, refused.stdout + refused.stderr)
                self.assertEqual(self.remote_tag(bare, "v0.1.0"), "")

        # 5. Queued publish task re-checks checkout AFTER acquiring its queue slot (eliminates TOCTOU).
        self.merge_commit(
            root,
            bare,
            **{
                "a/dev.toml": f'format = 1\n[task.publish]\nrun = "sh -c \'echo RAN >> {ext_log}\'"\n',
            },
        )
        qdir = base / "q-toctou"
        qcfg = queue_environment(str(qdir), "slots = 1\n")
        qenv = {**env, "XDG_CONFIG_HOME": qcfg["XDG_CONFIG_HOME"], "DEV_RUNTIME_DIR": qcfg["DEV_RUNTIME_DIR"]}
        holder_ready = base / "holder-ready"
        holder_release = base / "holder-release"
        holder = subprocess.Popen(
            [self.dev, "exec", "sh", "-c", f'touch "{holder_ready}"; while [ ! -e "{holder_release}" ]; do sleep 0.02; done'],
            cwd=root,
            env=qenv,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            deadline = time.monotonic() + 10
            while not holder_ready.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(holder_ready.exists(), "slot holder did not start")
            pub = subprocess.Popen(
                [self.dev, "release", "publish"],
                cwd=root,
                env=qenv,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            # Wait until the publisher's waiting ('W') ticket actually appears in the queue directory
            # (proving reserve + check_same already finished and it is blocked in share()).
            qstate = pathlib.Path(qcfg["DEV_RUNTIME_DIR"], "queue")
            deadline = time.monotonic() + 10
            waiting = False
            while time.monotonic() < deadline:
                if qstate.exists() and any(
                    p.name[0].isdigit() and p.read_bytes().startswith(b"W")
                    for p in qstate.iterdir()
                ):
                    waiting = True
                    break
                time.sleep(0.02)
            self.assertTrue(waiting, "publisher did not enter queue wait")
            # Dirty the checkout WHILE the publish task is waiting in the queue, then release the slot!
            write(root / "dirty-while-queued.txt", "changed\n")
            holder_release.touch()
            _, pub_err = pub.communicate(timeout=15)
            self.assertEqual(pub.returncode, 1, pub_err)
            self.assertIn("uncommitted changes", pub_err)
            self.assertFalse(ext_log.exists(), "queued publish task ran on dirty checkout")
        finally:
            holder_release.touch()
            holder.wait(timeout=10)
            (root / "dirty-while-queued.txt").unlink(missing_ok=True)

        # Clean up and finish 0.1.0, then remove the last publish task in a later commit:
        # `dev release publish` must still report finished and exit 0!
        ok = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.merge_commit(root, bare, **{"a/dev.toml": 'format = 1\n[task.noop]\nrun = "true"\n'})
        already = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(already.returncode, 0, already.stderr)
        self.assertIn("finished already", already.stderr)
        already_dry = self.call("release", "publish", "--dry-run", cwd=root, env=env)
        self.assertEqual(already_dry.returncode, 0, already_dry.stderr)
        self.assertIn("finished already", already_dry.stderr)

        # 6. Sparse checkout omitting a tracked project dev.toml is refused before publishing.
        self.merge_commit(
            root,
            bare,
            message="feat: sparse test",
            VERSION="0.2.0\n",
            **{
                "a/dev.toml": 'format = 1\n[task.publish]\nrun = "true"\n',
                "b/dev.toml": 'format = 1\n[task.publish]\nrun = "true"\n',
            },
        )
        sparse = base / "sparse"
        git("clone", "-q", "--no-checkout", str(bare), str(sparse))
        git("remote", "set-url", "origin", "git@github.com:o/r.git", cwd=sparse)
        git("sparse-checkout", "init", "--cone", cwd=sparse)
        git("sparse-checkout", "set", "a", cwd=sparse)
        git("checkout", "-q", "main", cwd=sparse)
        self.assertFalse((sparse / "b/dev.toml").exists())
        refused_sparse_plan = self.call("release", "plan", cwd=sparse, env=env)
        self.assertEqual(refused_sparse_plan.returncode, 2, refused_sparse_plan.stdout + refused_sparse_plan.stderr)
        self.assertIn("sparse checkout omits b/dev.toml", refused_sparse_plan.stderr)
        refused_sparse = self.call("release", "publish", "--dry-run", cwd=sparse, env=env)
        self.assertEqual(refused_sparse.returncode, 2, refused_sparse.stdout + refused_sparse.stderr)
        self.assertIn("sparse checkout omits b/dev.toml", refused_sparse.stderr)

        # 7. Legacy multi-command `[release].publish` creating a file in command 1 still succeeds in command 2.
        self.merge_commit(
            root,
            bare,
            message="feat: legacy multi",
            VERSION="0.3.0\n",
            **{
                "dev.toml": (
                    'format = 1\n[release]\ntag = "v{version}"\n'
                    'version = { file = "VERSION", line = "{version}" }\n'
                    'publish = ["sh -c \'echo hi > legacy.tmp\'", "sh -c \'test -f legacy.tmp && rm legacy.tmp\'"]\n'
                ),
                "a/dev.toml": 'format = 1\n[task.noop]\nrun = "true"\n',
                "b/dev.toml": 'format = 1\n[task.noop]\nrun = "true"\n',
            },
        )
        legacy_ok = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(legacy_ok.returncode, 0, legacy_ok.stdout + legacy_ok.stderr)

    # @mara verifies REQ-CARGO-VERSION
    # @mara verifies REQ-CARGO-PUBLISH
    # @mara verifies REQ-RELEASE-OWN-VERSION
    def test_cargo_workspace_with_own_release_member_end_to_end(self):
        base, root, bare, tools, env = self.make_repo("cargo-ws-own")
        cargo_reg = CargoRegistry()
        self.addCleanup(cargo_reg.close)
        calls_log = base / "cargo-calls.jsonl"
        real_curl = shutil.which("curl")
        real_cargo = shutil.which("cargo")
        self.assertIsNotNone(real_curl)
        self.assertIsNotNone(real_cargo)

        make_exec(tools / "curl", CURL_WRAPPER.format(python=sys.executable, log=str(calls_log), url=cargo_reg.url, real_curl=real_curl))
        make_exec(tools / "cargo", CARGO_WRAPPER.format(python=sys.executable, log=str(calls_log), real_cargo=real_cargo))
        env.update(
            PATH=os.pathsep.join([str(tools), os.path.dirname(os.environ["DEV_CARGO"]), env["PATH"]]),
            RUSTUP_HOME=os.environ.get("RUSTUP_HOME", os.path.expanduser("~/.rustup")),
            CARGO_HOME=str(base / "cargo-home"),
        )

        write(
            root / "Cargo.toml",
            """[workspace]
resolver = "2"
members = ["crates/*"]

[workspace.package]
version = "1.0.0"
edition = "2021"
license = "MIT"
""",
        )
        write(
            root / "crates/cli/Cargo.toml",
            """[package]
name = "ws-cli"
version.workspace = true
edition.workspace = true
license.workspace = true

[dependencies]
ws-engine = { path = "../engine", version = "0.3.0" }
""",
        )
        write(root / "crates/cli/src/lib.rs", "pub fn cli() -> u32 { ws_engine::v() }\n")
        write(
            root / "crates/engine/Cargo.toml",
            """[package]
name = "ws-engine"
version = "0.3.0"
edition = "2021"
license = "MIT"
""",
        )
        write(root / "crates/engine/src/lib.rs", "pub fn v() -> u32 { 1 }\n")
        write(
            root / "dev.toml",
            """format = 1

[release]
tag = "v{version}"
version = { extension = "cargo" }
publish = { task = "publish" }

[task.publish]
extension = "cargo"
needs = [{ project = "crates/engine", task = "publish" }]
""",
        )
        write(
            root / "crates/engine/dev.toml",
            """format = 1

[release]
tag = "engine-v{version}"

[task.publish]
extension = "cargo"
""",
        )
        subprocess.run([real_cargo, "generate-lockfile", "--offline"], cwd=root, env=env, check=True, capture_output=True)
        self.finish_setup(root, bare, message="feat: initial workspace")
        for tag in ("v1.0.0", "engine-v0.3.0"):
            git("tag", tag, cwd=root)
            git("push", "-q", str(bare), f"refs/tags/{tag}", cwd=root)

        # Separate commits in root (cli) and crates/engine.
        self.merge_commit(root, bare, message="feat: cli feature", **{"crates/cli/src/lib.rs": "pub fn cli() -> u32 { ws_engine::v() + 1 }\n"})
        self.merge_commit(root, bare, message="fix: engine bugfix", **{"crates/engine/src/lib.rs": "pub fn v() -> u32 { 2 }\n"})

        # 1. `dev release plan` at the root plans BOTH releases without complaining about disagreeing versions.
        planned = self.call("release", "plan", "--json", cwd=root, env=env)
        self.assertEqual(planned.returncode, 0, planned.stdout + planned.stderr)
        data = json.loads(planned.stdout)
        by_tag = {r["pattern"]: r for r in data["releases"]}
        self.assertEqual(by_tag["v{version}"]["current"], "1.0.0")
        self.assertEqual(by_tag["v{version}"]["next"], "1.1.0")
        self.assertEqual(by_tag["engine-v{version}"]["current"], "0.3.0")
        self.assertEqual(by_tag["engine-v{version}"]["next"], "0.3.1")

        # 2. `dev release apply --root` bumps root to 1.1.0, leaves engine at 0.3.0, keeps Cargo.lock valid.
        applied_root = self.call("release", "apply", "--root", cwd=root, env=env)
        self.assertEqual(applied_root.returncode, 0, applied_root.stdout + applied_root.stderr)
        self.assertIn('version = "1.1.0"', (root / "Cargo.toml").read_text())
        self.assertIn('version = "0.3.0"', (root / "crates/engine/Cargo.toml").read_text())
        lock_after_root = (root / "Cargo.lock").read_text()
        self.assertIn('name = "ws-cli"\nversion = "1.1.0"', lock_after_root)
        self.assertIn('name = "ws-engine"\nversion = "0.3.0"', lock_after_root)
        locked1 = subprocess.run([real_cargo, "metadata", "--locked", "--offline", "--format-version", "1"], cwd=root, env=env, capture_output=True, text=True)
        self.assertEqual(locked1.returncode, 0, locked1.stderr)

        # 3. `dev release apply --project crates/engine` bumps engine 0.3.0 -> 0.3.1 (compatible with "0.3.0"),
        # updates root Cargo.lock, and leaves crates/cli/Cargo.toml untouched.
        cli_before = (root / "crates/cli/Cargo.toml").read_text()
        applied_eng = self.call("release", "apply", "--project", "crates/engine", cwd=root, env=env)
        self.assertEqual(applied_eng.returncode, 0, applied_eng.stdout + applied_eng.stderr)
        self.assertIn('version = "0.3.1"', (root / "crates/engine/Cargo.toml").read_text())
        self.assertEqual((root / "crates/cli/Cargo.toml").read_text(), cli_before)
        self.assertIn('name = "ws-engine"\nversion = "0.3.1"', (root / "Cargo.lock").read_text())
        locked2 = subprocess.run([real_cargo, "metadata", "--locked", "--offline", "--format-version", "1"], cwd=root, env=env, capture_output=True, text=True)
        self.assertEqual(locked2.returncode, 0, locked2.stderr)

        # 4. Breaking engine bump 0.3.1 -> 0.4.0 updates incompatible requirement in crates/cli/Cargo.toml
        # so Cargo can still resolve the workspace.
        applied_break = self.call("release", "apply", "--project", "crates/engine", "--version", "0.4.0", cwd=root, env=env)
        self.assertEqual(applied_break.returncode, 0, applied_break.stdout + applied_break.stderr)
        self.assertIn('version = "0.4.0"', (root / "crates/engine/Cargo.toml").read_text())
        self.assertIn('ws-engine = { path = "../engine", version = "0.4.0" }', (root / "crates/cli/Cargo.toml").read_text())
        self.assertIn('name = "ws-engine"\nversion = "0.4.0"', (root / "Cargo.lock").read_text())
        locked3 = subprocess.run([real_cargo, "metadata", "--locked", "--offline", "--format-version", "1"], cwd=root, env=env, capture_output=True, text=True)
        self.assertEqual(locked3.returncode, 0, locked3.stderr)

        # 5. Commit and run `dev release publish`: engine publishes first (via needs) with ONLY ws-engine@0.4.0,
        # then root publishes with ONLY ws-cli@1.1.0.
        git("add", "-A", cwd=root)
        git("commit", "-q", "-m", "chore: release 1.1.0 and engine 0.4.0", cwd=root)
        git("push", "-q", str(bare), "HEAD:refs/heads/main", cwd=root)
        calls_log.unlink(missing_ok=True)
        published = self.call("release", "publish", cwd=root, env=env)
        self.assertEqual(published.returncode, 0, published.stdout + published.stderr)
        pub_calls = [
            json.loads(line)
            for line in calls_log.read_text().splitlines()
            if line.strip() and json.loads(line)["cmd"] == "cargo" and json.loads(line)["argv"][:1] == ["publish"]
        ]
        self.assertEqual(len(pub_calls), 2, pub_calls)
        self.assertIn("ws-engine@0.4.0", pub_calls[0]["argv"])
        self.assertNotIn("ws-cli@1.1.0", pub_calls[0]["argv"])
        self.assertIn("ws-cli@1.1.0", pub_calls[1]["argv"])
        self.assertNotIn("ws-engine@0.4.0", pub_calls[1]["argv"])
        self.assertIsNotNone(self.public_release(base, "engine-v0.4.0"))
        self.assertIsNotNone(self.public_release(base, "v1.1.0"))

        # 6. An excluded member that mistakenly inherits `version.workspace = true` (under `[package]` or
        # legacy `[project]`) is refused cleanly.
        for header in ("[package]", "[project]"):
            write(
                root / "crates/engine/Cargo.toml",
                f'{header}\nname = "ws-engine"\nversion.workspace = true\nedition = "2021"\nlicense = "MIT"\n',
            )
            bad_inherit = subprocess.run([os.environ["DEV_CARGO"], "version"], cwd=root, env=env, capture_output=True, text=True, timeout=30)
            self.assertNotEqual(bad_inherit.returncode, 0, header)
            self.assertIn("belongs to another release, so it cannot use version.workspace = true", bad_inherit.stderr)

        # 7. Two sibling project crates sharing the SAME release tag raise their inter-crate path+version dep
        # on a compatible minor bump (not treated as another release).
        base2, root2, bare2, _, env2 = self.make_repo("cargo-shared-tag")
        env2.update(
            PATH=os.pathsep.join([str(tools), os.path.dirname(os.environ["DEV_CARGO"]), env2["PATH"]]),
            RUSTUP_HOME=os.environ.get("RUSTUP_HOME", os.path.expanduser("~/.rustup")),
            CARGO_HOME=str(base2 / "cargo-home"),
        )
        write(
            root2 / "Cargo.toml",
            """[package]
name = "root-other"
version = "0.5.0"
edition = "2021"

[dependencies]
shared-a = { path = "a", version = "1.0.0" }

[workspace]
resolver = "2"
members = ["a", "b"]

[workspace.dependencies]
shared-a = { path = "a", version = "1.0.0" }
other-alias = { package = "shared-a", path = "a", version = "1.0.0" }
""",
        )
        write(root2 / "src/lib.rs", "pub fn r() -> u32 { shared_a::a() }\n")
        write(root2 / "a/Cargo.toml", '[package]\nname = "shared-a"\nversion = "1.0.0"\nedition = "2021"\n')
        write(root2 / "a/src/lib.rs", "pub fn a() -> u32 { 1 }\n")
        write(
            root2 / "b/Cargo.toml",
            '[package]\nname = "shared-b"\nversion = "1.0.0"\nedition = "2021"\n\n[dependencies]\nshared-a.workspace = true\n\n[dev-dependencies]\nshared-a = { path = "../a", version = "1.0.0" }\n',
        )
        write(root2 / "b/src/lib.rs", "pub fn b() -> u32 { shared_a::a() }\n")
        write(root2 / "dev.toml", 'format = 1\n[release]\nversion = { extension = "cargo" }\n')
        write(root2 / "a/dev.toml", 'format = 1\n[release]\ntag = "lib-v{version}"\n')
        write(root2 / "b/dev.toml", 'format = 1\n[release]\ntag = "lib-v{version}"\n')
        subprocess.run([real_cargo, "generate-lockfile", "--offline"], cwd=root2, env=env2, check=True, capture_output=True)
        self.finish_setup(root2, bare2, message="feat: shared tag init")
        git("tag", "lib-v1.0.0", cwd=root2)
        git("push", "-q", str(bare2), "refs/tags/lib-v1.0.0", cwd=root2)
        self.merge_commit(root2, bare2, message="feat: bump shared release", **{"a/src/lib.rs": "pub fn a() -> u32 { 2 }\n"})
        applied_shared = self.call("release", "apply", "--project", "a", cwd=root2, env=env2)
        self.assertEqual(applied_shared.returncode, 0, applied_shared.stdout + applied_shared.stderr)
        self.assertIn('version = "1.1.0"', (root2 / "a/Cargo.toml").read_text())
        self.assertIn('version = "1.1.0"', (root2 / "b/Cargo.toml").read_text())
        root2_manifest = (root2 / "Cargo.toml").read_text()
        self.assertIn('[dependencies]\nshared-a = { path = "a", version = "1.0.0" }', root2_manifest)
        self.assertIn('shared-a = { path = "a", version = "1.1.0" }', root2_manifest)
        self.assertIn('other-alias = { package = "shared-a", path = "a", version = "1.0.0" }', root2_manifest)
        self.assertIn('shared-a = { path = "../a", version = "1.1.0" }', (root2 / "b/Cargo.toml").read_text())
        locked_shared = subprocess.run([real_cargo, "metadata", "--locked", "--offline", "--format-version", "1"], cwd=root2, env=env2, capture_output=True, text=True)
        self.assertEqual(locked_shared.returncode, 0, locked_shared.stderr)

        # 8. Single-member virtual workspace with distinct root and member tags keeps root's compatible
        # [workspace.dependencies] requirement untouched on a compatible bump.
        base3, root3, bare3, _, env3 = self.make_repo("cargo-one-member")
        env3.update(
            PATH=os.pathsep.join([str(tools), os.path.dirname(os.environ["DEV_CARGO"]), env3["PATH"]]),
            RUSTUP_HOME=os.environ.get("RUSTUP_HOME", os.path.expanduser("~/.rustup")),
            CARGO_HOME=str(base3 / "cargo-home"),
        )
        write(
            root3 / "Cargo.toml",
            '[workspace]\nresolver = "2"\nmembers = ["a"]\n\n[workspace.dependencies]\nsolo-a = { path = "a", version = "1.0.0" }\n',
        )
        write(root3 / "a/Cargo.toml", '[package]\nname = "solo-a"\nversion = "1.0.0"\nedition = "2021"\n')
        write(root3 / "a/src/lib.rs", "pub fn a() -> u32 { 1 }\n")
        write(root3 / "VERSION", "0.1.0\n")
        write(root3 / "dev.toml", 'format = 1\n[release]\ntag = "v{version}"\nversion = { file = "VERSION", line = "{version}" }\n')
        write(root3 / "a/dev.toml", 'format = 1\n[release]\ntag = "a-v{version}"\nversion = { extension = "cargo" }\n')
        subprocess.run([real_cargo, "generate-lockfile", "--offline"], cwd=root3, env=env3, check=True, capture_output=True)
        self.finish_setup(root3, bare3, message="feat: solo init")
        git("tag", "a-v1.0.0", cwd=root3)
        git("push", "-q", str(bare3), "refs/tags/a-v1.0.0", cwd=root3)
        self.merge_commit(root3, bare3, message="feat: bump solo", **{"a/src/lib.rs": "pub fn a() -> u32 { 2 }\n"})
        applied_solo = self.call("release", "apply", "--project", "a", cwd=root3, env=env3)
        self.assertEqual(applied_solo.returncode, 0, applied_solo.stdout + applied_solo.stderr)
        self.assertIn('version = "1.1.0"', (root3 / "a/Cargo.toml").read_text())
        self.assertIn('solo-a = { path = "a", version = "1.0.0" }', (root3 / "Cargo.toml").read_text())
