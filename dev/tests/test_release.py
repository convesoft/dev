"""Checks `dev release` in real Git repositories."""
import datetime
import json
import os
import pathlib
import shlex
import shutil
import signal
import subprocess

from support import DevTest, commit, git, title

RELEASE = """format = 1

[env]
SHARED = "yes"

[release]
tag = "v{version}"
read_version = "sh -c 'echo read:$SHARED:$PWD >> ../log; cat version'"
set_version = ["sh set {version}", "echo 'a {version} b'"]
publish = "npm publish --tag=x{version}"
assets = ["dist/*.gz", "SUMS"]
"""


def push(remote, tag):
    """The planned command that pushes the current commit as `tag`."""
    return ["git", "-c", f"remote.{remote}.mirror=false", "-c", "push.pushOption=", "push", "--no-follow-tags", "--no-signed", "--no-recurse-submodules", "--", remote, f"HEAD:refs/tags/{tag}"]


def fetch(remote, tag):
    """The planned command that takes `tag` from the remote."""
    return ["git", "fetch", "--no-tags", "--no-prune", "--no-recurse-submodules", "--no-write-fetch-head", "--", remote, f"refs/tags/{tag}:refs/tags/{tag}"]


def github(*words):
    return ["gh", "api", "--hostname", "github.com", *words]


def upload(path):
    return github("--method", "POST", "-H", "Content-Type: application/octet-stream", "--input", path, "--jq", ".state", "UPLOAD_URL?name=NAME")


def described(name, *run, after=(), cwd, env=None):
    return {"task": name, "variant": None, "run": list(run), "env": env or {}, "cwd": cwd, "weight": "light", "after": list(after)}


