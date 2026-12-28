"""Checks multi-release grouping, folder-based commit filtering, and `dev release plan`."""
import json
import os
import pathlib
import signal
import subprocess

from support import DevTest, commit, git


def write_file(rel, text):
    path = pathlib.Path(rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


class ReleaseGroupsPlan(DevTest):
    def setUp(self):
        self.base = os.path.realpath(self.dir.name)
        self.root = os.path.join(self.base, "repo")
        os.makedirs(self.root)
        os.chdir(self.root)
        git("init", "-q")

    def plan_json(self, *words, cwd=None):
        ran = self.call("release", "plan", "--json", *words, cwd=cwd)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""), ran.stdout + ran.stderr)
        return json.loads(ran.stdout)

    def refused(self, *words, status=2, cwd=None):
        ran = self.call("release", *words, cwd=cwd)
        self.assertEqual((ran.returncode, ran.stdout), (status, ""), ran.stderr)
        return ran.stderr

    # @mara verifies REQ-RELEASE-OWN-VERSION
    # @mara verifies REQ-RELEASE-DEFAULTS
    # @mara verifies ADR-RELEASE-TAG-GROUPS
    # @mara verifies ADR-RELEASE-FOLDER-ONLY
    def test_multi_release_plan_filters_commits_by_nearest_folder(self):
        write_file(
            "dev.toml",
            """format = 1

[release]
tag = "v{version}"
version = { file = "VERSION", line = "{version}" }
assets = ["dist/root.bin"]
""",
        )
        write_file("VERSION", "1.0.0\n")
        write_file("crates/engine/dev.toml", 'format = 1\n[release]\ntag = "engine-v{version}"\nassets = ["out/engine.bin"]\n')
        write_file("crates/engine/VERSION", "2.0.0\n")
        write_file("crates/engine-macros/dev.toml", 'format = 1\n[release]\ntag = "engine-v{version}"\n')
        write_file("crates/engine-macros/VERSION", "2.0.0\n")
        # Nested project without a tag belongs to the root release, not crates/engine.
        write_file("crates/engine/sub/dev.toml", 'format = 1\n[task]\nt = "true"\n')
        write_file("packages/web/dev.toml", 'format = 1\n[task]\nt = "true"\n')
        commit("chore: init")
        git("tag", "v1.0.0")
        git("tag", "engine-v2.0.0")

        # Enable diff.relative=true to verify dev ignores it when computing folder ownership.
        git("config", "diff.relative", "true")

        # 1. Commit touching only crates/engine bumps only engine.
        write_file("crates/engine/lib.rs", "pub fn a() {}\n")
        eng_hash = commit("feat: engine api")[:7]

        # 2. Commit touching nested crates/engine/sub counts only for root, not engine.
        write_file("crates/engine/sub/lib.rs", "pub fn sub() {}\n")
        sub_hash = commit("fix: nested sub")[:7]

        data = self.plan_json()
        self.assertIn("releases", data)
        by_pattern = {r["pattern"]: r for r in data["releases"]}
        self.assertEqual(list(by_pattern.keys()), ["v{version}", "engine-v{version}"])

        root_rel = by_pattern["v{version}"]
        self.assertEqual(root_rel["root"], True)
        self.assertEqual(root_rel["projects"], ["crates/engine/sub", "packages/web"])
        self.assertEqual(root_rel["next"], "1.0.1")
        self.assertEqual(root_rel["latest"], True)
        self.assertIn(f"- nested sub ({sub_hash})", root_rel["notes"])
        self.assertNotIn("engine api", root_rel["notes"])

        eng_rel = by_pattern["engine-v{version}"]
        self.assertEqual(eng_rel["root"], False)
        self.assertEqual(eng_rel["projects"], ["crates/engine", "crates/engine-macros"])
        self.assertEqual(eng_rel["next"], "2.1.0")
        self.assertEqual(eng_rel["latest"], False)
        self.assertIn(f"- engine api ({eng_hash})", eng_rel["notes"])
        self.assertNotIn("nested sub", eng_rel["notes"])
        self.assertEqual(
            eng_rel["write_files"],
            [
                {"file": "crates/engine/VERSION", "from": "2.0.0", "to": "2.1.0"},
                {"file": "crates/engine-macros/VERSION", "from": "2.0.0", "to": "2.1.0"},
            ],
        )
        # Engine GitHub release must have make_latest=false.
        gh_words = eng_rel["publish"][-1]["run"][-1]
        self.assertIn("make_latest=false", gh_words)
        self.assertIn("crates/engine/out/engine.bin", eng_rel["publish"][-1]["run"][1])

        # 3. Shared lockfile commit touching Cargo.lock + crates/engine counts for both (ADR-RELEASE-FOLDER-ONLY).
        write_file("Cargo.lock", "v = 2\n")
        write_file("crates/engine/VERSION", "2.0.0\n")
        write_file("crates/engine/lock.txt", "1\n")
        lock_hash = commit("chore: update lockfile")[:7]

        # 4. File moved from packages/web to crates/engine counts for both releases.
        write_file("packages/web/moved.txt", "hello\n")
        commit("chore: add moved")
        git("mv", "packages/web/moved.txt", "crates/engine/moved.txt")
        move_hash = commit("feat!: move across releases")[:7]

        after = {r["pattern"]: r for r in self.plan_json()["releases"]}
        self.assertEqual(after["v{version}"]["next"], "2.0.0")
        self.assertEqual(after["engine-v{version}"]["next"], "3.0.0")
        for pat in ("v{version}", "engine-v{version}"):
            self.assertIn(f"({lock_hash})", after[pat]["notes"])
            self.assertIn(f"({move_hash})", after[pat]["notes"])

        # Text output names every release and every project sharing it.
        text = self.call("release", "plan")
        self.assertEqual((text.returncode, text.stderr), (0, ""))
        self.assertIn("release v{version} (root, crates/engine/sub, packages/web)\n", text.stdout)
        self.assertIn("release engine-v{version} (crates/engine, crates/engine-macros)\n", text.stdout)

    # @mara verifies REQ-RELEASE-OWN-VERSION
    def test_selection_by_project_root_and_folder_and_override_guards(self):
        write_file("dev.toml", 'format = 1\n[release]\ntag = "v{version}"\nversion = { file = "VERSION", line = "{version}" }\n')
        write_file("VERSION", "1.0.0\n")
        write_file("a/dev.toml", 'format = 1\n[release]\ntag = "ab-v{version}"\n')
        write_file("a/VERSION", "0.2.0\n")
        write_file("b/dev.toml", 'format = 1\n[release]\ntag = "ab-v{version}"\n')
        write_file("b/VERSION", "0.2.0\n")
        commit("chore: init")
        git("tag", "v1.0.0")
        git("tag", "ab-v0.2.0")
        write_file("root.txt", "1\n")
        commit("fix: root")
        write_file("a/f.txt", "1\n")
        commit("feat: a")

        # --version and --pre are refused when several releases are selected.
        self.assertIn("need one release", self.refused("plan", "--pre", "rc"))
        self.assertIn("need one release", self.refused("plan", "--version", "9.0.0"))

        # Selecting a and b selects their one shared release, so --pre succeeds and names both.
        both = self.plan_json("--project", "a", "--project", "b", "--pre", "rc")
        self.assertEqual(len(both["releases"]), 1)
        self.assertEqual(both["releases"][0]["projects"], ["a", "b"])
        self.assertEqual(both["releases"][0]["next"], "0.2.1-rc.1")

        # Inside b/, plan works on ab-v{version} and names both a and b.
        in_b = self.plan_json("--version", "0.3.0", cwd=os.path.join(self.root, "b"))
        self.assertEqual(len(in_b["releases"]), 1)
        self.assertEqual(in_b["releases"][0]["projects"], ["a", "b"])
        self.assertEqual(in_b["releases"][0]["next"], "0.3.0")

        # --root selects only the root release.
        only_root = self.plan_json("--root")
        self.assertEqual([r["pattern"] for r in only_root["releases"]], ["v{version}"])

    # @mara verifies REQ-RELEASE-OWN-VERSION
    # @mara verifies REQ-RELEASE-DEFAULTS
    def test_root_without_tag_defaults_and_latest_flag(self):
        write_file("dev.toml", 'format = 1\n[release]\nversion = { file = "VERSION", line = "{version}" }\n')
        write_file("a/dev.toml", 'format = 1\n[release]\ntag = "a-v{version}"\nlatest = true\n')
        write_file("a/VERSION", "1.0.0\n")
        write_file("b/dev.toml", 'format = 1\n[release]\ntag = "b-v{version}"\n')
        write_file("b/VERSION", "1.0.0\n")
        write_file("tools/dev.toml", 'format = 1\n[task]\nt = "true"\n')
        commit("chore: init")
        git("tag", "a-v1.0.0")
        git("tag", "b-v1.0.0")

        # Commits touching only root or unreleased project tools/ trigger neither a nor b.
        write_file("README.md", "docs\n")
        write_file("tools/x.txt", "1\n")
        commit("feat: docs and tools")
        idle = {r["pattern"]: r for r in self.plan_json()["releases"]}
        self.assertIsNone(idle["a-v{version}"]["next"])
        self.assertIsNone(idle["b-v{version}"]["next"])

        # Now change both a and b: only a has latest=true.
        write_file("a/x.txt", "1\n")
        write_file("b/x.txt", "1\n")
        commit("fix: both")
        planned = {r["pattern"]: r for r in self.plan_json()["releases"]}
        self.assertEqual((planned["a-v{version}"]["next"], planned["a-v{version}"]["latest"]), ("1.0.1", True))
        self.assertEqual((planned["b-v{version}"]["next"], planned["b-v{version}"]["latest"]), ("1.0.1", False))
        self.assertIn("make_latest=true", planned["a-v{version}"]["publish"][-1]["run"][-1])
        self.assertIn("make_latest=false", planned["b-v{version}"]["publish"][-1]["run"][-1])

        # --root and unreleased project tools/ are refused cleanly.
        self.assertIn("root has no tag", self.refused("plan", "--root"))
        self.assertIn("belongs to no release", self.refused("plan", "--project", "tools"))
        self.assertIn("belongs to no release", self.refused("plan", cwd=os.path.join(self.root, "tools")))

        # Removing latest = true leaves neither release as latest.
        write_file("a/dev.toml", 'format = 1\n[release]\ntag = "a-v{version}"\n')
        none_latest = {r["pattern"]: r for r in self.plan_json()["releases"]}
        self.assertEqual(none_latest["a-v{version}"]["latest"], False)
        self.assertEqual(none_latest["b-v{version}"]["latest"], False)

    # @mara verifies REQ-RELEASE-OWN-VERSION
    # @mara verifies REQ-RELEASE-DEFAULTS
    def test_ambiguous_tags_disagreeing_versions_and_bad_latest_are_refused(self):
        # Overlapping tags: a-v{version} and a-v{version}-x.
        write_file("dev.toml", 'format = 1\n[release]\ntag = "a-v{version}"\nversion = { file = "VERSION", line = "{version}" }\n')
        write_file("VERSION", "1.0.0\n")
        write_file("p/dev.toml", 'format = 1\n[release]\ntag = "a-v{version}-x"\n')
        write_file("p/VERSION", "1.0.0\n")
        commit("chore: init")
        err = self.refused("plan")
        self.assertIn("overlap", err)
        self.assertIn("a-v1.0.0-x", err)

        # Git ref-hierarchy clash: a/{version} and a/{version}/x.
        write_file("dev.toml", 'format = 1\n[release]\ntag = "a/{version}"\nversion = { file = "VERSION", line = "{version}" }\n')
        write_file("p/dev.toml", 'format = 1\n[release]\ntag = "a/{version}/x"\n')
        self.assertIn("clash in Git", self.refused("plan"))

        # Two projects sharing a tag with disagreeing versions.
        write_file("dev.toml", 'format = 1\n[release]\ntag = "v{version}"\nversion = { file = "VERSION", line = "{version}" }\n')
        write_file("p/dev.toml", 'format = 1\n[release]\ntag = "p-v{version}"\n')
        write_file("q/dev.toml", 'format = 1\n[release]\ntag = "p-v{version}"\n')
        write_file("p/VERSION", "1.0.0\n")
        write_file("q/VERSION", "1.0.1\n")
        disagree = self.refused("plan")
        self.assertIn("disagree", disagree)
        self.assertIn("1.0.0", disagree)
        self.assertIn("1.0.1", disagree)

        # latest = true when root has a tag is refused.
        write_file("q/VERSION", "1.0.0\n")
        write_file("p/dev.toml", 'format = 1\n[release]\ntag = "p-v{version}"\nlatest = true\n')
        self.assertIn("not allowed when the root has a tag", self.refused("plan"))

        # Two projects both setting latest = true when root has no tag is refused.
        write_file("dev.toml", 'format = 1\n[release]\nversion = { file = "VERSION", line = "{version}" }\n')
        write_file("q/dev.toml", 'format = 1\n[release]\ntag = "q-v{version}"\nlatest = true\n')
        self.assertIn("only one project can set latest = true", self.refused("plan"))

    # @mara verifies REQ-RELEASE-OWN-VERSION
    # @mara verifies REQ-RELEASE-DEFAULTS
    # @mara verifies REQ-RELEASE-APPLY
    # @mara verifies REQ-RELEASE-DRY-RUN
    def test_apply_requires_selection_when_several_releases_and_writes_shared_group(self):
        write_file("dev.toml", 'format = 1\n[release]\ntag = "v{version}"\nversion = { file = "VERSION", line = "{version}" }\n')
        write_file("VERSION", "1.0.0\n")
        write_file("crates/a/dev.toml", 'format = 1\n[release]\ntag = "engine-v{version}"\n')
        write_file("crates/a/VERSION", "2.0.0\n")
        write_file("crates/b/dev.toml", 'format = 1\n[release]\ntag = "engine-v{version}"\n')
        write_file("crates/b/VERSION", "2.0.0\n")
        commit("chore: init")
        git("tag", "v1.0.0")
        git("tag", "engine-v2.0.0")
        write_file("root.txt", "1\n")
        write_file("crates/a/lib.rs", "1\n")
        commit("feat: change both")

        # At the root without a selection, apply refuses and lists all releases.
        err = self.refused("apply")
        self.assertIn("there are 2 releases", err)
        self.assertIn("release v{version} (root)", err)
        self.assertIn("release engine-v{version} (crates/a, crates/b)", err)
        # Same refusal with --dry-run (writes nothing).
        self.assertIn("there are 2 releases", self.refused("apply", "--dry-run"))
        self.assertEqual(pathlib.Path("VERSION").read_text(), "1.0.0\n")
        self.assertEqual(pathlib.Path("crates/a/VERSION").read_text(), "2.0.0\n")
        self.assertEqual(pathlib.Path("crates/b/VERSION").read_text(), "2.0.0\n")

        # --dry-run with --project crates/a prints both shared files and writes nothing.
        dry = self.call("release", "apply", "--dry-run", "--project", "crates/a")
        self.assertEqual((dry.returncode, dry.stderr), (0, ""))
        self.assertIn("release engine-v{version} (crates/a, crates/b)", dry.stdout)
        self.assertIn("write crates/a/VERSION: 2.0.0 -> 2.1.0", dry.stdout)
        self.assertIn("write crates/b/VERSION: 2.0.0 -> 2.1.0", dry.stdout)
        self.assertEqual(pathlib.Path("crates/a/VERSION").read_text(), "2.0.0\n")

        # apply inside crates/b writes BOTH crates/a/VERSION and crates/b/VERSION, leaving root untouched.
        ran = self.call("release", "apply", cwd=os.path.join(self.root, "crates/b"))
        self.assertEqual((ran.returncode, ran.stderr), (0, ""), ran.stdout + ran.stderr)
        self.assertIn("wrote version 2.1.0 for release engine-v{version} (crates/a, crates/b)", ran.stdout)
        self.assertEqual(pathlib.Path("crates/a/VERSION").read_text(), "2.1.0\n")
        self.assertEqual(pathlib.Path("crates/b/VERSION").read_text(), "2.1.0\n")
        self.assertEqual(pathlib.Path("VERSION").read_text(), "1.0.0\n")

        # apply --root writes ONLY root VERSION.
        ran_root = self.call("release", "apply", "--root")
        self.assertEqual((ran_root.returncode, ran_root.stderr), (0, ""), ran_root.stdout + ran_root.stderr)
        self.assertEqual(pathlib.Path("VERSION").read_text(), "1.1.0\n")
        self.assertEqual(pathlib.Path("crates/a/VERSION").read_text(), "2.1.0\n")

    # @mara verifies REQ-RELEASE-OWN-VERSION
    # @mara verifies REQ-RELEASE-APPLY
    # @mara verifies REQ-RELEASE-VERSION
    def test_apply_rolls_back_earlier_project_when_second_project_extension_fails(self):
        tools = os.path.join(self.base, "tools")
        os.makedirs(tools, exist_ok=True)
        fake_ext = os.path.join(tools, "dev-fakeext")
        pathlib.Path(fake_ext).write_text(
            """#!/bin/sh
set -eu
if [ $# -eq 1 ] && [ "$1" = "version" ]; then
  cat VERSION
  exit 0
fi
if [ $# -eq 2 ] && [ "$1" = "version" ]; then
  if [ -e FAIL_WRITE ]; then
    echo "boom" >&2
    exit 1
  fi
  printf '%s\\n' "$2" > VERSION
  exit 0
fi
exit 2
"""
        )
        os.chmod(fake_ext, 0o755)
        env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"}

        write_file("dev.toml", 'format = 1\n[release]\nversion = { extension = "fakeext" }\n')
        write_file("crates/a/dev.toml", 'format = 1\n[release]\ntag = "engine-v{version}"\n')
        write_file("crates/a/VERSION", "1.0.0\n")
        write_file("crates/b/dev.toml", 'format = 1\n[release]\ntag = "engine-v{version}"\n')
        write_file("crates/b/VERSION", "1.0.0\n")
        write_file("crates/b/FAIL_WRITE", "yes\n")
        commit("chore: init")
        git("tag", "engine-v1.0.0")
        write_file("crates/a/lib.rs", "1\n")
        commit("feat: change a")

        ran = self.call("release", "apply", "--project", "crates/a", env=env)
        self.assertEqual(ran.returncode, 1, ran.stdout + ran.stderr)
        self.assertIn("reverted crates/a: extension fakeext to 1.0.0", ran.stderr)
        # crates/a was rolled back cleanly to 1.0.0 when crates/b failed.
        self.assertEqual(pathlib.Path("crates/a/VERSION").read_text(), "1.0.0\n")
        self.assertEqual(pathlib.Path("crates/b/VERSION").read_text(), "1.0.0\n")

        # After removing the failure trigger, apply --pre rc writes both projects cleanly.
        pathlib.Path("crates/b/FAIL_WRITE").unlink()
        ok = self.call("release", "apply", "--project", "crates/a", "--pre", "rc", env=env)
        self.assertEqual((ok.returncode, ok.stderr), (0, ""), ok.stdout + ok.stderr)
        self.assertEqual(pathlib.Path("crates/a/VERSION").read_text(), "1.1.0-rc.1\n")
        self.assertEqual(pathlib.Path("crates/b/VERSION").read_text(), "1.1.0-rc.1\n")

    # @mara verifies REQ-RELEASE-OWN-VERSION
    # @mara verifies REQ-RELEASE-APPLY
    # @mara verifies REQ-RELEASE-VERSION
    def test_shared_file_distinct_lines_and_cross_group_overlap_and_rollback(self):
        # 1. Two owners in the SAME release updating distinct lines of one file succeed atomically.
        write_file(
            "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = { file = "p/SHARED", line = "one={version}" }
""",
        )
        write_file(
            "p/dev.toml",
            """format = 1
[release]
version = { file = "SHARED", line = "two={version}" }
""",
        )
        write_file("p/SHARED", "one=1.0.0\ntwo=1.0.0\n")
        commit("chore: init")
        git("tag", "v1.0.0")
        write_file("p/a.txt", "1\n")
        commit("fix: patch")
        ran = self.call("release", "apply")
        self.assertEqual((ran.returncode, ran.stderr), (0, ""), ran.stdout + ran.stderr)
        self.assertEqual(pathlib.Path("p/SHARED").read_text(), "one=1.0.1\ntwo=1.0.1\n")

        # 2. Two DIFFERENT releases targeting the same version text in one file are refused before writing.
        write_file(
            "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = { file = "p/VERSION", line = "{version}" }
""",
        )
        write_file(
            "p/dev.toml",
            """format = 1
[release]
tag = "p-v{version}"
version = { file = "VERSION", line = "{version}" }
""",
        )
        write_file("p/VERSION", "1.0.0\n")
        write_file("root.txt", "1\n")
        commit("feat: split")
        git("tag", "p-v1.0.0")
        write_file("root.txt", "2\n")
        write_file("p/x.txt", "2\n")
        commit("fix: both")
        err = self.refused("apply", "--root", "--project", "p")
        self.assertIn("match the same text", err)
        self.assertEqual(pathlib.Path("p/VERSION").read_text(), "1.0.0\n")

        # 3. Command-based set_version runs once (never replayed to undo) and reports what may have changed.
        write_file(
            "dev.toml",
            """format = 1
[release]
tag = "v{version}"
read_version = "cat VERSION"
set_version = "sh -c 'echo $1 > VERSION' _ {version}"
""",
        )
        write_file("VERSION", "1.0.0\n")
        write_file(
            "p/dev.toml",
            """format = 1
[release]
read_version = "cat VERSION"
set_version = "sh -c 'echo noop {version}'"
""",
        )
        write_file("p/VERSION", "1.0.0\n")
        commit("chore: cmd verification setup")
        # Preview puts all set_version steps before all read_version steps.
        plan = self.plan_json()
        self.assertEqual([s["task"] for s in plan["apply"]], ["set_version", "set_version", "read_version", "read_version"])
        self.assertEqual(plan["apply"][2]["after"], [0, 1])
        self.assertEqual(plan["apply"][3]["after"], [0, 1])
        # Actual apply: root writes 1.1.0, p's set_version is a no-op -> verification fails ->
        # dev reports which set_version commands may have changed files and does NOT claim to have reverted them.
        fail_apply = self.call("release", "apply")
        self.assertEqual(fail_apply.returncode, 2, fail_apply.stdout + fail_apply.stderr)
        self.assertIn("root: set_version", fail_apply.stderr)
        self.assertIn("may already have changed files; check git diff", fail_apply.stderr)
        self.assertNotIn("reverted root: set_version", fail_apply.stderr)

    # @mara verifies REQ-RELEASE-OWN-VERSION
    # @mara verifies REQ-RELEASE-APPLY
    def test_concurrent_file_edit_refused_and_multi_release_partial_failure_reported(self):
        # 1. Concurrent edit to a file-line manifest during a sibling command writer is refused, not overwritten.
        write_file(
            "dev.toml",
            """format = 1
[release]
tag = "v{version}"
read_version = "cat VERSION"
set_version = "sh -c 'echo $1 > VERSION; echo 4.5.6 > p/FILE_VER' _ {version}"
""",
        )
        write_file("VERSION", "1.0.0\n")
        write_file(
            "p/dev.toml",
            """format = 1
[release]
version = { file = "FILE_VER", line = "{version}" }
""",
        )
        write_file("p/FILE_VER", "1.0.0\n")
        commit("chore: init")
        git("tag", "v1.0.0")
        write_file("a.txt", "1\n")
        commit("fix: change")
        # Dry-run shows set_version -> write p/FILE_VER -> read_version in execution order.
        dry = self.call("release", "apply", "--dry-run")
        self.assertEqual((dry.returncode, dry.stderr), (0, ""))
        self.assertLess(dry.stdout.index("set_version"), dry.stdout.index("write p/FILE_VER"))
        self.assertLess(dry.stdout.index("write p/FILE_VER"), dry.stdout.index("read_version"))
        ran = self.call("release", "apply")
        self.assertEqual(ran.returncode, 2, ran.stdout + ran.stderr)
        self.assertIn("changed concurrently from 1.0.0 to 4.5.6", ran.stderr)
        self.assertIn("root: set_version may already have changed files; check git diff", ran.stderr)
        # The concurrent edit was NOT overwritten.
        self.assertEqual(pathlib.Path("p/FILE_VER").read_text(), "4.5.6\n")

        # 2. Multi-release apply reports earlier completed release when a second release fails,
        # and failing initial reader names the project.
        write_file("dev.toml", 'format = 1\n[release]\ntag = "v{version}"\nversion = { file = "VERSION", line = "{version}" }\n')
        write_file("VERSION", "1.0.0\n")
        write_file("p/dev.toml", 'format = 1\n[release]\ntag = "p-v{version}"\nread_version = "cat VERSION"\nset_version = "false {version}"\n')
        write_file("p/VERSION", "1.0.0\n")
        commit("chore: two releases")
        git("tag", "p-v1.0.0")
        write_file("root.txt", "1\n")
        write_file("p/f.txt", "1\n")
        commit("fix: both")
        partial = self.call("release", "apply", "--root", "--project", "p")
        self.assertEqual(partial.returncode, 1, partial.stdout + partial.stderr)
        self.assertIn("wrote version 1.0.1 for release v{version} (root)", partial.stdout)
        self.assertIn("earlier releases were already updated before release p-v{version} (p) failed: release v{version} (root) (1.0.1)", partial.stderr)

        # Failing initial reader names project p.
        write_file("p/dev.toml", 'format = 1\n[release]\ntag = "p-v{version}"\nread_version = "false"\n')
        bad_read = self.call("release", "plan", "--project", "p")
        self.assertEqual(bad_read.returncode, 1)
        self.assertIn("p: read_version: failed", bad_read.stderr)

    # @mara verifies REQ-RELEASE-OWN-VERSION
    # @mara verifies REQ-RELEASE-PLAN
    # @mara verifies REQ-RELEASE-DEFAULTS
    def test_single_release_compat_phase1_guards_doctor_and_scoped_isolation(self):
        # 1. Single-release repo with a task-only project keeps classic JSON inside the project folder.
        write_file("dev.toml", 'format = 1\n[release]\ntag = "v{version}"\nversion = { file = "VERSION", line = "{version}" }\n')
        write_file("VERSION", "1.0.0\n")
        write_file("sub/dev.toml", 'format = 1\n[task]\nt = "true"\n')
        commit("chore: init")
        git("tag", "v1.0.0")
        write_file("sub/x.txt", "1\n")
        commit("fix: sub")
        inside = self.plan_json(cwd=os.path.join(self.root, "sub"))
        self.assertNotIn("releases", inside)
        self.assertEqual(inside["next"], "1.0.1")

        # 2. Unknown publish project selector is rejected rather than ignored.
        bad_pub = self.refused("publish", "--project", "missing")
        self.assertIn("there is no project named missing", bad_pub)

        # 3. log.showRoot=false and diff.ignoreSubmodules=all do not drop commits in multi-release repos.
        write_file("p/dev.toml", 'format = 1\n[release]\ntag = "p-v{version}"\n')
        write_file("p/VERSION", "0.1.0\n")
        commit("feat: add p")
        git("config", "log.showRoot", "false")
        git("config", "diff.ignoreSubmodules", "all")
        multi = {r["pattern"]: r for r in self.plan_json()["releases"]}
        self.assertIn("add p", multi["p-v{version}"]["notes"])
        self.assertEqual(multi["p-v{version}"]["next"], "0.1.0")

        # 4. Publish without a remote refuses cleanly for project-tagged releases, and shared releases catch version disagreement.
        self.assertIn("no remote", self.refused("publish", cwd=os.path.join(self.root, "p")))
        write_file("p/dev.toml", 'format = 1\n[release]\nversion = { file = "VERSION", line = "{version}" }\n')
        self.assertIn("disagree", self.refused("publish"))

        # 5. publish = { task = ... } plans its named task after tag and before github_release.
        write_file(
            "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = { file = "VERSION", line = "{version}" }
publish = { task = "ship" }
[task.ship]
run = "true"
""",
        )
        write_file("p/dev.toml", 'format = 1\n[task]\nt = "echo ok"\n')
        ship_plan = self.plan_json()
        self.assertEqual([s["task"] for s in ship_plan["publish"]], ["tag", "ship", "github_release"])

        # 6. Invalid root-only defaults fail doctor, while scoped task calls stay isolated from broken siblings.
        write_file("dev.toml", 'format = 1\n[release]\nversion = { file = "VERSION", line = "{version}" }\n')
        doc = self.call("doctor")
        self.assertEqual(doc.returncode, 2, doc.stdout + doc.stderr)
        self.assertIn("without tag, and no project sets tag", doc.stderr)
        write_file("broken/dev.toml", "not valid toml =\n")
        ok_scoped = self.call("t", "--project", "p")
        self.assertEqual((ok_scoped.returncode, ok_scoped.stdout), (0, "ok\n"), ok_scoped.stderr)

    # @mara verifies REQ-RELEASE-OWN-VERSION
    # @mara verifies REQ-RELEASE-APPLY
    # @mara verifies REQ-RELEASE-DRY-RUN
    def test_apply_preflight_diagnostics_cancellation_and_output_failure(self):
        # 1. Cross-release FileLine edits whose combined result invalidates another release's rule
        # are refused before writing (both directions, dry-run and real apply).
        write_file(
            "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = { file = "p/SHARED", line = "r={version} p=2.0.0" }
""",
        )
        write_file(
            "p/dev.toml",
            """format = 1
[release]
tag = "p-v{version}"
version = { file = "SHARED", line = "p={version}" }
""",
        )
        write_file("p/SHARED", "r=1.0.0 p=2.0.0\n")
        commit("chore: init")
        git("tag", "v1.0.0")
        git("tag", "p-v2.0.0")
        write_file("root.txt", "1\n")
        write_file("p/f.txt", "1\n")
        commit("fix: both")
        self.assertIn("conflict on a version file", self.refused("apply", "--dry-run", "--root", "--project", "p"))
        self.assertIn("conflict on a version file", self.refused("apply", "--root", "--project", "p"))
        self.assertEqual(pathlib.Path("p/SHARED").read_text(), "r=1.0.0 p=2.0.0\n")
        # Reversed dependency direction too.
        write_file(
            "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = { file = "p/SHARED", line = "r={version} " }
""",
        )
        write_file(
            "p/dev.toml",
            """format = 1
[release]
tag = "p-v{version}"
version = { file = "SHARED", line = "r=1.0.0 p={version}" }
""",
        )
        self.assertIn("conflict on a version file", self.refused("apply", "--dry-run", "--root", "--project", "p"))
        self.assertIn("conflict on a version file", self.refused("apply", "--root", "--project", "p"))
        self.assertEqual(pathlib.Path("p/SHARED").read_text(), "r=1.0.0 p=2.0.0\n")
        # Intermediate sequential write ambiguity (final combined state would be unique,
        # but after root writes, p's rule matches twice before p writes).
        write_file("p/SHARED", "A r=1.0.0 p=2.0.0 q=2.0.0 a\nB r=1.0.1 p=2.0.0 q=2.0.0 b\n")
        write_file(
            "dev.toml",
            """format = 1
[release]
tag = "v{version}"
version = { file = "p/SHARED", line = "A r={version} " }
""",
        )
        write_file(
            "p/dev.toml",
            """format = 1
[release]
tag = "p-v{version}"
version = [
  { file = "SHARED", line = "r=1.0.1 p={version} q=2.0.0" },
  { file = "SHARED", line = "q={version} a" },
]
""",
        )
        self.assertIn("conflict on a version file", self.refused("apply", "--dry-run", "--root", "--project", "p"))
        self.assertIn("conflict on a version file", self.refused("apply", "--root", "--project", "p"))
        self.assertEqual(pathlib.Path("p/SHARED").read_text(), "A r=1.0.0 p=2.0.0 q=2.0.0 a\nB r=1.0.1 p=2.0.0 q=2.0.0 b\n")

        # 2. Missing writer program (127) and non-executable writer (126) are distinguished in
        # preflight BEFORE earlier releases write anything, without false attribution.
        write_file("dev.toml", 'format = 1\n[release]\ntag = "v{version}"\nversion = { file = "VERSION", line = "{version}" }\n')
        write_file("VERSION", "1.0.0\n")
        write_file("p/dev.toml", 'format = 1\n[release]\ntag = "p-v{version}"\nread_version = "cat VERSION"\nset_version = "no-such-writer-prog {version}"\n')
        write_file("p/VERSION", "2.0.0\n")
        dry_miss = self.call("release", "apply", "--dry-run", "--root", "--project", "p")
        self.assertEqual(dry_miss.returncode, 127)
        self.assertIn("cannot find the program no-such-writer-prog", dry_miss.stderr)
        real_miss = self.call("release", "apply", "--root", "--project", "p")
        self.assertEqual(real_miss.returncode, 127)
        self.assertIn("cannot find the program no-such-writer-prog", real_miss.stderr)
        self.assertNotIn("may already have changed files", real_miss.stderr)
        self.assertEqual(pathlib.Path("VERSION").read_text(), "1.0.0\n")
        write_file("p/writer.sh", "#!/bin/sh\necho $1 > VERSION\n")
        os.chmod("p/writer.sh", 0o644)
        write_file("p/dev.toml", 'format = 1\n[release]\ntag = "p-v{version}"\nread_version = "cat VERSION"\nset_version = "./writer.sh {version}"\n')
        no_exec = self.call("release", "apply", "--root", "--project", "p")
        self.assertEqual(no_exec.returncode, 126, no_exec.stderr)
        self.assertIn("cannot start ./writer.sh (error 13)", no_exec.stderr)
        self.assertEqual(pathlib.Path("VERSION").read_text(), "1.0.0\n")

        # 3. Single set_version that modifies a file and exits 23 warns about its possible changes
        # AND names earlier completed releases.
        write_file(
            "p/dev.toml",
            """format = 1
[release]
tag = "p-v{version}"
read_version = "cat VERSION"
set_version = "sh -c 'echo $1 > VERSION; exit 23' _ {version}"
""",
        )
        fail23 = self.call("release", "apply", "--root", "--project", "p")
        self.assertEqual(fail23.returncode, 23, fail23.stdout + fail23.stderr)
        self.assertIn("p: set_version may already have changed files; check git diff", fail23.stderr)
        self.assertIn("earlier releases were already updated before release p-v{version} (p) failed: release v{version} (root) (1.0.1)", fail23.stderr)

        # 4. Single set_version that exits 0 while modifying a side file and leaving read_version
        # unchanged still warns about possible file changes.
        write_file("p/VERSION", "2.0.0\n")
        write_file(
            "p/dev.toml",
            """format = 1
[release]
tag = "p-v{version}"
read_version = "cat VERSION"
set_version = "sh -c 'echo touched > COPY' _ {version}"
""",
        )
        noop_side = self.call("release", "apply", "--project", "p")
        self.assertEqual(noop_side.returncode, 2, noop_side.stdout + noop_side.stderr)
        self.assertIn("p: set_version may already have changed files; check git diff", noop_side.stderr)
        self.assertIn("set_version did not write version 2.0.1", noop_side.stderr)

        # 5. Cancellation:
        # (a) SIGTERM during an active writer says "while running ... (files may have changed)"
        #     rather than falsely claiming it updated the version.
        # (b) SIGINT during the second release prints earlier updated releases BEFORE re-raising.
        write_file("VERSION", "1.0.0\n")
        write_file("p/VERSION", "2.0.0\n")
        write_file(
            "p/dev.toml",
            """format = 1
[release]
tag = "p-v{version}"
read_version = "cat VERSION"
set_version = "sh -c 'echo ready >&2; exec sleep 30' _ {version}"
""",
        )
        proc = subprocess.Popen(
            [self.dev, "release", "apply", "--project", "p"],
            cwd=self.root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(proc.stderr.readline(), "ready\n")
        proc.terminate()
        out, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 128 + signal.SIGTERM)
        self.assertEqual(out, "")
        self.assertIn("while running p: set_version for version 2.0.1 (files may have changed); check git diff", err)
        self.assertNotIn("after updating p: set_version", err)

        proc2 = subprocess.Popen(
            [self.dev, "release", "apply", "--root", "--project", "p"],
            cwd=self.root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
        )
        self.assertEqual(proc2.stderr.readline(), "ready\n")
        proc2.send_signal(signal.SIGINT)
        out2, err2 = proc2.communicate(timeout=10)
        self.assertEqual(proc2.returncode, -signal.SIGINT)
        self.assertIn("earlier releases were already updated before cancellation: release v{version} (root) (1.0.1); check git diff", err2)
        self.assertIn("while running p: set_version for version 2.0.1 (files may have changed); check git diff", err2)
        self.assertEqual(pathlib.Path("VERSION").read_text(), "1.0.1\n")

        # 6. Output failure (stdout -> /dev/full) exits 1 with an accurate diagnostic naming the
        # updated release, never "cannot read the current directory".
        write_file("VERSION", "1.0.0\n")
        write_file("p/VERSION", "2.0.0\n")
        write_file("p/dev.toml", 'format = 1\n[release]\ntag = "p-v{version}"\nversion = { file = "VERSION", line = "{version}" }\n')
        with open("/dev/full", "wb") as full:
            res_full = subprocess.run(
                [self.dev, "release", "apply", "--root", "--project", "p"],
                cwd=self.root,
                stdout=full,
                stderr=subprocess.PIPE,
                text=True,
            )
        self.assertEqual(res_full.returncode, 1, res_full.stderr)
        self.assertIn("cannot write the output", res_full.stderr)
        self.assertIn("release v{version} (root) (1.0.1)", res_full.stderr)
        self.assertNotIn("cannot read the current directory", res_full.stderr)

        # 7. Unwritable manifest directory in a later release is caught in preflight BEFORE earlier
        # releases write anything (both dry-run and real apply).
        write_file("VERSION", "1.0.0\n")
        write_file("p/VERSION", "2.0.0\n")
        os.chmod("p", 0o555)
        try:
            self.assertIn("not writable", self.refused("apply", "--dry-run", "--root", "--project", "p"))
            self.assertIn("not writable", self.refused("apply", "--root", "--project", "p"))
            self.assertEqual(pathlib.Path("VERSION").read_text(), "1.0.0\n")
        finally:
            os.chmod("p", 0o755)

