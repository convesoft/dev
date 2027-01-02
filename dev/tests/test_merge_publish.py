"""Checks `dev merge` against a bare repository on disk that stands for the remote."""
import os
import pathlib
import shutil
import signal
import subprocess
import time

from support import DevTest, commit, git

CONFIG = """format = 1

[task.check]
run = "sh ../../../control/check"
weight = "light"

[verify]
checks = ["check"]

[merge]
branch = "main"
"""

# What each check sees. `control/during`, if it exists, then acts in the candidate.
CHECK = """#!/bin/sh
git rev-parse HEAD >>"%(control)s/checked"
pwd >>"%(control)s/places"
[ ! -e "%(control)s/during" ] || . "%(control)s/during"
"""

# Git as `dev` finds it. It notes every contact with the remote, and `control/push` can replace a push.
GIT = """#!/bin/sh
for word; do
	case "$word" in
	push | fetch | cherry-pick) [ ! -e "%(control)s/slow-$word" ] || { "%(control)s/linger" & echo $! >"%(control)s/child"; wait; } ;;
	esac
	case "$word" in
	push) echo push >>"%(control)s/calls"; [ ! -e "%(control)s/push" ] || . "%(control)s/push" ;;
	ls-remote | fetch)
		echo "$word" >>"%(control)s/calls"
		if [ -e "%(control)s/offline" ]; then echo "fatal: no network" >&2; exit 128; fi
		;;
	esac
done
exec "%(git)s" "$@"
"""