class Release(DevTest):
    def setUp(self):
        self.base = os.path.realpath(self.dir.name)
        self.root = os.path.join(self.base, "a clone")
        self.log = pathlib.Path(self.base, "log")
        os.makedirs(self.root)
        os.chdir(self.root)
        git("init", "-q")
        self.write("0.1.0")
        self.first = commit("first")

    def write(self, version, text=RELEASE):
        pathlib.Path("version").write_text(version + "\n")
        pathlib.Path("dev.toml").write_text(text)

    def add(self, *messages):
        """Makes a commit with each message and returns their short hashes."""
        return [git("commit", "-q", "--allow-empty", "--cleanup=verbatim", "-m", message) or git("rev-parse", "--short=7", "HEAD") for message in messages]

    def raw(self, message, encoding=None):
        """Makes a commit with these bytes as its message, which `git commit` would refuse or change."""
        lines = [f"tree {git('rev-parse', 'HEAD^{tree}')}", f"parent {git('rev-parse', 'HEAD')}", "author t <t> 1 +0000", "committer t <t> 1 +0000"]
        if encoding:
            lines.append(f"encoding {encoding}")
        data = "\n".join(lines).encode() + b"\n\n" + message
        made = subprocess.run(["git", "hash-object", "-t", "commit", "-w", "--stdin", "--literally"], input=data, capture_output=True, check=True)
        git("reset", "-q", made.stdout.decode().strip())

    def remote(self, name="origin"):
        """Gives the repository a remote that has all its commits and tags."""
        path = os.path.join(self.base, name)
        git("clone", "-q", "--bare", self.root, path)
        git("remote", "add", name, path)
        return path

    def plan(self, *words, **options):
        ran = self.call("release", "plan", "--json", *words, **options)
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        return json.loads(ran.stdout)

    def next(self, *words, **options):
        return self.plan(*words, **options)["next"]

    def refused(self, *words, status=2, **options):
        ran = self.call("release", *words, **options)
        self.assertEqual((ran.returncode, ran.stdout), (status, ""), ran.stderr)
        return ran.stderr

    def state(self):
        """Every file of the repository, with those of Git except for its caches."""
        files = {str(path): path.read_bytes() for path in pathlib.Path(".").rglob("*") if path.is_file()}
        return files, git("for-each-ref"), git("status", "--porcelain", "--ignored")

    # @mara verifies REQ-RELEASE-PLAN
    # @mara verifies REQ-RELEASE-NOTES
    # @mara verifies REQ-RELEASE-SECTION
    # @mara verifies REQ-SHARED-ENV
    def test_plan_has_every_command_and_changes_nothing(self):
        git("tag", "v0.1.0")
        fix, feat, breaking = self.add("fix: a", "feat: b", "refactor!: c")
        self.remote("only")
        before = self.state()
        notes = f"{title('0.2.0')}\n\n### ⚠️ Breaking Changes\n\n- c ({breaking})\n\n### 🚀 Features\n\n- b ({feat})\n\n### 🩹 Fixes\n\n- a ({fix})\n\n### ❤️ Thank You\n\n- t"
        env = {"SHARED": "yes"}
        read = ["sh", "-c", "echo read:$SHARED:$PWD >> ../log; cat version"]
        self.assertEqual(self.plan(), {
            "current": "0.1.0", "next": "0.2.0", "tag": "v0.2.0", "prerelease": False, "since": "v0.1.0", "notes": notes,
            "apply": [
                described("set_version", ["sh", "set", "0.2.0"], ["echo", "a 0.2.0 b"], cwd=self.root, env=env),
                described("read_version", read, cwd=self.root, env=env, after=[0]),
            ],
            "publish": [
                described("tag", push("only", "v0.2.0"), fetch("only", "v0.2.0"), cwd=self.root),
                described("publish", ["npm", "publish", "--tag=x0.2.0"], cwd=self.root, env=env, after=[0]),
                described(
                    "github_release", github(
                        "--method", "POST", "repos/OWNER/REPO/releases", "-f", "tag_name=v0.2.0", "-f", "target_commitish=HEAD", "-f", "name=v0.2.0", "-F", "draft=true", "-F", "prerelease=false",
                        "-f", "body=`dev release publish` has not finished this draft. It never uses a draft again, so you can delete this one if no such command is running.", "--jq", "{id, upload_url}",
                    ), upload("dist/*.gz"), upload("SUMS"),
                    github("--method", "PATCH", "repos/OWNER/REPO/releases/ID", "-f", "tag_name=v0.2.0", "-F", "draft=false", "-f", "make_latest=true", "-f", f"body={notes}", "--jq", ".html_url"),
                    cwd=self.root, after=[1],
                ),
            ],
        })
        # Only read_version ran, once, with the shared variables and in the directory of dev.toml.
        self.assertEqual(self.log.read_text(), f"read:yes:{self.root}\n")
        text = self.call("release", "plan")
        self.assertEqual((text.returncode, text.stderr), (0, ""))
        for part in ("current version: 0.1.0\nnext version: 0.2.0\n", f"NOTES since v0.1.0:\n\n{notes}\n", "run: sh set 0.2.0\n", "run: echo 'a 0.2.0 b'\n", "run: npm publish --tag=x0.2.0\n", " -f body=NOTES --jq .html_url\n"):
            self.assertIn(part, text.stdout)
        self.assertEqual(self.state(), before)

    # @mara verifies REQ-RELEASE-PLAN
    def test_only_the_notes_of_github_are_shortened(self):
        self.write("0.1.0", RELEASE.replace("npm publish", "npm draft=false body="))
        git("tag", "v0.1.0")
        self.add("fix: a")
        git("tag", "v0.1.1-rc.1")
        self.assertEqual(self.plan("--pre", "rc")["notes"], title("0.1.1-rc.2"))
        text = self.call("release", "plan", "--pre", "rc").stdout
        self.assertIn("run: npm draft=false body= --tag=x0.1.1-rc.2\n", text)
        self.assertIn("-F draft=false -f make_latest=false -f body=NOTES ", text)
        self.assertIn(" -F prerelease=true -f 'body=`dev release publish` has not finished ", text)

    # @mara verifies REQ-RELEASE-PLAN
    def test_planned_tag_and_push_ignore_the_configuration(self):
        git("config", "user.name", "t")
        git("config", "user.email", "t@example.invalid")
        remote = self.remote()
        git("tag", "-a", "-m", "extra", "extra")
        for key, value in {
            "remote.origin.push": "+refs/tags/*:refs/heads/*", "remote.origin.mirror": "true", "push.followTags": "true", "push.default": "nothing",
            "push.gpgSign": "true", "push.pushOption": "x", "push.recurseSubmodules": "only", "tag.gpgSign": "true", "tag.forceSignAnnotated": "true", "gpg.program": "false",
        }.items():
            git("config", key, value)
        before = git("for-each-ref", cwd=remote)
        for words in self.plan()["publish"][0]["run"]:
            ran = subprocess.run(words, capture_output=True, text=True, env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull})
            self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(git("for-each-ref", cwd=remote), f"{before}\n{self.first} commit\trefs/tags/v0.1.0")

    # @mara verifies REQ-RELEASE-PLAN
    def test_nothing_to_release_after_the_tag_or_with_only_merges(self):
        self.write("9.0.0")
        git("tag", "v0.1.0")
        for words in ((), ("--pre", "rc"), ("--version", "3.0.0")):
            with self.subTest(words):
                ran = self.call("release", "plan", *words)
                self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, "nothing to release, because there is no commit since v0.1.0\n", ""))
        self.assertEqual(self.plan(), {"current": "9.0.0", "next": None, "tag": None, "prerelease": False, "since": "v0.1.0", "notes": "", "apply": [], "publish": []})
        git("commit", "-q", "--allow-empty", "-m", "side")
        git("tag", "v0.1.1")
        git("reset", "-q", "--soft", "v0.1.0")
        git("merge", "-q", "--no-ff", "-m", "feat!: merge", "v0.1.1")
        self.assertIsNone(self.next())

    # @mara verifies REQ-RELEASE-FIRST
    # @mara verifies REQ-RELEASE-NOTES
    def test_first_release_is_the_manifest_version(self):
        self.add("feat!: b")
        plan = self.plan()
        self.assertEqual((plan["next"], plan["since"]), ("0.1.0", None))
        self.assertIn(f"- first ({self.first[:7]})", plan["notes"])
        self.assertIn("NOTES of the first release:", self.call("release", "plan").stdout)
        # The manifest can start with a prerelease. Its own version comes after that.
        self.write("0.1.0-rc.1")
        self.assertEqual(self.next(), "0.1.0-rc.1")
        git("tag", "v0.1.0-rc.1")
        self.assertEqual(self.next(), "0.1.0")

    # @mara verifies REQ-RELEASE-NEVER
    def test_version_zero_is_never_released(self):
        self.write("0.0.0")
        git("tag", "v1.0.0")
        self.add("feat: b")
        ran = self.call("release", "plan")
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        self.assertIn("this repository is not released", ran.stdout)
        self.assertIsNone(self.plan()["next"])
        for words in (("--version", "1.2.3"), ("--pre", "rc")):
            self.assertIn("Write its first version into the manifest", self.refused("plan", *words))

    # @mara verifies REQ-RELEASE-NEXT
    def test_only_contained_tags_that_fit_count(self):
        git("tag", "-a", "-m", "one", "v0.1.0")
        git("tag", "-a", "-m", "tag of a tag", "v0.1.1", "v0.1.0")
        for name in ("0.9.0", "v0.9", "xv0.9.0", "v0.9.0/x", "v00.9.0"):
            git("tag", name)
        git("tag", "v0.8.0", git("rev-parse", "HEAD^{tree}"))
        # `git tag` refuses this name. A branch and a file with the name of a tag must not confuse Git.
        git("update-ref", "refs/tags/-v0.9.0", "HEAD")
        git("branch", "v0.1.1")
        pathlib.Path("v0.1.1").write_text("")
        self.add("fix: a")
        git("checkout", "-q", "-b", "side")
        self.add("feat!: elsewhere")
        git("tag", "v7.0.0")
        git("checkout", "-q", "-")
        plan = self.plan()
        self.assertEqual((plan["next"], plan["since"]), ("0.1.2", "v0.1.1"))
        self.assertNotIn("elsewhere", plan["notes"])

    # @mara verifies REQ-RELEASE-NEXT
    def test_taken_tag_is_refused(self):
        git("tag", "v0.1.0")
        git("checkout", "-q", "-b", "side")
        self.add("side")
        git("tag", "v0.1.1")
        git("checkout", "-q", "-")
        self.add("fix: a")
        self.assertIn("the tag of version 0.1.1 already exists", self.refused("plan"))
        self.assertEqual(self.next("--version", "0.1.2"), "0.1.2")

    # @mara verifies REQ-RELEASE-OVERRIDE
    # @mara verifies REQ-RELEASE-NOTES
    def test_version_and_prerelease_of_the_caller(self):
        git("tag", "v0.1.0")
        one, = self.add("feat!: one")
        plan = self.plan("--pre", "rc")
        self.assertEqual((plan["next"], plan["prerelease"], plan["since"]), ("0.2.0-rc.1", True, "v0.1.0"))
        self.assertIn("prerelease=true", plan["publish"][-1]["run"][0])
        git("tag", "v0.2.0-rc.1")
        two, = self.add("fix: two")
        plan = self.plan("--pre=rc")
        self.assertEqual((plan["next"], plan["since"], plan["notes"]), ("0.2.0-rc.2", "v0.2.0-rc.1", f"{title('0.2.0-rc.2')}\n\n### 🩹 Fixes\n\n- two ({two})\n\n### ❤️ Thank You\n\n- t"))
        # The release itself has the notes of its prereleases too.
        plan = self.plan()
        self.assertEqual((plan["next"], plan["prerelease"], plan["since"]), ("0.2.0", False, "v0.1.0"))
        self.assertIn(one, plan["notes"])
        self.assertEqual(self.next("--version=1.0.0"), "1.0.0")
        self.assertTrue(self.plan("--version", "1.0.0-x")["prerelease"])
        for words, problem in {
            ("--version", "0.2.0-rc.1"): "not higher than 0.2.0-rc.1",
            ("--pre", "beta"): "version 0.2.0-beta.1 is not higher than 0.2.0-rc.1",
            ("--version", "1.0"): "no semantic version",
            ("--version", "1.0.0+1"): "build metadata",
            ("--version", "$(touch x)"): "no semantic version",
            ("--version",): "needs a value",
            ("--pre", "rc", "--version", "1.0.0"): "only one",
            ("--pre", "a", "--pre", "b"): "only one",
            ("--pre", "--json"): "no label",
            ("--pre", "rc.1"): "no label",
            ("--dry-run",): "does not accept",
        }.items():
            with self.subTest(words):
                self.assertIn(problem, self.refused("plan", *words))

    # @mara verifies REQ-RELEASE-HISTORY
    def test_missing_history_names_the_command_that_helps(self):
        remote = self.remote()
        git("tag", "v0.1.0", cwd=remote)
        git("tag", "other", cwd=remote)
        said = self.refused("plan")
        self.assertIn("origin has tags that are missing here: v0.1.0. Run: git fetch --no-prune --tags -- origin\n", said)
        # The command keeps a tag that exists only here, also if Git is set to prune.
        git("tag", "local")
        git("config", "fetch.prune", "true")
        git("config", "fetch.pruneTags", "true")
        git(*shlex.split(said.split("Run: git ")[1]))
        self.assertIn("local", git("tag").split())
        self.assertIn("nothing to release", self.call("release", "plan").stdout)
        shallow = os.path.join(self.base, "shallow")
        self.add("fix: a")
        git("push", "-q", "origin", "HEAD")
        git("clone", "-q", "--depth", "1", "--no-tags", f"file://{remote}", shallow)
        os.chdir(shallow)
        self.assertIn("shallow clone, which lacks commits. Run: git fetch --no-prune --unshallow --tags -- origin\n", self.refused("plan"))
        git("fetch", "-q", "--unshallow", "--tags", "origin")
        self.assertEqual(self.next(), "0.1.1")

    # @mara verifies REQ-RELEASE-HISTORY
    def test_tag_that_names_something_else_on_the_remote(self):
        git("tag", "v0.1.0")
        breaking, = self.add("feat!: a")
        second = git("rev-parse", "HEAD")
        remote = self.remote()
        # A tag that is only here is allowed, and so is another one that does not fit.
        git("tag", "v0.0.1", self.first)
        git("tag", "other")
        git("tag", "other", self.first, cwd=remote)
        self.assertEqual(self.next(), "0.2.0")
        git("tag", "-f", "v0.1.0")
        self.add("fix: b")
        said, command = self.refused("plan").rsplit(" To take what origin has, run: ", 1)
        self.assertTrue(said.endswith(f"the tag v0.1.0 names {second} here, but {self.first} on origin."), said)
        self.assertEqual(command, "git fetch --no-prune --force --no-tags -- origin refs/tags/v0.1.0:refs/tags/v0.1.0\n")
        subprocess.run(["sh", "-c", command], check=True, capture_output=True)
        plan = self.plan()
        self.assertEqual((plan["next"], breaking in plan["notes"]), ("0.2.0", True))
        self.assertEqual(git("rev-parse", "other"), second)
        # A tag object is compared too, and its commit is named.
        git("tag", "-f", "-a", "-m", "x", "v0.1.0", self.first)
        made = git("rev-parse", "v0.1.0")
        self.assertIn(f"names {self.first} through the tag object {made} here, but {self.first} on origin", self.refused("plan"))
        git("push", "-q", "-f", "origin", "v0.1.0")
        self.assertEqual(self.next(), "0.2.0")
        git("tag", "-f", "v0.1.0", second)
        self.assertIn(f"names {second} here, but {self.first} on origin", self.refused("plan"))

    # @mara verifies REQ-RELEASE-HISTORY
    def test_remote_with_the_name_of_an_option(self):
        path = os.path.join(self.base, "dashed")
        git("clone", "-q", "--bare", self.root, path)
        git("tag", "v0.1.0", cwd=path)
        git("remote", "add", "--", "-x", path)
        command = self.refused("plan").rsplit("Run: ", 1)[1]
        self.assertEqual(command, "git fetch --no-prune --tags -- -x\n")
        subprocess.run(["sh", "-c", command], check=True, capture_output=True)
        self.assertIn("nothing to release", self.call("release", "plan").stdout)

    # @mara verifies REQ-RELEASE-NEXT
    def test_tag_that_git_cannot_create_is_taken(self):
        remote = self.remote()
        git("tag", "v0.1.0/old", cwd=remote)
        self.assertIn("because the tag v0.1.0/old exists", self.refused("plan"))
        git("fetch", "-q", "--tags", "origin")
        self.assertIn("because the tag v0.1.0/old exists", self.refused("plan"))
        self.assertEqual(self.next("--version", "0.2.0"), "0.2.0")

    # @mara verifies REQ-RELEASE-NEXT
    def test_number_above_64_bits_is_refused(self):
        high = "18446744073709551616.0.0"
        self.write(high)
        self.assertIn(f"the version {high} from read_version has a number above", self.refused("plan"))
        self.write("0.1.0")
        self.assertIn(f"{high} has a number above", self.refused("plan", "--version", high))
        remote = self.remote()
        git("tag", f"v{high}", cwd=remote)
        self.assertIn(f"the tag v{high} has a number above", self.refused("plan"))
        git("fetch", "-q", "--tags", "origin")
        self.assertIn(f"the tag v{high} has a number above", self.refused("plan"))

    # @mara verifies REQ-RELEASE-HISTORY
    def test_remote_that_counts(self):
        git("tag", "v0.1.0")
        self.add("fix: a")
        # Without a remote, the local tags count.
        self.assertEqual(self.next(), "0.1.1")
        one = self.remote("one")
        two = self.remote("two")
        self.assertIn("no remote is named origin, and there are several: one, two", self.refused("plan"))
        git("remote", "rename", "two", "origin")
        git("tag", "v0.9.0", cwd=one)
        self.assertEqual(self.next(), "0.1.1")
        shutil.rmtree(two)
        said = self.refused("plan")
        self.assertIn("cannot find the earlier releases", said)
        self.assertIn(two, said)

    # @mara verifies REQ-RELEASE-HISTORY
    def test_failure_of_git_is_no_missing_tag(self):
        git("tag", "v0.1.0")
        self.add("fix: a")
        broken = pathlib.Path(".git/refs/tags/v0.2.0")
        data = f"object {'1' * 40}\ntype commit\ntag v0.2.0\ntagger t <t> 1 +0000\n\nx\n"
        of_lost = subprocess.run(["git", "hash-object", "-t", "tag", "-w", "--stdin"], input=data, capture_output=True, check=True, text=True).stdout
        for kind, text in {"no ID": "nonsense\n", "lost object": "1" * 40 + "\n", "tag of a lost object": of_lost}.items():
            with self.subTest(kind):
                broken.write_text(text)
                self.assertRegex(self.refused("plan"), "refs/tags/v0.2.0|bad object 1{40}")
        broken.unlink()
        lost = git("rev-parse", "v0.1.0")
        pathlib.Path(f".git/objects/{lost[:2]}/{lost[2:]}").unlink()
        self.assertIn("cannot", self.refused("plan"))
        shutil.rmtree(".git")
        self.assertIn("not a git repository", self.refused("plan"))
        git("init", "-q")
        self.assertIn("cannot find the earlier releases", self.refused("plan"))
        empty = os.path.join(self.base, "empty")
        os.mkdir(empty)
        for name in ("sh", "cat"):
            os.symlink(shutil.which(name), os.path.join(empty, name))
        self.assertIn("git", self.refused("plan", env={**os.environ, "PATH": empty}))

    # @mara verifies REQ-RELEASE-NEXT
    # @mara verifies REQ-RELEASE-NOTES
    def test_configuration_of_the_user_changes_nothing(self):
        git("tag", "v0.1.0")
        self.add("fix: ä", "feat: b", "c")
        expected = self.plan()
        config = pathlib.Path(self.base, "config")
        names = pathlib.Path(self.base, "names")
        names.write_text("Other <t@example.invalid>\n")
        config.write_text(f"""
            [mailmap]\nfile = {names}\nblob = {git('hash-object', '-w', names)}
            [color]\nui = always\n[core]\nabbrev = 40\npager = false\ncommentChar = c
            [i18n]\nlogOutputEncoding = UTF-16\n[log]\nshowSignature = true\ndate = relative\n[format]\npretty = %H
            [versionsort]\nsuffix = -\n[tag]\nsort = -refname\ngpgSign = true\n[pager]\nrev-list = false
        """)
        self.assertEqual(self.plan(env={**os.environ, "GIT_CONFIG_GLOBAL": str(config), "GIT_PAGER": "false"}), expected)
        # What a hook of another repository sets.
        other = os.path.join(self.base, "other")
        git("init", "-q", other)
        hook = {"GIT_DIR": os.path.join(other, ".git"), "GIT_WORK_TREE": other, "GIT_INDEX_FILE": "none", "GIT_CONFIG_COUNT": "x"}
        self.assertEqual(self.plan(env={**os.environ, **hook}), expected)
        os.makedirs("sub/deep")
        self.assertEqual(self.plan(cwd="sub/deep"), expected)
        # Neither a replaced commit nor a graft counts.
        git("replace", "HEAD", self.first)
        self.assertEqual(self.plan(), expected)
        pathlib.Path(".git/info").mkdir(exist_ok=True)
        pathlib.Path(".git/info/grafts").write_text(git("--no-replace-objects", "rev-parse", "HEAD") + "\n")
        self.assertEqual(self.plan(), expected)

    # @mara verifies REQ-RELEASE-NEXT
    # @mara verifies REQ-RELEASE-NOTES
    def test_message_with_any_bytes(self):
        self.write("1.0.0")
        git("tag", "v1.0.0")
        self.raw(b"fix: caf\xe9", encoding="ISO-8859-1")
        self.raw(b"docs: \xff\xfe \x1b[31m\x07 \r x\n\nbody\x00feat!: after\x00\x00\n\nBREAKING CHANGE: hidden")
        self.raw(bytes(range(1, 256)))
        self.raw(b"")
        self.raw(b"feat: last\n\nIt is no BREAKING CHANGE: it only adds.")
        plan = self.plan()
        self.assertEqual(plan["next"], "1.1.0")
        self.assertEqual(len([line for line in plan["notes"].splitlines() if line.startswith("- ")]), 6)
        self.assertIn("- café (", plan["notes"])
        text = self.call("release", "plan").stdout
        self.assertFalse([c for c in text if (ord(c) < 32 and c != "\n") or 127 <= ord(c) < 160])
        self.raw(b"x\n\nBREAKING CHANGE: \xff")
        self.assertEqual(self.next(), "2.0.0")

    # @mara verifies REQ-RELEASE-NOTES
    def test_explanation_of_a_breaking_change(self):
        git("tag", "v0.1.0")
        # A squashed message holds the description of the pull request.
        text = "BREAKING CHANGE: `--old` is gone. Call:\n\n```sh\ndev test --new\n```"
        fix, feat = self.add("fix: a", f"feat: b (#7)\n\n## Why\n\nIt was slow.\n\n{text}\n\n## Verification\n\nIt ran.\n\nCo-authored-by: Bea <b@example.invalid>")
        shown = f"- b (#7) ({feat})\n\n  `--old` is gone. Call:\n\n  ```sh\n  dev test --new\n  ```\n\n### 🩹 Fixes\n\n- a ({fix})\n"
        plan = self.plan()
        self.assertEqual(plan["next"], "0.2.0")
        self.assertIn(f"### ⚠️ Breaking Changes\n\n{shown}", plan["notes"])
        self.assertIn(shown, self.call("release", "plan").stdout)

    # @mara verifies REQ-RELEASE-NOTES
    def test_date_of_the_commit_in_utc(self):
        for made, shown in {"2020-01-01T01:00:00+0900": "2019-12-31", "2019-12-31T22:00:00-0500": "2020-01-01"}.items():
            tree = git("rev-parse", "HEAD^{tree}")
            seconds = f"{int(datetime.datetime.strptime(made, '%Y-%m-%dT%H:%M:%S%z').timestamp())} {made[-5:]}"
            data = f"tree {tree}\nparent {self.first}\nauthor t <t> 1 +0000\ncommitter t <t> {seconds}\n\nfix: a\n"
            git("reset", "-q", subprocess.run(["git", "hash-object", "-t", "commit", "-w", "--stdin"], input=data, capture_output=True, check=True, text=True).stdout.strip())
            for zone in ("UTC0", "XXX-14", "XXX+12"):
                with self.subTest(made=made, zone=zone):
                    self.assertEqual(self.plan(env={**os.environ, "TZ": zone})["notes"].splitlines()[0], f"## 0.1.0 ({shown})")

    # @mara verifies REQ-RELEASE-NOTES
    def test_thanks_to_authors_and_co_authors(self):
        def thanked():
            return self.plan()["notes"].split("### ❤️ Thank You\n\n")[1:]

        git("tag", "v0.1.0")
        agent = "Co-authored-by: Agent <noreply@example.invalid>"
        self.add(f"fix: a\n\nCo-authored-by: Zoé <z@example.invalid>\n{agent}")
        for author in ("helper[bot] <1+helper[bot]@example.invalid>", "Old <old@example.invalid>", "Bea <b@example.invalid>", "Bea <other@example.invalid>"):
            git("commit", "-q", "--allow-empty", "-m", "fix: b", "--author", author)
        self.assertEqual(thanked(), ["- Bea\n- Old\n- t\n- Zoé"])
        pathlib.Path(".mailmap").write_text("New <new@example.invalid> <old@example.invalid>\n")
        self.assertEqual(thanked(), ["- Bea\n- New\n- t\n- Zoé"])
        # Nobody is left to thank.
        git("tag", "v0.1.1")
        git("commit", "-q", "--allow-empty", "-m", f"fix: c\n\n{agent}", "--author", "helper[bot] <h@example.invalid>")
        self.assertEqual(thanked(), [])

    # @mara verifies REQ-RELEASE-PLAN
    def test_answer_of_read_version(self):
        def answers(command):
            self.write("0.1.0", f"format = 1\n[release]\ntag = 'v{{version}}'\nread_version = {command}\n")

        answers('["echo progress >&2", "sh -c \'echo; echo 0.3.0; echo note >&2\'"]'.replace("echo progress >&2", "sh -c 'echo progress >&2'"))
        ran = self.call("release", "plan", "--json")
        self.assertEqual((ran.returncode, ran.stderr), (0, "progress\nnote\n"))
        self.assertEqual(json.loads(ran.stdout)["next"], "0.3.0")
        self.assertIn("has no set_version", self.call("release", "plan").stdout)
        for command, problem in {'"echo v1.0.0"': "printed v1.0.0", '"true"': "printed ''", '["echo 1.0.0", "echo 1.0.0"]': "must print only"}.items():
            with self.subTest(command):
                answers(command)
                self.assertIn(problem, self.refused("plan"))
        answers('"sh -c \'echo 1.0.0; exit 7\'"')
        self.assertIn("read_version: failed with status 7", self.refused("plan", status=7))
        answers('"no-such-program"')
        self.assertIn("cannot find the program no-such-program", self.refused("plan", status=127))

    # @mara verifies REQ-SIGNALS
    def test_signal_during_read_version_ends_the_plan(self):
        for action, status in {"exit 3": 3, "echo 0.1.0; exit 0": 128 + signal.SIGTERM}.items():
            with self.subTest(action):
                self.write("0.1.0", f"format = 1\n[release]\ntag = 'v{{version}}'\nread_version = [\"sh -c 'trap \\\"{action}\\\" TERM; echo ready >&2; while :; do sleep 0.02; done'\"]\n")
                process = subprocess.Popen([self.dev, "release", "plan"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.assertEqual(process.stderr.readline(), b"ready\n")
                process.send_signal(signal.SIGTERM)
                out, _ = process.communicate(timeout=10)
                self.assertEqual((process.returncode, out), (status, b""))

    def writer(self, set_version="sh set {version}"):
        """Declares commands that write the version, and logs what they get."""
        pathlib.Path("set").write_text('echo "set:$1:$SHARED:$PWD" >> ../log; echo changing; echo "$1" > version\n')
        self.write("0.1.0", RELEASE.replace('["sh set {version}", "echo \'a {version} b\'"]', json.dumps(set_version)))
        commit("declare")
        self.log.unlink(missing_ok=True)

    # @mara verifies REQ-RELEASE-APPLY
    # @mara verifies REQ-RELEASE-OVERRIDE
    # @mara verifies REQ-SHARED-ENV
    def test_apply_writes_the_planned_version(self):
        self.writer()
        git("tag", "v0.1.0")
        self.add("feat!: a")
        before = git("for-each-ref")
        read = f"read:yes:{self.root}"
        for words, version in {(): "0.2.0", ("--pre", "rc"): "0.2.0-rc.1", ("--version=1.0.0",): "1.0.0"}.items():
            planned = self.next(*words)
            self.log.unlink()
            # The version in the manifest does not matter, so a second run writes the same one.
            for _ in range(2):
                with self.subTest(words):
                    ran = self.call("release", "apply", *words)
                    self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, f"changing\nwrote version {version}\n", ""))
                    self.assertEqual(self.log.read_text().splitlines(), [read, f"set:{version}:yes:{self.root}", read])
                    self.assertEqual((planned, pathlib.Path("version").read_text()), (version, version + "\n"))
                    self.log.unlink()
        self.assertEqual(git("for-each-ref"), before)
        self.assertEqual(git("status", "--porcelain"), "M version")

    # @mara verifies REQ-RELEASE-DRY-RUN
    def test_apply_dry_run_only_prints(self):
        self.writer()
        before = self.state()
        ran = self.call("release", "apply", "--dry-run", "--version", "1.0.0")
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        cwd = f"  cwd: '{self.root}'\n  env: SHARED=yes\n"
        read = "'echo read:$SHARED:$PWD >> ../log; cat version'"
        self.assertEqual(ran.stdout, f"set_version\n{cwd}  run: sh set 1.0.0\n  weight: light\nread_version\n  needs: set_version\n{cwd}  run: sh -c {read}\n  weight: light\n")
        self.assertEqual(self.log.read_text(), f"read:yes:{self.root}\n")
        self.assertEqual(self.state(), before)

    # @mara verifies REQ-RELEASE-APPLY
    def test_apply_stops_if_the_version_is_not_written(self):
        for command, status, problem in (
            ("echo {version}", 2, "set_version did not write version 0.1.1: read_version still prints 0.1.0"),
            (["sh -c 'exit 5' {version}", "sh set {version}"], 5, "set_version: failed with status 5"),
            ("sh -c 'echo broken {version} > version'", 2, "it printed 'broken 0.1.1'"),
            ("no-such-program {version}", 127, "cannot find the program no-such-program"),
        ):
            with self.subTest(command):
                self.writer(command)
                git("tag", "-f", "v0.1.0")
                self.add("fix: a")
                ran = self.call("release", "apply")
                self.assertEqual(ran.returncode, status)
                self.assertIn(problem, ran.stderr)
                self.assertNotIn("wrote", ran.stdout)
                self.assertNotIn("set:", self.log.read_text())

    # @mara verifies REQ-RELEASE-APPLY
    def test_apply_with_nothing_to_write(self):
        self.write("0.1.0", "format = 1\n[release]\ntag = 'v{version}'\nread_version = 'cat version'\n")
        self.assertIn("has no set_version in [release]", self.refused("apply"))
        self.writer()
        git("tag", "v0.1.0")
        self.assertIn("nothing to release, because there is no commit since v0.1.0", self.refused("apply", status=0))
        self.write("0.0.0")
        self.assertIn("this repository is not released", self.refused("apply", status=0))
        self.assertIn("Write its first version", self.refused("apply", "--pre", "rc"))
        self.assertIn("does not accept --json", self.refused("apply", "--json"))
        self.assertNotIn("set:", self.log.read_text())

    # @mara verifies REQ-RELEASE-HISTORY
    def test_apply_needs_the_whole_history(self):
        self.writer()
        remote = self.remote()
        git("tag", "v0.1.0", cwd=remote)
        self.assertIn("Run: git fetch --no-prune --tags -- origin\n", self.refused("apply"))
        git("tag", "v0.1.0", self.first)
        self.assertIn("names " + self.first + " here, but ", self.refused("apply"))
        shallow = os.path.join(self.base, "shallow")
        git("clone", "-q", "--depth", "1", f"file://{remote}", shallow)
        self.assertIn("Run: git fetch --no-prune --unshallow --tags -- origin\n", self.refused("apply", cwd=shallow))
        self.assertNotIn("set:", self.log.read_text())

    # @mara verifies REQ-SIGNALS
    def test_signal_during_set_version_ends_apply(self):
        self.writer("sh -c 'trap \"exit 0\" TERM; echo ready; while :; do sleep 0.02; done' {version}")
        process = subprocess.Popen([self.dev, "release", "apply"], stdout=subprocess.PIPE)
        self.assertEqual(process.stdout.readline(), b"ready\n")
        process.send_signal(signal.SIGTERM)
        out, _ = process.communicate(timeout=10)
        self.assertEqual((process.returncode, out), (128 + signal.SIGTERM, b""))
        # The check after set_version did not start.
        self.assertEqual(self.log.read_text(), f"read:yes:{self.root}\n")

    # @mara verifies REQ-RELEASE-SECTION
    def test_call_without_a_release_or_of_a_missing_action(self):
        self.write("0.1.0", "format = 1\n")
        self.assertIn("dev.toml declares no release", self.refused("plan"))
        self.assertIn("dev.toml declares no release", self.refused("publish"))
        self.assertIn("release needs an action", self.refused())
        self.write("0.1.0", RELEASE + "\n[release.group.a]\nprojects = ['a']\n")
        self.assertIn('unknown key "group"', self.refused("plan"))

    # @mara verifies REQ-HELP
    def test_help(self):
        os.chdir(self.base)
        for words in (("release",), ("release", "plan"), ("release", "apply"), ("release", "publish")):
            ran = self.call(*words, "--help")
            self.assertEqual((ran.returncode, ran.stderr), (0, ""))
            self.assertIn("Usage:\n  dev release plan ", ran.stdout)
            self.assertIn("Examples:\n  dev release plan\n  dev release apply ", ran.stdout)
