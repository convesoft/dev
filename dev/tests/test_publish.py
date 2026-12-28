"""Checks `dev release publish` with real Git, local remotes and a `gh` that keeps its state in a file."""
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys

from support import DevTest, commit, git, title

CONFIG = """format = 1

[env]
SHARED = "yes"

[release]
tag = "v{version}"
read_version = "cat version"
publish = "sh pub {version}"
assets = ["dist/*.gz", "SUMS"]
"""
FILES = ["SUMS", "a.gz", "b.gz"]


class Publish(DevTest):
    def setUp(self):
        self.base = os.path.realpath(self.dir.name)
        self.root = os.path.join(self.base, "a clone")
        self.bare = os.path.join(self.base, "o/r.git")
        self.log = pathlib.Path(self.base, "published")
        tools = os.path.join(self.base, "tools")
        for path in (tools, os.path.join(self.root, "dist")):
            os.makedirs(path)
        fake = pathlib.Path(__file__).with_name("fake_remote.py").read_text()
        for name in ("gh", "ssh"):
            pathlib.Path(tools, name).write_text(f"#!{sys.executable} -ES\n{fake}")
            os.chmod(os.path.join(tools, name), 0o755)
        os.environ.update(PATH=f"{tools}:{os.environ['PATH']}", GIT_SSH_COMMAND="ssh", FAKE_BASE=self.base)
        os.environ.pop("GH_HOST", None)
        # Only a wrong call could use these.
        os.environ.update(GH_REPO="other/repository", GIT_CONFIG_GLOBAL=os.devnull, GIT_ASKPASS="false", SSH_ASKPASS="false")
        os.chdir(self.root)
        git("init", "-q")
        pathlib.Path(".gitignore").write_text("dist\nSUMS\n")
        pathlib.Path("pub").write_text('echo "$*:$SHARED:$(git rev-parse HEAD)" >> ../published; echo publishing; [ ! -e ../broken ]\n')
        for name in ("dist/a.gz", "dist/b.gz", "SUMS"):
            pathlib.Path(name).write_text(name)
        pathlib.Path("dev.toml").write_text(CONFIG)
        pathlib.Path("version").write_text("0.1.0\n")
        self.head = commit("feat: first")
        git("clone", "-q", "--bare", self.root, self.bare)
        git("remote", "add", "origin", "git@github.com:o/r.git")

    def merge(self, version=None, message="fix: more", **files):
        """Makes a commit on the default branch of the remote."""
        if version:
            pathlib.Path("version").write_text(version + "\n")
        for name, text in files.items():
            pathlib.Path(name).write_text(text)
        git("add", "-A")
        # A long message fits into no argument.
        pathlib.Path(self.base, "message").write_text(message)
        git("commit", "-q", "--allow-empty", "-F", os.path.join(self.base, "message"))
        git("push", "-q", self.bare, "HEAD:refs/heads/main")
        self.head = git("rev-parse", "HEAD")
        return self.head

    def fault(self, call, **what):
        pathlib.Path(self.base, "fault.json").write_text(json.dumps({"call": call, **what}))

    def github(self):
        try:
            return json.loads(pathlib.Path(self.base, "github.json").read_text())
        except FileNotFoundError:
            return {"releases": [], "last": 0, "latest": None, "shown": []}

    def store(self, state):
        pathlib.Path(self.base, "github.json").write_text(json.dumps(state))

    def public(self, tag):
        found = [release for release in self.github()["releases"] if release["tag_name"] == tag and not release["draft"]]
        self.assertLessEqual(len(found), 1)
        return found[0] if found else None

    def calls(self):
        log = pathlib.Path(self.base, "calls")
        found = log.read_text().split() if log.exists() else []
        log.unlink(missing_ok=True)
        return found

    def remote_tag(self, tag):
        return git("for-each-ref", "--format=%(objectname)", f"refs/tags/{tag}", cwd=self.bare)

    def publish(self, *words, status=0, **options):
        ran = self.call("release", "publish", *words, **options)
        self.assertEqual(ran.returncode, status, ran.stdout + ran.stderr)
        return ran

    def refused(self, *words, status=2, **options):
        """A refusal says why and changes nothing."""
        before = self.github(), git("for-each-ref", cwd=self.bare), git("for-each-ref")
        self.log.unlink(missing_ok=True)
        ran = self.publish(*words, status=status, **options)
        self.assertEqual((self.github(), git("for-each-ref", cwd=self.bare), git("for-each-ref")), before)
        self.assertFalse(self.log.exists())
        self.assertEqual(ran.stdout, "")
        return ran.stderr

    def assert_released(self, version, files=FILES):
        tag = f"v{version}"
        self.assertEqual((self.remote_tag(tag), git("rev-parse", tag)), (self.head, self.head))
        release = self.public(tag)
        self.assertEqual(sorted(asset["name"] for asset in release["assets"]), files)
        # Nobody ever saw it without its files.
        self.assertEqual([names for shown, names in self.github()["shown"] if shown == tag], [files])
        return release

    # @mara verifies REQ-RELEASE-PUBLISH
    # @mara verifies REQ-RELEASE-DRAFT
    # @mara verifies REQ-RELEASE-REPOSITORY
    # @mara verifies REQ-SHARED-ENV
    def test_publish_does_each_step_once_and_in_order(self):
        ran = self.publish()
        self.assertEqual((ran.stdout, ran.stderr), ("publishing\nreleased v0.1.0: https://github.com/o/r/releases/1\n", ""))
        release = self.assert_released("0.1.0")
        self.assertEqual({key: release[key] for key in ("name", "body", "prerelease", "target_commitish")}, {
            "name": "v0.1.0", "body": f"{title('0.1.0', self.head)}\n\n### 🚀 Features\n\n- first ({self.head[:7]})\n\n### ❤️ Thank You\n\n- t", "prerelease": False, "target_commitish": self.head,
        })
        self.assertEqual([asset["text"] for asset in release["assets"]], ["dist/a.gz", "dist/b.gz", "SUMS"])
        self.assertEqual(self.log.read_text(), f"0.1.0:yes:{self.head}\n")
        self.assertEqual(self.calls(), ["name", "find", "list", "fetch", "fetch", "push", "fetch", "fetch", "find", "list", "draft", "upload", "upload", "upload", "fetch", "fetch", "show"])

    # @mara verifies REQ-RELEASE-PUBLISH
    # @mara verifies REQ-RELEASE-RESUME
    def test_finished_release_stays_as_it_is(self):
        self.publish()
        before = self.github(), git("for-each-ref", cwd=self.bare)
        for change in (lambda: None, lambda: self.merge(), lambda: pathlib.Path("untracked").write_text(""), lambda: shutil.rmtree("dist")):
            change()
            for words in ((), ("--dry-run",)):
                ran = self.publish(*words)
                self.assertEqual((ran.stdout, ran.stderr), ("", "dev: the release v0.1.0 is finished already: https://github.com/o/r/releases/1\n"))
        self.assertEqual(self.log.read_text().count("\n"), 1)
        # A later commit can declare more files. The old release is still finished.
        self.merge(**{"dev.toml": CONFIG.replace('"SUMS"', '"SUMS", "NEW"')})
        self.assertIn("finished already: https://github.com/o/r/releases/1\ndev: it has no file for NEW,", self.publish().stderr)
        self.assertEqual((self.github(), git("tag")), (before[0], "v0.1.0"))

    def stops(self, faults):
        """Lets a new version stop at each of the faults, and finishes it with the same command."""
        for number, (call, what, status, done) in enumerate(faults, 1):
            with self.subTest(call=call, **what):
                version = f"0.{number}.0"
                self.merge(version, message=f"feat!: {number}")
                self.fault(call, **what)
                if status == 0:
                    self.publish()
                else:
                    said = self.publish("--", "x y", status=status).stderr
                    self.assertIn(f"dev: the release {version} is not finished, because ", said)
                    self.assertIn(f"\ndev: {done}. To continue, run this again on the commit {self.head}: dev release publish -- 'x y'\n", said)
                    self.publish("--", "x y")
                self.assertFalse(pathlib.Path(self.base, "fault.json").exists())
                self.assertIn(f"- {number} (", self.assert_released(version)["body"])

    # @mara verifies REQ-RELEASE-RESUME
    # @mara verifies REQ-RELEASE-DRAFT
    def test_rerun_finishes_after_a_failed_call(self):
        tagged = "origin has the tag v0.%d.0"
        self.stops([
            ("push", {"before": True}, 128, "Nothing is certain to be done"),
            ("draft", {"before": True}, 1, f"Done: {tagged % 2}, publish succeeded"),
            ("upload", {"before": True}, 1, f"Done: {tagged % 3}, publish succeeded"),
            ("show", {"before": True}, 1, f"Done: {tagged % 4}, publish succeeded"),
        ])

    # @mara verifies REQ-RELEASE-RESUME
    # @mara verifies REQ-RELEASE-DRAFT
    def test_rerun_finishes_after_a_lost_answer(self):
        self.stops([
            # The tag is there, so there is nothing to repeat.
            ("push", {"after": True}, 0, ""),
            ("draft", {"after": True}, 1, "Done: origin has the tag v0.2.0, publish succeeded"),
            ("upload", {"after": True}, 1, "Done: origin has the tag v0.3.0, publish succeeded"),
            # Everyone sees the release already.
            ("show", {"after": True}, 0, ""),
        ])

    # @mara verifies REQ-RELEASE-RESUME
    # @mara verifies REQ-SIGNALS
    # @mara verifies REQ-EXIT-STATUS
    def test_rerun_finishes_after_a_signal(self):
        term = 128 + signal.SIGTERM

        def then(call, number, **more):
            return f"echo '{json.dumps({'call': call, 'signal': number, **more})}' > '{self.base}/fault.json'"

        self.stops([
            ("push", {"signal": signal.SIGTERM}, term, "Nothing is certain to be done"),
            ("draft", {"signal": signal.SIGTERM}, term, "Done: origin has the tag v0.2.0, publish succeeded"),
            # Ctrl-C ends dev in the way that a shell script notices.
            ("upload", {"signal": signal.SIGINT}, -signal.SIGINT, "Done: origin has the tag v0.3.0, publish succeeded"),
            ("show", {"signal": signal.SIGTERM}, term, "Done: origin has the tag v0.4.0, publish succeeded"),
            # The call fails, and the signal comes while dev looks at what is there.
            ("push", {"before": True, "run": then("fetch", signal.SIGINT, skip=1)}, -signal.SIGINT, "Nothing is certain to be done"),
            ("draft", {"before": True, "run": then("find", signal.SIGINT)}, -signal.SIGINT, "Done: origin has the tag v0.6.0, publish succeeded"),
            ("upload", {"before": True, "run": then("find", signal.SIGTERM)}, term, "Done: origin has the tag v0.7.0, publish succeeded"),
        ])

    # @mara verifies REQ-RELEASE-RESUME
    # @mara verifies REQ-SIGNALS
    def test_rerun_finishes_after_publish_stopped(self):
        broken = pathlib.Path(self.base, "broken")
        broken.write_text("")
        said = self.publish(status=1).stderr
        self.assertIn("because publish failed with status 1\ndev: Done: origin has the tag v0.1.0. To continue,", said)
        self.assertEqual(self.github()["releases"], [])
        broken.unlink()
        # A fresh clone, as in a new CI job, continues too, and gets the tag before publish runs.
        git("tag", "-d", "v0.1.0")
        self.publish()
        self.assert_released("0.1.0")
        # The command handles the signal and succeeds. Nothing more may start.
        self.merge("0.2.0", pub="trap 'exit 0' TERM; echo ready; while :; do sleep 0.02; done\n")
        process = subprocess.Popen([self.dev, "release", "publish"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(process.stdout.readline(), "ready\n")
        process.send_signal(signal.SIGTERM)
        _, said = process.communicate(timeout=10)
        self.assertEqual(process.returncode, 128 + signal.SIGTERM)
        self.assertIn("because a signal stopped publish\ndev: Done: origin has the tag v0.2.0. To continue,", said)
        self.assertIsNone(self.public("v0.2.0"))

    # @mara verifies REQ-RELEASE-RESUME
    def test_failed_lookup_is_no_missing_release(self):
        self.publish()
        for call, fault in (("name", "before"), ("name", "after"), ("find", "before"), ("find", "after"), ("fetch", "before")):
            with self.subTest(call=call, fault=fault):
                if call == "fetch":
                    self.merge("0.2.0")
                self.fault(call, **{fault: True})
                self.assertIn("cannot find out what o/r on github.com has: ", self.refused())
        # GitHub answers 404 too if the token has no right to the releases.
        right = pathlib.Path(self.base, "no-right")
        right.write_text("")
        self.assertIn("has: the login cannot list the releases: gh failed: gh: Not Found (HTTP 404)", self.refused())
        right.unlink()
        self.fault("list", before=True)
        self.assertIn("the login cannot list the releases: gh failed: gh: Internal Server Error (HTTP 500)", self.refused())
        # After publish, a failed lookup must not lead to a second release either.
        self.fault("push", run=f"echo '{json.dumps({'call': 'find', 'before': True})}' > '{self.base}/fault.json'")
        self.assertIn("because gh failed: gh: Internal Server Error (HTTP 500)", self.publish(status=1).stderr)
        self.assertIsNone(self.public("v0.2.0"))
        self.publish()
        self.assert_released("0.2.0")

    # @mara verifies REQ-RELEASE-RESUME
    # @mara verifies REQ-RELEASE-DRAFT
    def test_draft_and_release_without_files_are_not_finished(self):
        draft = {"id": 50, "tag_name": "v0.1.0", "draft": True, "assets": [], "html_url": "x", "upload_url": "x"}
        self.store({**self.github(), "releases": [draft], "last": 50})
        self.publish()
        self.assert_released("0.1.0")
        # The draft of someone else, or of a run that still works, stays as it is.
        self.assertEqual(self.github()["releases"][0], draft)
        # Another program can show a release before its files are there.
        self.merge("0.2.0")
        shown = {**draft, "immutable": True, "id": 60, "tag_name": "v0.2.0", "draft": False, "html_url": "url", "upload_url": "https://uploads.github.com/repos/o/r/releases/60/assets{?name,label}"}
        shown["assets"] = [{"id": 61, "name": "a.gz", "state": "uploaded"}, {"id": 62, "name": "SUMS", "state": "starter"}]
        self.store({**self.github(), "releases": [draft, shown], "last": 70})
        git("update-ref", "refs/tags/v0.2.0", self.head, cwd=self.bare)
        for words in ((), ("--dry-run",)):
            self.assertIn("the release v0.2.0 has no file for SUMS, and GitHub accepts no more files, because it is immutable: url. Release a new version", self.refused(*words))
        shown["immutable"] = False
        self.store({**self.github(), "releases": [draft, shown]})
        dry = self.publish("--dry-run").stdout
        self.assertIn("gh api --hostname github.com --method DELETE repos/o/r/releases/assets/62\n", dry)
        self.assertNotIn("draft=true", dry)
        self.assertEqual(self.publish().stdout, "publishing\nreleased v0.2.0: url\n")
        self.assertEqual(sorted((asset["name"], asset["state"]) for asset in self.public("v0.2.0")["assets"]), [(name, "uploaded") for name in FILES])

    # @mara verifies REQ-RELEASE-TAG-COMMIT
    def test_tag_of_another_commit_stops_before_publish(self):
        pathlib.Path(self.base, "broken").write_text("")
        self.publish(status=1)
        tagged = self.head
        later = self.merge()
        said = self.refused()
        self.assertIn(f"the tag v0.1.0 on origin names the commit {tagged}, not the current one, {later}.", said)
        self.assertIn(f"run: git checkout {tagged} && dev release publish.", said)
        # The remote decides, also without the local tag and with an annotated one.
        git("tag", "-d", "v0.1.0")
        self.assertIn(f"git checkout {tagged} && ", self.refused())
        git("tag", "-f", "-a", "-m", "x", "v0.1.0", tagged, cwd=self.bare)
        self.assertIn(f"git checkout {tagged} && ", self.refused())
        pathlib.Path(self.base, "broken").unlink()
        git("checkout", "-q", tagged)
        self.publish()
        self.assertEqual(self.public("v0.1.0")["target_commitish"], tagged)
        self.assertEqual(git("rev-parse", "v0.1.0"), self.remote_tag("v0.1.0"))

    # @mara verifies REQ-RELEASE-TAG-COMMIT
    def test_wrong_local_tag_stops_before_a_change(self):
        first = self.head
        git("tag", "v0.1.0")
        self.merge()
        self.assertIn(f"the local tag v0.1.0 names the commit {first}, but origin does not have it. If the local tag is wrong, delete it: git tag -d v0.1.0", self.refused())
        git("update-ref", "refs/tags/v0.1.0", self.head, cwd=self.bare)
        self.assertIn("but on origin it names the current one.", self.refused())
        git("tag", "-d", "v0.1.0")
        git("update-ref", "-d", "refs/tags/v0.1.0", cwd=self.bare)
        git("update-ref", "refs/tags/v0.1.0/old", first, cwd=self.bare)
        self.assertIn("Git cannot create the tag v0.1.0 of version 0.1.0, because the tag v0.1.0/old exists", self.refused())
        git("update-ref", "-d", "refs/tags/v0.1.0/old", cwd=self.bare)
        git("tag", "v0.1.0/old")
        for words in ((), ("--dry-run",)):
            self.assertIn("because the tag v0.1.0/old exists here or on the remote", self.refused(*words))

    # @mara verifies REQ-RELEASE-TAG-COMMIT
    def test_tag_that_appears_before_the_push(self):
        other = self.head
        self.merge("0.2.0")
        self.fault("push", run=f"git --git-dir='{self.bare}' update-ref refs/tags/v0.2.0 {other}")
        said = self.publish(status=2).stderr
        self.assertIn(f"names the commit {other}, not the current one, {self.head}.", said)
        self.assertEqual((self.remote_tag("v0.2.0"), self.log.exists(), self.github()["releases"]), (other, False, []))
        # The local tag comes from the remote, so there is nothing to clean up.
        self.assertEqual(git("rev-parse", "v0.2.0"), other)
        # The same commit is no conflict.
        self.merge("0.3.0")
        self.fault("push", run=f"git --git-dir='{self.bare}' update-ref refs/tags/v0.3.0 {self.head}")
        self.publish()
        self.assert_released("0.3.0")

    # @mara verifies REQ-RELEASE-TAG-COMMIT
    # @mara verifies REQ-RELEASE-RESUME
    def test_tag_that_changes_after_the_checks(self):
        other = self.head
        self.merge("0.2.0")
        # A second run in this checkout makes the local tag first.
        self.fault("fetch", skip=1, run=f"git -C '{self.root}' tag v0.2.0 {self.head}")
        self.publish()
        self.assert_released("0.2.0")
        self.merge("0.3.0")
        # The local tag says nothing if it names another commit.
        self.fault("fetch", skip=1, run=f"git -C '{self.root}' tag v0.3.0 {other}")
        self.assertIn(f"the local tag v0.3.0 names the commit {other}, but on origin it names the current one.", self.publish(status=2).stderr)
        self.assertEqual((self.remote_tag("v0.3.0"), self.log.read_text().count("\n")), (self.head, 1))
        git("tag", "-d", "v0.3.0")
        # The rerun gets the tag from the remote, where someone just moved it.
        self.fault("fetch", skip=2, run=f"git --git-dir='{self.bare}' update-ref refs/tags/v0.3.0 {other}")
        self.assertIn(f"the tag v0.3.0 on origin names the commit {other}, not the current one, {self.head}.", self.publish(status=2).stderr)
        self.assertEqual(self.log.read_text().count("\n"), 1)
        self.assertIsNone(self.public("v0.3.0"))
        # Someone moves it during the uploads.
        git("update-ref", "refs/tags/v0.3.0", self.head, cwd=self.bare)
        git("tag", "-d", "v0.3.0")
        self.fault("upload", skip=2, run=f"git --git-dir='{self.bare}' update-ref refs/tags/v0.3.0 {other}")
        self.assertIn(f"because the tag v0.3.0 on origin does not name the commit {self.head} any more\n", self.publish(status=1).stderr)
        self.assertIsNone(self.public("v0.3.0"))

    # @mara verifies REQ-RELEASE-RESUME
    # @mara verifies REQ-RELEASE-DRAFT
    def test_two_runs_at_once_make_one_release(self):
        clone = os.path.join(self.base, "clone")
        shutil.copytree(self.root, clone)
        # The other run does everything while the first one is at this call.
        for number, call in enumerate(("push", "draft", "upload", "show"), 1):
            with self.subTest(call):
                self.merge(f"0.{number}.0")
                git("pull", "-q", self.bare, "main", cwd=clone)
                git("fetch", "-q", "--tags", self.bare, cwd=clone)
                self.fault(call, run=f"cd '{clone}' && '{self.dev}' release publish")
                self.publish()
                self.assert_released(f"0.{number}.0")
        # Without a fixed order.
        self.merge("0.9.0")
        git("pull", "-q", self.bare, "main", cwd=clone)
        git("fetch", "-q", "--tags", self.bare, cwd=clone)
        runs = [subprocess.Popen([self.dev, "release", "publish"], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for cwd in (self.root, clone)]
        said = [run.communicate(timeout=30)[0] for run in runs]
        self.assertEqual([run.returncode for run in runs], [0, 0], said)
        self.assert_released("0.9.0")

    # @mara verifies REQ-RELEASE-MERGED
    def test_only_a_clean_and_merged_commit_is_published(self):
        pathlib.Path("new").write_text("")
        self.assertIn("uncommitted changes. Untracked files count too", self.refused())
        os.unlink("new")
        # An unreadable directory holding a modified tracked file still blocks publication.
        pathlib.Path("vendor").mkdir()
        pathlib.Path("vendor/file").write_text("merged")
        git("add", "vendor/file")
        self.merge(**{".gitignore": "dist\nSUMS\nvendor/\n"})
        pathlib.Path("vendor/file").write_text("changed")
        os.chmod("vendor", 0)
        try:
            self.assertIn("uncommitted changes", self.refused("--dry-run"))
        finally:
            os.chmod("vendor", 0o755)
        pathlib.Path("vendor/file").write_text("merged")
        pathlib.Path("pub").write_text("true\n")
        self.assertIn("uncommitted changes", self.refused())
        git("commit", "-qam", "fix: here only")
        head = git("rev-parse", "HEAD")
        self.assertIn(f"the branch main of origin does not contain the current commit, {head}. Merge it first", self.refused())
        # The local name of the branch is old, and the remote knows better.
        git("update-ref", "refs/remotes/origin/main", head)
        self.assertIn("Merge it first", self.refused())
        # The default branch goes on with a commit that is not here yet.
        git("reset", "-q", "--hard", self.head)
        tree = git("rev-parse", "HEAD^{tree}")
        newer = git("commit-tree", "-p", "HEAD", "-m", "x", tree, cwd=self.bare)
        git("update-ref", "refs/heads/trunk", newer, cwd=self.bare)
        git("symbolic-ref", "HEAD", "refs/heads/trunk", cwd=self.bare)
        git("update-ref", "-d", "refs/heads/main", cwd=self.bare)
        self.publish()
        self.assert_released("0.1.0")
        self.assertEqual(git("for-each-ref", "--format=%(refname)"), "refs/heads/main\nrefs/remotes/origin/main\nrefs/tags/v0.1.0")

    # @mara verifies REQ-RELEASE-MERGED
    def test_staged_change_counts_without_its_working_copy(self):
        text = pathlib.Path("pub").read_text()
        pathlib.Path("pub").write_text("true\n")
        git("add", "pub")
        pathlib.Path("pub").write_text(text)
        self.assertEqual(git("diff", "HEAD"), "")
        self.assertIn("uncommitted changes", self.refused())
        # The user told Git to ignore this one.
        git("reset", "-q", "--hard")
        git("update-index", "--assume-unchanged", "version")
        pathlib.Path("version").write_text("0.1.0\n\n")
        self.publish()
        self.assert_released("0.1.0")

    # @mara verifies REQ-RELEASE-MERGED
    def test_replaced_commit_is_not_published(self):
        self.merge(**{"dev.toml": CONFIG.replace('"cat version"', '"git show HEAD:version"')})
        pathlib.Path("version").write_text("0.9.0\n")
        other = commit("feat: not merged")
        git("reset", "-q", "--hard", self.head)
        git("replace", self.head, other)
        # The files are those of the merged commit first, and then those of the other one.
        for _ in range(2):
            for words in ((), ("--dry-run",)):
                self.assertIn(f"git replace shows other objects in {self.root} than a push sends.", self.refused(*words))
            git("reset", "-q", "--hard")
            self.assertEqual(git("status", "--porcelain"), "")
        git("replace", "-d", self.head)
        git("reset", "-q", "--hard")
        self.publish()
        self.assert_released("0.1.0")

    # @mara verifies REQ-RELEASE-MERGED
    def test_replaced_commit_of_a_submodule_is_not_published(self):
        # One submodule in another, because each repository has replacements of its own.
        for name, inner in (("deep", None), ("sub", "deep")):
            source = os.path.join(self.base, name)
            git("init", "-q", source)
            pathlib.Path(source, "file").write_text("merged\n")
            if inner:
                git("-c", "protocol.file.allow=always", "submodule", "add", "-q", os.path.join(self.base, inner), inner, cwd=source)
            commit("feat: x", cwd=source)
        git("-c", "protocol.file.allow=always", "submodule", "add", "-q", os.path.join(self.base, "sub"), "sub")
        git("-c", "protocol.file.allow=always", "submodule", "update", "-q", "--init", "--recursive")
        self.merge(**{"dev.toml": CONFIG.replace('"SUMS"', '"sub/deep/file"')})
        for name in ("sub", "sub/deep"):
            with self.subTest(name):
                tree = os.path.join(self.root, name)
                merged = git("rev-parse", "HEAD", cwd=tree)
                pathlib.Path(tree, "file").write_text("not merged\n")
                other = commit("feat: not merged", cwd=tree)
                git("reset", "-q", "--hard", merged, cwd=tree)
                git("replace", merged, other, cwd=tree)
                git("reset", "-q", "--hard", cwd=tree)
                self.assertEqual(git("status", "--porcelain"), "")
                self.assertIn(f"git replace shows other objects in {tree} than a push sends.", self.refused())
                git("replace", "-d", merged, cwd=tree)
                git("reset", "-q", "--hard", cwd=tree)
        self.publish()
        self.assertEqual([asset["text"] for asset in self.public("v0.1.0")["assets"]], ["dist/a.gz", "dist/b.gz", "merged\n"])

    # @mara verifies REQ-RELEASE-MERGED
    def test_checkout_that_changes_during_the_run(self):
        move = f"git -C '{self.root}' -c user.name=t -c user.email=t@example.invalid commit -q --allow-empty -m x"
        # In read_version, during the checks, and while the tag is on its way.
        read = pathlib.Path(self.base, "read")
        self.merge(**{"dev.toml": CONFIG.replace('"cat version"', '["cat version", "sh -c \'[ ! -e ../read ] || sh ../read\'"]')})
        read.write_text(f"rm ../read; {move} >&2")
        for call, skip, run, why, tagged in (
            (None, 0, "", "the checkout is now at the commit ", False),
            ("name", 0, move, "the checkout is now at the commit ", False),
            ("fetch", 1, f"touch '{self.root}/new'", "the checkout has uncommitted changes now", False),
            ("push", 0, move, "the checkout is now at the commit ", True),
            ("fetch", 1, f"touch '{self.root}/new'", "the checkout has uncommitted changes now", True),
        ):
            with self.subTest(call=call, tagged=tagged):
                if call:
                    self.fault(call, skip=skip, run=run)
                said = self.publish(status=1).stderr
                self.assertIn(f"dev: the release 0.1.0 is not finished, because {why}", said)
                self.assertIn(f"To continue, run this again on the commit {self.head}: dev release publish\n", said)
                self.assertEqual((self.remote_tag("v0.1.0"), self.log.exists()), (self.head if tagged else "", False))
                pathlib.Path("new").unlink(missing_ok=True)
                git("reset", "-q", "--hard", self.head)
        self.publish()
        self.assert_released("0.1.0")

    # @mara verifies REQ-RELEASE-ARGUMENTS
    def test_arguments_go_to_publish(self):
        self.merge(**{"dev.toml": CONFIG.replace("sh pub {version}", "sh pub {args} {version}")})
        self.publish("--", "--tag", "a  b", "{version}", "--dry-run")
        self.assertEqual(self.log.read_text(), f"--tag a  b {{version}} --dry-run 0.1.0:yes:{self.head}\n")
        self.merge("0.2.0", **{"dev.toml": CONFIG.replace('"sh pub {version}"', '["sh pub {version}", "true"]')})
        self.assertIn("publish has several commands and none contains {args}", self.refused("--", "x"))
        self.merge(**{"dev.toml": CONFIG.replace('publish = "sh pub {version}"\n', "")})
        self.assertIn("[release] has no publish", self.refused("--", "x"))
        for word in ("x", "--version", "--json"):
            self.assertIn(f"release publish does not accept {word}.", self.refused(word))
        # A repository that only has a GitHub release needs no publish.
        self.publish()
        self.assert_released("0.2.0")

    # @mara verifies REQ-RELEASE-PUBLISH-DRY-RUN
    # @mara verifies REQ-RELEASE-PLAN
    def test_dry_run_prints_the_steps_and_runs_none(self):
        before = git("for-each-ref", cwd=self.bare)
        ran = self.publish("--dry-run", "--", "x y")
        self.assertEqual(ran.stderr, "")
        runs = [line[len("  run: "):] for line in ran.stdout.splitlines() if line.startswith("  run: ")]
        self.assertEqual(runs[:3], [f"git -c remote.origin.mirror=false -c push.pushOption= push --no-follow-tags --no-signed --no-recurse-submodules -- origin {self.head}:refs/tags/v0.1.0", "git fetch --no-tags --no-prune --no-recurse-submodules --no-write-fetch-head -- origin refs/tags/v0.1.0:refs/tags/v0.1.0", "sh pub 0.1.0 'x y'"])
        self.assertIn("--method POST repos/o/r/releases -f tag_name=v0.1.0 ", runs[3])
        self.assertIn(f"--input '{self.root}/dist/a.gz' --jq .state 'UPLOAD_URL?name=a.gz'", runs[4])
        self.assertIn("--method PATCH repos/o/r/releases/ID ", runs[7])
        self.assertIn(" -f body=NOTES ", runs[7])
        self.assertEqual(len(runs), 8)
        self.assertEqual((self.github()["releases"], git("tag"), git("for-each-ref", cwd=self.bare), self.log.exists()), ([], "", before, False))
        # A call that would be refused is refused in the same way, and what is done is left out.
        pathlib.Path("new").write_text("")
        self.assertIn("uncommitted changes", self.refused("--dry-run"))
        os.unlink("new")
        self.fault("draft", before=True)
        self.publish(status=1)
        self.assertNotIn("run: git ", self.publish("--dry-run").stdout)

    # @mara verifies REQ-RELEASE-NEVER
    def test_version_zero_is_never_published(self):
        self.merge("0.0.0")
        os.environ["PATH"] = os.environ["PATH"].split(":", 1)[1]
        self.assertIn("this repository is not released", self.refused(status=0))
        self.assertEqual(self.calls(), [])

    # @mara verifies REQ-RELEASE-LATEST
    # @mara verifies REQ-RELEASE-NOTES
    def test_latest_release_and_prerelease(self):
        self.publish()
        old = self.merge("0.2.0", message="feat: old")
        self.fault("draft", before=True)
        self.publish(status=1)
        self.merge("0.3.0", message="feat: new")
        self.publish()
        self.assertEqual(self.github()["latest"], "v0.3.0")
        self.merge("0.4.0-rc.1", message="feat: next")
        self.publish()
        release = self.assert_released("0.4.0-rc.1")
        self.assertEqual((release["prerelease"], self.github()["latest"]), (True, "v0.3.0"))
        self.assertEqual(release["body"], f"{title('0.4.0-rc.1', self.head)}\n\n### 🚀 Features\n\n- next ({self.head[:7]})\n\n### ❤️ Thank You\n\n- t")
        # An older one gets finished, and starts its notes where it would have.
        git("checkout", "-q", old)
        self.publish()
        self.assertEqual((self.public("v0.2.0")["body"], self.github()["latest"]), (f"{title('0.2.0', old)}\n\n### 🚀 Features\n\n- old ({old[:7]})\n\n### ❤️ Thank You\n\n- t", "v0.3.0"))
        # A higher version can come out while the files are on their way.
        git("checkout", "-q", "main")
        self.merge("0.5.0")
        self.fault("upload", run=f"git --git-dir='{self.bare}' update-ref refs/tags/v0.6.0 {self.head}")
        self.publish()
        self.assert_released("0.5.0")
        self.assertEqual(self.github()["latest"], "v0.3.0")

    # @mara verifies REQ-RELEASE-ASSETS
    def test_files_of_a_release(self):
        for name in ("-x.gz", ".hidden.gz"):
            pathlib.Path("dist", name).write_text(name)
        os.mkdir("dist/directory.gz")
        self.merge(**{"dev.toml": CONFIG.replace('"SUMS"', '"SUMS", "dist/*.gz", "dist/[a].gz", "dist/*/*.gz"')})
        self.assertIn("there is no file for 'dist/*/*.gz' in assets", self.refused())
        pathlib.Path("dist/directory.gz/c.gz").write_text("c")
        self.publish()
        found = {asset["name"]: asset["text"] for asset in self.public("v0.1.0")["assets"]}
        self.assertEqual(found, {"-x.gz": "-x.gz", "a.gz": "dist/a.gz", "b.gz": "dist/b.gz", "c.gz": "c", "SUMS": "SUMS"})
        self.merge("0.2.0")
        for name, text, problem in (
            ("dist/e.gz", "", "e.gz' in assets is empty"),
            ("dist/a b.gz", "x", "GitHub would change the name of the file "),
            ("dist/a+b.gz", "x", "A name can have the letters a-z and A-Z, digits, - and _, and single dots between them"),
            ("dist/directory.gz/a.gz", "x", "two files in assets have the same name: "),
        ):
            with self.subTest(name):
                pathlib.Path(name).write_text(text)
                self.assertIn(problem, self.refused())
                os.unlink(name)
        os.symlink("nowhere", "dist/link.gz")
        self.assertIn("dist/link.gz', which assets of [release] names: No such file or directory", self.refused())
        os.unlink("dist/link.gz")
        for name in ("dist/b.gz", "dist/directory.gz"):
            with self.subTest(name):
                mode = os.stat(name).st_mode
                os.chmod(name, 0)
                self.assertIn(f"{name}', which assets of [release] names: Permission denied", self.refused())
                os.chmod(name, mode)
        os.unlink("SUMS")
        self.assertIn("there is no file for SUMS in assets of [release]", self.refused())
        shutil.rmtree("dist")
        self.assertIn("there is no file for 'dist/*.gz' in assets", self.refused())

    # @mara verifies REQ-RELEASE-REPOSITORY
    def test_remote_must_be_one_repository_on_github(self):
        for url, problem in {
            self.bare: "is not on GitHub, but leads to a directory",
            "https://user:secret@gitlab.com/o/r": "is on the host gitlab.com, which is not GitHub",
            "git@github.com:r.git": "names no repository on github.com",
        }.items():
            with self.subTest(url):
                git("remote", "set-url", "origin", url)
                said = self.refused()
                self.assertIn(problem, said)
                self.assertNotIn("secret", said)
        git("remote", "set-url", "origin", "git@github.com:o/r.git")
        git("remote", "set-url", "--push", "origin", "git@github.com:fork/r.git")
        self.assertIn("the remote origin reads from o/r, but pushes to fork/r", self.refused())
        self.assertEqual(self.calls(), [])
        git("config", "--unset", "remote.origin.pushurl")
        # Another remote does not matter, and neither does what `gh repo set-default` wrote.
        git("remote", "add", "upstream", "git@github.com:up/stream.git")
        git("config", "remote.upstream.gh-resolved", "base")
        pathlib.Path(self.base, "logged-out").write_text("")
        self.assertIn("please run:  gh auth login", self.refused())
        os.unlink(os.path.join(self.base, "logged-out"))
        os.unlink(os.path.join(self.base, "tools/gh"))
        if not shutil.which("gh"):
            self.assertIn("cannot find the program gh", self.refused())
        git("remote", "remove", "upstream")
        # GitHub ignores the case of its names.
        shutil.copy(os.path.join(self.base, "tools/ssh"), os.path.join(self.base, "tools/gh"))
        git("remote", "set-url", "origin", "https://github.com/O/R")
        git("remote", "set-url", "--push", "origin", "git@github.com:o/r.git")
        git("config", "url.git@github.com:.insteadOf", "https://github.com/")
        self.publish()
        self.assert_released("0.1.0")
        git("remote", "remove", "origin")
        self.assertIn("the repository has no remote", self.refused())

    # @mara verifies REQ-RELEASE-PUBLISH
    # @mara verifies REQ-RELEASE-TAG-COMMIT
    def test_configuration_of_the_user_changes_nothing(self):
        config = pathlib.Path(self.base, "config")
        config.write_text("""
            [tag]\ngpgSign = true\nforceSignAnnotated = true\n[push]\nfollowTags = true\ngpgSign = true\npushOption = x\nrecurseSubmodules = check
            [remote "origin"]\nmirror = true\npush = HEAD:refs/heads/wrong\ntagOpt = --tags\nprune = true\n[fetch]\nprune = true\npruneTags = true
            [gpg]\nprogram = false\n[core]\neditor = false\n[status]\nshowUntrackedFiles = no
        """)
        git("tag", "-a", "-m", "x", "mine")
        # A hook of another repository sets these.
        other = os.path.join(self.base, "other")
        git("init", "-q", other)
        env = {**os.environ, "GIT_CONFIG_GLOBAL": str(config), "GIT_DIR": os.path.join(other, ".git"), "GIT_WORK_TREE": other}
        self.fault("draft", before=True)
        self.publish(status=1, env=env)
        git("tag", "-d", "v0.1.0")
        pathlib.Path("new").write_text("")
        self.assertIn("uncommitted", self.refused(env=env))
        os.unlink("new")
        self.publish(env=env)
        self.assert_released("0.1.0")
        # The command sees this repository too.
        self.assertEqual(self.log.read_text(), f"0.1.0:yes:{self.head}\n")
        self.assertEqual(git("for-each-ref", "--format=%(refname)", cwd=self.bare), "refs/heads/main\nrefs/tags/v0.1.0")
        self.assertEqual(git("tag"), "mine\nv0.1.0")

    # @mara verifies REQ-RELEASE-PUBLISH
    # @mara verifies REQ-RELEASE-HISTORY
    def test_checkout_of_a_ci_job(self):
        self.publish()
        self.merge("0.2.0")
        self.fault("draft", before=True)
        self.publish(status=1)
        for depth, options in {"1": ["--depth", "1"], "0": []}.items():
            clone = os.path.join(self.base, f"depth-{depth}")
            git("clone", "-q", *options, "--no-checkout", f"file://{self.bare}", clone)
            git("checkout", "-q", "--detach", self.head, cwd=clone)
            git("remote", "set-url", "origin", "git@github.com:o/r.git", cwd=clone)
            git("remote", "set-head", "origin", "--delete", cwd=clone)
            shutil.copytree("dist", os.path.join(clone, "dist"))
            shutil.copy("SUMS", clone)
        self.assertIn("this is a shallow clone, which lacks commits. Run: git fetch ", self.refused(cwd=os.path.join(self.base, "depth-1")))
        self.publish(cwd=os.path.join(self.base, "depth-0"), stdin=subprocess.DEVNULL)
        self.assert_released("0.2.0")

    # @mara verifies REQ-RELEASE-NOTES
    def test_notes_that_are_too_long(self):
        self.merge("0.2.0", message="fix: " + "x" * 125_000)
        self.assertRegex(self.refused(), "the notes have 125[0-9]{3} characters, and GitHub accepts 125000")
        self.merge(message="fix: " + "ä" * 70_000)
        git("tag", "v0.1.0", "HEAD~1")
        git("push", "-q", self.bare, "v0.1.0")
        self.assertRegex(self.refused(), "the notes have 140[0-9]{3} bytes")
        # The names count too.
        git("push", "-q", self.bare, "HEAD:refs/tags/v0.1.1")
        git("fetch", "-q", self.bare, "refs/tags/v0.1.1:refs/tags/v0.1.1")
        self.merge(message="fix: a\n\n" + "\n".join(f"Co-authored-by: {i:05} {'n' * 994} <n@example.invalid>" for i in range(125)))
        self.assertRegex(self.refused(), "the notes have 125[0-9]{3} characters")