class MergePublishTest(DevTest):
    def setUp(self):
        self.base = pathlib.Path(self.dir.name, self._testMethodName).resolve()
        self.control, self.remote, self.repo, self.state = (self.base / name for name in ("control", "remote.git", "repo", "state"))
        tools = self.base / "tools"
        for folder in (self.control, tools):
            folder.mkdir(parents=True)
        values = {"control": self.control, "git": shutil.which("git")}
        (self.control / "check").write_text(CHECK % values)
        (tools / "git").write_text(GIT % values)
        (tools / "git").chmod(0o755)

        (self.control / "linger").write_text("#!/bin/sh\nexec sleep 30\n")
        (self.control / "linger").chmod(0o755)
        git("init", "-q", "--bare", "-b", "main", str(self.remote), cwd=self.base)
        hook = self.remote / "hooks/post-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(f'#!/bin/sh\ncat >>"{self.control}/updates"\n')
        hook.chmod(0o755)
        git("init", "-q", "-b", "main", str(self.repo), cwd=self.base)
        for key, value in (("user.name", "Test"), ("user.email", "test@example.com")):
            git("config", key, value, cwd=self.repo)
        self.configure(CONFIG)
        (self.repo / "file").write_text("one\n")
        self.first = commit("feat: first", cwd=self.repo)
        git("remote", "add", "origin", str(self.remote), cwd=self.repo)
        git("push", "-q", "origin", "main", cwd=self.repo)
        (self.control / "updates").unlink()
        git("switch", "-q", "-c", "work", cwd=self.repo)
        (self.repo / "new").write_text("new\n")
        self.change = commit("feat: change", cwd=self.repo)
        self.env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        self.env.update(PATH=f"{tools}{os.pathsep}{os.environ['PATH']}", XDG_STATE_HOME=str(self.state),
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

    def configure(self, text):
        (self.repo / "dev.toml").write_text(text.replace("../../../control/check", str(self.control / "check")))

    def during(self, text):
        (self.control / "during").write_text(text)

    def merge(self, *words, status=0):
        ran = self.call("merge", *words, cwd=self.repo, env=self.env)
        self.assertEqual(ran.returncode, status, ran.stdout + ran.stderr)
        self.assert_no_candidate()
        return ran

    def assert_no_candidate(self):
        self.assertEqual(len(git("worktree", "list", "--porcelain", cwd=self.repo).split("\n\n")), 1)
        self.assertEqual(list((self.state / "dev/merge").glob("*")), [])

    def lines(self, name):
        file = self.control / name
        return file.read_text().splitlines() if file.exists() else []

    def tip(self):
        return git("rev-parse", "refs/heads/main", cwd=self.remote)

    def parents(self, id):
        return git("rev-list", "--parents", "-1", id, cwd=self.remote).split()[1:]

    def assert_nothing_published(self, base=None):
        self.assertEqual(self.tip(), base or self.first)
        self.assertEqual(self.lines("updates"), [])

    def another(self, name="other"):
        """A commit on `main` that someone else can push at any time."""
        git("switch", "-q", "--detach", self.first, cwd=self.repo)
        (self.repo / name).write_text(name)
        id = commit(f"feat: {name}", cwd=self.repo)
        git("switch", "-q", "work", cwd=self.repo)
        return id

    # @mara verifies REQ-MERGE-PUBLISH
    def test_publishes_the_tested_commit_once_and_a_retry_changes_nothing(self):
        branches = git("for-each-ref", "refs/heads", "refs/tags", cwd=self.repo)
        ran = self.merge()
        self.assertEqual(self.lines("checked"), [self.tip()])
        self.assertEqual(len(self.lines("updates")), 1)
        self.assertEqual(self.parents(self.tip()), [self.first, self.change])
        self.assertEqual(ran.stdout, f"published {self.tip()} to main of origin\n")
        self.assertEqual(git("for-each-ref", "refs/heads", "refs/tags", cwd=self.repo), branches)
        self.assertEqual(git("rev-parse", "HEAD", cwd=self.repo), self.change)
        self.assertNotIn(str(self.remote), ran.stdout + ran.stderr)

        published = self.tip()
        again = self.merge()
        self.assertEqual(again.stdout, f"already merged: {self.change} is in main of origin\n")
        self.assertEqual((self.tip(), len(self.lines("checked")), self.lines("calls").count("push")), (published, 1, 1))

    # @mara verifies REQ-MERGE-PLAN
    def test_a_preview_shows_the_checks_of_the_candidate_and_changes_nothing(self):
        git("push", "-q", "origin", f"{self.another()}:main", cwd=self.repo)
        git("update-ref", "refs/remotes/origin/main", self.first, cwd=self.repo)
        refs = git("for-each-ref", cwd=self.repo)
        (self.control / "updates").unlink()
        base = self.tip()
        ran = self.merge("--plan")
        self.assertIn(f"{self.change} with main of origin at {base}", ran.stderr)
        self.assertIn("check\n  cwd:", ran.stdout)
        self.assertIn("  cache: run, because", ran.stdout)
        self.assertEqual(self.lines("checked"), [])
        self.assertNotIn("push", self.lines("calls"))
        self.assert_nothing_published(base)
        self.assertEqual(git("for-each-ref", cwd=self.repo), refs)

    # @mara verifies REQ-MERGE-PLAN
    # @mara verifies REQ-MERGE-PUBLISH
    def test_a_conflict_names_the_file(self):
        git("switch", "-q", "--detach", self.first, cwd=self.repo)
        (self.repo / "new").write_text("another\n")
        git("push", "-q", "origin", f"{commit('feat: same file', cwd=self.repo)}:main", cwd=self.repo)
        (self.control / "updates").unlink()
        git("switch", "-q", "work", cwd=self.repo)
        base = self.tip()
        for words in (["--plan"], []):
            with self.subTest(words):
                self.assertIn("conflicts with the base or an earlier submission in new", self.merge(*words, status=1).stderr)
                self.assertEqual(self.lines("checked"), [])
                self.assert_nothing_published(base)

    # @mara verifies REQ-MERGE-OPT-IN
    def test_a_repository_without_a_branch_or_a_check_publishes_nothing(self):
        cases = (
            ("no branch", CONFIG.split("[merge]")[0], "Add [merge] with branch"),
            ("no checks", CONFIG.split("[verify]")[0] + '[merge]\nbranch = "main"\n', "no [verify] section"),
            ("empty checks", CONFIG.replace('["check"]', "[]"), "is an empty list"),
            ("a group of nothing", CONFIG.replace('["check"]', '["group"]') + '\n[task.group]\nneeds = []\n', "nothing to run"),
            ("a task named merge", CONFIG + '\n[task.merge]\nrun = "true"\n', "Rename the task and update references"),
            ("a pattern", CONFIG.replace('"main"', '"release/*"'), "the name of one branch"),
            ("a full name", CONFIG.replace('"main"', '"refs/heads/main"'), "the name of one branch"),
            ("an unknown key", CONFIG + 'force = true\n', "force"),
        )
        for name, text, message in cases:
            with self.subTest(name):
                self.configure(text)
                git("commit", "-qam", "chore: configure", cwd=self.repo)
                for words in ([], ["--plan"]):
                    self.assertIn(message, self.merge(*words, status=2).stderr)
                git("reset", "-q", "--hard", self.change, cwd=self.repo)
        self.assertIn("accepts only --plan", self.merge("--force", status=2).stderr)
        self.assertEqual(self.lines("calls"), [])
        self.assert_nothing_published()

    # @mara verifies REQ-MERGE-OPT-IN
    def test_a_missing_branch_or_a_second_address_is_refused(self):
        self.configure(CONFIG.replace('"main"', '"gone"'))
        git("commit", "-qa", "--amend", "-m", "feat: change", cwd=self.repo)
        self.assertIn("origin has no branch gone", self.merge(status=1).stderr)
        git("reset", "-q", "--hard", self.change, cwd=self.repo)
        for url in (self.remote, self.base / "other.git"):
            git("remote", "set-url", "--add", "--push", "origin", str(url), cwd=self.repo)
        self.assertIn("has 2 addresses to push to", self.merge(status=2).stderr)
        self.assert_nothing_published()

    # @mara verifies REQ-MERGE-PUBLISH
    def test_uncommitted_files_and_unreviewed_history_are_refused(self):
        for name in ("file", "untracked"):
            with self.subTest(name):
                (self.repo / name).write_text("changed\n")
                self.assertIn("changes that are not in it", self.merge(status=2).stderr)
                git("clean", "-qf", cwd=self.repo)
                git("checkout", "-q", "--", ".", cwd=self.repo)
        self.assertEqual(self.lines("calls"), [])
        (self.repo / "second").write_text("second\n")
        commit("feat: second", cwd=self.repo)
        self.assertIn(f"also brings the commit {self.change}", self.merge(status=1).stderr)
        self.assertEqual(self.lines("checked"), [])
        self.assert_nothing_published()

    # @mara verifies REQ-MERGE-PUBLISH
    def test_a_failed_check_publishes_nothing(self):
        self.during("exit 7\n")
        self.merge(status=7)
        self.assertEqual(len(self.lines("checked")), 1)
        self.assertNotIn("push", self.lines("calls"))
        self.assert_nothing_published()

    # @mara verifies REQ-MERGE-PUBLISH
    def test_a_check_that_changes_the_candidate_publishes_nothing(self):
        for name, change in (("file", "echo changed >file"), ("commit", "git -c user.name=a -c user.email=a@b commit -q --allow-empty -m more")):
            with self.subTest(name):
                self.during(change + "\n")
                self.assertIn("what passed is not what would be published", self.merge(status=1).stderr)
                self.assert_nothing_published()
        self.during("echo result >untracked\n")
        self.merge()
        self.assertEqual(self.lines("checked")[-1], self.tip())

    # @mara verifies REQ-MERGE-PUBLISH
    def test_a_branch_that_moved_is_checked_again_and_never_overwritten(self):
        other = self.another()
        self.during(f'[ -e "{self.control}/moved" ] || {{ touch "{self.control}/moved"; git push -q origin {other}:main; }}\n')
        ran = self.merge()
        self.assertIn("main of origin moved, so the merge starts again", ran.stderr)
        checked = self.lines("checked")
        self.assertEqual(len(checked), 2)
        self.assertEqual(checked[1], self.tip())
        self.assertEqual(self.parents(self.tip()), [other, self.change])
        self.assertEqual([line.split()[1] for line in self.lines("updates")], [other, self.tip()])

    # @mara verifies REQ-MERGE-PUBLISH
    def test_a_branch_that_moves_back_is_not_restored(self):
        git("push", "-q", "origin", f"{self.another()}:main", cwd=self.repo)
        git("switch", "-q", "--detach", self.tip(), cwd=self.repo)
        (self.repo / "on-top").write_text("on top\n")
        commit("feat: on top", cwd=self.repo)
        (self.control / "updates").unlink()
        self.during(f'git push -q --force origin {self.first}:main\n')
        ran = self.merge(status=1)
        self.assertIn("starts again", ran.stderr)
        self.assertIn("also brings the commit", ran.stderr)
        self.assertEqual(self.tip(), self.first)
        self.assertEqual(len(self.lines("updates")), 1)

    # @mara verifies REQ-MERGE-PUBLISH
    def test_a_branch_that_keeps_moving_ends_the_merge(self):
        self.during(f'''tree=$(git --git-dir "{self.remote}" rev-parse "main^{{tree}}")
next=$(GIT_AUTHOR_NAME=a GIT_AUTHOR_EMAIL=a@b GIT_COMMITTER_NAME=a GIT_COMMITTER_EMAIL=a@b git --git-dir "{self.remote}" commit-tree -p main -m next "$tree")
git --git-dir "{self.remote}" update-ref refs/heads/main "$next"
''')
        self.assertIn("moved 5 times", self.merge(status=1).stderr)
        self.assertEqual(len(self.lines("checked")), 5)
        self.assertEqual(self.lines("updates"), [])

    # @mara verifies REQ-MERGE-PUBLISH
    def test_a_refusal_of_the_remote_shows_its_reason(self):
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\necho 'main is protected today' >&2\nexit 1\n")
        hook.chmod(0o755)
        ran = self.merge(status=1)
        self.assertIn("origin refused to update main", ran.stderr)
        self.assertIn("main is protected today", ran.stderr)
        self.assertNotIn("cannot tell", ran.stderr)
        self.assertEqual(ran.stdout, "")
        self.assert_nothing_published()

    # @mara verifies REQ-MERGE-PUBLISH
    def test_a_remote_without_write_permission_is_no_success(self):
        folders = [self.remote / "refs/heads", self.remote / "objects"]
        for folder in folders:
            folder.chmod(0o555)
        try:
            ran = self.merge(status=1)
        finally:
            for folder in folders:
                folder.chmod(0o755)
        self.assertEqual(ran.stdout, "")
        self.assertIn("origin refused to update main", ran.stderr)
        self.assertIn("unable to", ran.stderr)
        self.assert_nothing_published()

    # @mara verifies REQ-MERGE-PUBLISH
    def test_a_lost_answer_is_settled_by_asking_the_remote(self):
        push = self.control / "push"
        real = shutil.which("git")
        push.write_text(f'"{real}" "$@" >/dev/null 2>&1\nexit 128\n')
        ran = self.merge()
        self.assertEqual(ran.stdout, f"published {self.tip()} to main of origin\n")
        self.assertEqual((len(self.lines("checked")), len(self.lines("updates"))), (1, 1))

    # @mara verifies REQ-MERGE-PUBLISH
    def test_an_unknown_outcome_stays_unknown_until_a_retry(self):
        push = self.control / "push"
        push.write_text("echo 'fatal: the remote end hung up' >&2\nexit 128\n")
        ran = self.merge(status=1)
        self.assertIn("cannot tell whether", ran.stderr)
        self.assertIn("the remote end hung up", ran.stderr)
        self.assertEqual(ran.stdout, "")
        self.assert_nothing_published()

        real = shutil.which("git")
        push.write_text(f'"{real}" "$@" >/dev/null 2>&1\ntouch "{self.control}/offline"\nexit 128\n')
        ran = self.merge(status=1)
        self.assertIn("cannot tell whether", ran.stderr)
        self.assertEqual(ran.stdout, "")
        self.assertIn("cannot read main of origin", self.merge(status=1).stderr)
        (self.control / "offline").unlink()
        checks = len(self.lines("checked"))
        self.assertIn("already merged", self.merge().stdout)
        self.assertEqual((len(self.lines("checked")), len(self.lines("updates"))), (checks, 1))

    # @mara verifies REQ-MERGE-PUBLISH
    def test_setup_prepares_the_candidate_and_cleanup_follows(self):
        log = self.control / "order"
        self.configure(CONFIG + f"""
[setup]
run = "sh -c 'echo setup $PWD >>{log}; touch ready'"
cleanup = "sh -c 'echo cleanup $PWD >>{log}'"
""")
        (self.repo / ".gitignore").write_text("ready\n")
        git("add", "-A", cwd=self.repo)
        git("commit", "-q", "--amend", "-m", "feat: change", cwd=self.repo)
        self.during("test -e ready || exit 9\n")
        self.merge("--plan")
        self.assertFalse(log.exists())
        self.merge()
        place = self.lines("places")[0]
        self.assertEqual(self.lines("order"), [f"setup {place}", f"cleanup {place}"])
        self.assertTrue(place.startswith(str(self.state)))

    # @mara verifies REQ-MERGE-OPT-IN
    def test_a_branch_that_turned_merging_off_gets_nothing(self):
        git("switch", "-q", "--detach", self.first, cwd=self.repo)
        self.configure(CONFIG.split("[merge]")[0])
        git("commit", "-qam", "chore: no merges", cwd=self.repo)
        git("push", "-q", "origin", "HEAD:main", cwd=self.repo)
        (self.control / "updates").unlink()
        git("switch", "-q", "work", cwd=self.repo)
        base = self.tip()
        self.assertIn('does not have [merge] with branch = "main"', self.merge(status=2).stderr)
        self.assertEqual(self.lines("checked"), [])
        self.assert_nothing_published(base)

    # @mara verifies REQ-MERGE-PUBLISH
    def test_rewritten_addresses_never_lead_the_push_elsewhere(self):
        other = self.base / "elsewhere.git"
        git("clone", "-q", "--bare", str(self.remote), str(other), cwd=self.base)
        for name, settings in (
            ("push address", [("remote.origin.pushurl", self.remote), (f"url.{other}.pushInsteadOf", self.remote)]),
            ("any address", [("remote.origin.pushurl", self.remote), (f"url.{other}.pushInsteadOf", "")]),
            ("start of a name", [(f"url.{other}.pushInsteadOf", "dev-"), (f"url.{other}.insteadOf", "dev-merge-")]),
            ("chain", [("remote.origin.url", "short:"), (f"url.{self.remote}.insteadOf", "short:"), (f"url.{other}.pushInsteadOf", self.remote)]),
        ):
            with self.subTest(name):
                config = (self.repo / ".git/config").read_text()
                for key, value in settings:
                    git("config", key, str(value), cwd=self.repo)
                self.merge()
                self.assertEqual(self.parents(self.tip()), [self.first, self.change])
                self.assertEqual(git("rev-parse", "main", cwd=other), self.first)
                git("update-ref", "refs/heads/main", self.first, cwd=self.remote)
                (self.repo / ".git/config").write_text(config)

    # @mara verifies REQ-MERGE-PUBLISH
    def test_replaced_commits_do_not_count_as_merged(self):
        tree = git("rev-parse", f"{self.first}^{{tree}}", cwd=self.repo)
        fake = git("commit-tree", "-p", self.change, "-m", "fake", tree, cwd=self.repo)
        git("replace", self.first, fake, cwd=self.repo)
        self.assertIn("published", self.merge().stdout)
        self.assertEqual(self.lines("checked"), [self.tip()])

    # @mara verifies REQ-MERGE-PUBLISH
    def test_a_replaced_commit_does_not_hide_a_change(self):
        (self.repo / "new").write_text("changed\n")
        git("add", "new", cwd=self.repo)
        tree = git("write-tree", cwd=self.repo)
        git("replace", "HEAD", git("commit-tree", "-p", self.first, "-m", "fake", tree, cwd=self.repo), cwd=self.repo)
        self.assertEqual(git("status", "--porcelain", cwd=self.repo), "")
        self.assertIn("changes that are not in it", self.merge(status=2).stderr)
        self.assert_nothing_published()

    # @mara verifies REQ-MERGE-PUBLISH
    def test_messages_show_neither_traces_nor_logins(self):
        settings = self.base / "gitconfig"
        settings.write_text("[trace2]\n\teventTarget = 2\n\tperfTarget = 2\n")
        self.env.update(GIT_CONFIG_GLOBAL=str(settings), GIT_TRACE="1", GIT_TRACE2_EVENT="2")
        ssh = self.base / "ssh"
        ssh.write_text("#!/bin/sh\necho 'SECRET@example.invalid: Permission denied (publickey).' >&2\nexit 255\n")
        ssh.chmod(0o755)
        git("config", "core.sshCommand", str(ssh), cwd=self.repo)
        for url in ("SECRET@example.invalid:org/repo.git", "ssh://SECRET@example.invalid/org/repo.git"):
            with self.subTest(url):
                git("config", "remote.origin.url", url, cwd=self.repo)
                said = self.merge(status=1).stderr
                self.assertIn("example.invalid: Permission denied", said)
                for word in ("SECRET", "trace", '"event"', "dev-merge-"):
                    self.assertNotIn(word, said)

    # @mara verifies REQ-MERGE-PUBLISH
    def test_settings_of_the_caller_do_not_reach_the_push(self):
        git("config", "push.pushOption", "ci.skip", cwd=self.repo)
        self.env["GIT_TRACE"] = "1"
        ran = subprocess.run([self.dev, "merge"], cwd=self.repo, env=self.env, capture_output=True, text=True,
                             preexec_fn=lambda: signal.signal(signal.SIGCHLD, signal.SIG_IGN))
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(ran.stdout, f"published {self.tip()} to main of origin\n")

    def interrupt(self, sent, file, group=True):
        """Starts a merge, sends `sent` once `file` exists, and returns the exit status and the messages."""
        (self.control / file).unlink(missing_ok=True)
        process = subprocess.Popen([self.dev, "merge"], cwd=self.repo, env=self.env, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, start_new_session=True)
        end = time.monotonic() + 20
        while not self.lines(file) and time.monotonic() < end:
            time.sleep(0.02)
        (os.killpg if group else os.kill)(process.pid, sent)
        out, err = process.communicate(timeout=20)
        self.assertEqual(out, "")
        self.assert_no_candidate()
        self.assert_nothing_published()
        return process.returncode, err

    # @mara verifies REQ-MERGE-PUBLISH
    # @mara verifies REQ-SIGNALS
    def test_a_signal_during_the_checks_ends_the_merge(self):
        # A shell that waits for `sleep` would catch Ctrl-C itself, and could miss that it has to end.
        self.during("exec sleep 30\n")
        for sent, status in ((signal.SIGINT, -signal.SIGINT), (signal.SIGTERM, 128 + signal.SIGTERM)):
            with self.subTest(sent.name):
                self.assertEqual(self.interrupt(sent, "checked")[0], status)
                self.assertNotIn("push", self.lines("calls"))

    # @mara verifies REQ-MERGE-PUBLISH
    # @mara verifies REQ-SIGNALS
    def test_a_signal_during_git_also_ends_what_git_started(self):
        for word in ("fetch", "cherry-pick", "push"):
            for sent, group, status in ((signal.SIGINT, True, -signal.SIGINT), (signal.SIGTERM, False, 128 + signal.SIGTERM)):
                with self.subTest(word, sent=sent.name):
                    (self.control / f"slow-{word}").touch()
                    ended, err = self.interrupt(sent, "child", group)
                    (self.control / f"slow-{word}").unlink()
                    self.assertEqual(ended, status, err)
                    self.assertFalse(pathlib.Path("/proc", self.lines("child")[0]).exists())
                    self.assertEqual("stopped during the update" in err, word == "push")

    # @mara verifies REQ-SIGNALS
    def test_a_signal_during_cleanup_counts_after_a_failed_check(self):
        self.configure(CONFIG + f"""
[setup]
run = "true"
cleanup = "sh -c 'echo >{self.control}/cleaning; echo x >>{self.control}/cleaning; exec sleep 30'"
""")
        git("commit", "-qa", "--amend", "-m", "feat: change", cwd=self.repo)
        self.during("exit 7\n")
        self.assertEqual(self.interrupt(signal.SIGINT, "cleaning")[0], -signal.SIGINT)
