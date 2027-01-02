"""Checks how calls of `dev merge` from the worktrees of a clone wait for one another."""
import fcntl
import json
import os
import pathlib
import shutil
import signal
import subprocess
import time

from merge_case import CONFIG, MergeTest
from support import alive, commit, git, queue_environment

# The check number N goes on once `control/goN` exists.
GATE = """n=$(wc -l <"%(control)s/checked" | tr -d ' ')
i=0
until [ -e "%(control)s/go$n" ]; do i=$((i + 1)); [ $i -lt 1000 ] || exit 99; sleep 0.02; done
"""


class MergeQueueTest(MergeTest):
    def setUp(self):
        super().setUp()
        self.calls = []
        self.during(GATE % {"control": self.control})

    def tearDown(self):
        for process in self.calls:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()

    def worker(self, name, file=None, text="new\n"):
        """A linked worktree with one commit on top of the first one."""
        path = self.base / name
        git("worktree", "add", "-q", "-b", name, str(path), self.first, cwd=self.repo)
        (path / (file or name)).write_text(text)
        commit(f"feat: {name}", cwd=path)
        return path

    def once(self, word, text):
        """Runs `text` in the next `git` call with `word`, before Git itself."""
        file = self.control / f"at-{word}"
        file.write_text(f'rm "{file}"\n{text}')

    def begin(self, path, *words):
        # Files, because a check that outlives a killed call would keep a pipe open.
        outputs = [self.control / f"{name}{len(self.calls)}" for name in ("out", "err")]
        with outputs[0].open("w") as out, outputs[1].open("w") as err:
            process = subprocess.Popen([self.dev, "merge", *words], cwd=path, env=self.env, stdout=out, stderr=err, start_new_session=True)
        process.outputs = outputs
        self.calls.append(process)
        return process

    def until(self, condition, what):
        end = time.monotonic() + 20
        while not condition():
            self.assertLess(time.monotonic(), end, what)
            time.sleep(0.02)

    def merges(self):
        ran = self.call("status", "--json", cwd=self.base, env=self.env)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return json.loads(ran.stdout)["merges"]

    def until_checks(self, count):
        self.until(lambda: len(self.lines("checked")) == count, f"no check {count}: {self.lines('checked')}")

    def queued(self, *paths):
        """Starts a call in each of `paths`, in this order."""
        out = []
        for path in paths:
            count = len(self.merges())
            out.append(self.begin(path))
            self.until(lambda: len(self.merges()) == count + 1, "not in the queue")
        return out

    def go(self, *numbers):
        for number in numbers:
            (self.control / f"go{number}").touch()

    def checks_so_far(self):
        """The number of the last check. Every later one waits again, also if an earlier case let it go on."""
        for file in self.control.glob("go*"):
            file.unlink()
        return len(self.lines("checked"))

    def end(self, process, status=0):
        process.wait(timeout=20)
        out, err = (file.read_text() for file in process.outputs)
        self.assertEqual(process.returncode, status, out + err)
        return out, err

    def assert_idle(self):
        """Nothing is left of any call."""
        self.assertEqual(self.merges(), [])
        self.assertEqual([file.name for file in (self.base / "runtime/merge").glob("*/*")], ["lock"])
        self.assert_no_candidate()
        for entry in pathlib.Path("/proc").glob("[0-9]*"):
            try:
                words = (entry / "cmdline").read_bytes()
            except OSError:
                continue
            self.assertFalse(str(self.base).encode() in words and alive(entry.name), words)

    def head(self, path):
        return git("rev-parse", "HEAD", cwd=path)

    def published(self, id, branch="main"):
        return f"published {id} to {branch} of origin\n"

    # @mara verifies REQ-MERGE-QUEUE
    # @mara verifies ADR-MERGE-FIRST-PUBLISHES
    def test_commits_that_wait_together_are_published_together(self):
        first = self.begin(self.repo)
        self.until_checks(1)
        workers = [self.worker(f"worker{i}") for i in range(5)]
        refs = git("for-each-ref", "refs/heads", cwd=self.repo)
        calls = [self.begin(path) for path in workers]
        self.until(lambda: len(self.merges()) == 6, "not all in the queue")
        order = [merge["commit"] for merge in self.merges()]
        self.assertEqual(order[0], self.change)
        self.assertEqual(sorted(order[1:]), sorted(self.head(path) for path in workers))
        # The commit counts from the time of the call, whatever the worktree does next.
        (workers[0] / "later").write_text("later\n")
        self.go(1)
        out, err = self.end(first)
        one = self.parents(self.tip())
        self.assertEqual((out, one), (self.published(self.tip()), [self.first, self.change]))
        base = self.tip()
        self.until_checks(2)
        text = "checks this commit now and shows the output"
        self.until(lambda: sum(text in call.outputs[1].read_text() for call in calls) == 4, "the others say nothing")
        shown = self.call("status", cwd=self.base, env=self.env).stdout
        publisher = self.merges()[0]["publisher"]
        self.assertEqual((shown.count(f"    checking by process {publisher}, for "), shown.count("    checking, for ")), (4, 1))
        self.go(2)
        results = [self.end(call) for call in calls]
        self.assertEqual({out for out, _ in results}, {self.published(self.tip())})
        self.assertEqual(self.parents(self.tip()), [base, *order[1:]])
        self.assertEqual((len(self.lines("checked")), len(self.lines("updates"))), (2, 2))
        self.assertEqual(sum("checking " in err for _, err in results), 1)
        self.assertEqual(git("for-each-ref", "refs/heads", cwd=self.repo), refs)
        self.assertEqual(git("status", "--porcelain", cwd=workers[0]), "?? later")
        self.assert_idle()

    # @mara verifies REQ-STATUS
    # @mara verifies REQ-MERGE-QUEUE
    def test_status_shows_every_commit_and_waiting_takes_no_slot(self):
        other = self.worker("other")
        self.env["XDG_CONFIG_HOME"] = queue_environment(str(self.base), "slots = 1\n")["XDG_CONFIG_HOME"]
        self.configure(CONFIG.replace('"light"', '"shared"'))
        git("commit", "-qa", "--amend", "-m", "feat: change", cwd=self.repo)
        self.change = self.head(self.repo)
        first, second = self.queued(self.repo, other)
        self.until_checks(1)
        self.until(lambda: self.merges()[0]["state"] == "checking", "not checking")
        shown = self.merges()
        for merge in shown:
            self.assertIn(merge.pop("seconds"), range(20))
        common = {"branch": "main", "remote": "origin"}
        self.assertEqual(shown, [
            {"checkout": str(self.repo), "commit": self.change, **common, "state": "checking", "pid": first.pid, "publisher": first.pid},
            {"checkout": str(other), "commit": self.head(other), **common, "state": "waiting", "pid": second.pid, "publisher": None},
        ])
        slots = json.loads(self.call("status", "--json", cwd=self.base, env=self.env).stdout)
        # The only slot belongs to the check.
        self.assertEqual(([job["task"] for job in slots["running"]], slots["waiting"]), (["check"], []))
        self.assertNotIn(slots["running"][0]["pid"], (first.pid, second.pid))
        text = self.call("status", cwd=self.base, env=self.env).stdout
        self.assertIn(f"waiting: none\nmerges:\n  {self.change} to main of origin\n    checking, for ", text)
        self.assertIn(f"  {self.head(other)} to main of origin\n    waiting, for ", text)
        self.assertIn(f"process {second.pid}, in {other}\n", text)
        self.go(1, 2)
        self.end(first)
        self.assertIn("waiting, position 2 in the merge queue", self.end(second)[1])
        self.assertNotIn("merges", self.call("status", cwd=self.base, env=self.env).stdout)

    # @mara verifies REQ-MERGE-QUEUE
    def test_a_batch_stays_the_same_when_the_branch_moves(self):
        paths = [self.worker(name) for name in ("a", "b", "late")]
        outside = self.another()
        first = self.begin(self.repo)
        self.until_checks(1)
        calls = self.queued(*paths[:2])
        self.go(1)
        self.end(first)
        self.until_checks(2)
        late, = self.queued(paths[2])
        git("fetch", "-q", "origin", cwd=self.repo)
        tree = git("merge-tree", "--write-tree", self.tip(), outside, cwd=self.repo)
        moved = git("commit-tree", "-p", self.tip(), "-m", "feat: outside", tree, cwd=self.repo)
        git("push", "-q", "origin", f"{moved}:main", cwd=self.repo)
        self.go(2, 3)
        results = [self.end(call) for call in calls]
        self.assertIn("moved, so the merge starts again", results[0][1])
        together = self.lines("checked")[2]
        self.assertEqual([out for out, _ in results], [self.published(together)] * 2)
        self.assertEqual(self.parents(together), [moved, *(self.head(path) for path in paths[:2])])
        self.go(4)
        self.end(late)
        self.assertEqual(self.parents(self.tip()), [together, self.head(paths[2])])
        self.assert_idle()

    # @mara verifies REQ-MERGE-RECOVERY
    # @mara verifies REQ-WAIT-SIGNALS
    def test_a_call_that_ends_before_the_batch_takes_its_commit_along(self):
        paths = [self.worker(name) for name in ("int", "term", "kill", "stays")]
        first = self.begin(self.repo)
        self.until_checks(1)
        calls = self.queued(*paths)
        for call, sent, status in zip(calls, (signal.SIGINT, signal.SIGTERM, signal.SIGKILL), (-signal.SIGINT, 128 + signal.SIGTERM, -signal.SIGKILL)):
            call.send_signal(sent)
            self.assertNotIn("may still be published", self.end(call, status)[1])
        self.assertEqual([merge["pid"] for merge in self.merges()], [first.pid, calls[3].pid])
        self.go(1, 2)
        self.end(first)
        self.assertEqual(self.end(calls[3])[0], self.published(self.tip()))
        self.assertEqual(self.parents(self.tip())[1:], [self.head(paths[3])])
        self.assert_idle()

    # @mara verifies REQ-MERGE-RECOVERY
    def test_a_call_that_ends_during_the_checks_leaves_its_commit_in_the_batch(self):
        paths = [self.worker(name) for name in ("a", "term", "kill")]
        first = self.begin(self.repo)
        self.until_checks(1)
        calls = self.queued(*paths)
        self.go(1)
        self.end(first)
        self.until_checks(2)
        calls[1].send_signal(signal.SIGTERM)
        self.assertIn("so it may still be published", self.end(calls[1], 128 + signal.SIGTERM)[1])
        calls[2].kill()
        self.end(calls[2], -signal.SIGKILL)
        self.go(2)
        self.assertEqual(self.end(calls[0])[0], self.published(self.tip()))
        self.assertEqual(self.parents(self.tip())[1:], [self.head(path) for path in paths])
        self.assertEqual(len(self.lines("checked")), 2)
        self.assertEqual(self.call("merge", cwd=paths[1], env=self.env).stdout, f"already merged: {self.head(paths[1])} is in main of origin\n")
        self.assert_idle()

    # @mara verifies REQ-MERGE-RECOVERY
    def test_the_next_call_takes_over_from_a_publisher_that_ends(self):
        for name, sent, status in (("term", signal.SIGTERM, 128 + signal.SIGTERM), ("kill", signal.SIGKILL, -signal.SIGKILL)):
            with self.subTest(name):
                before, base = self.checks_so_far(), self.tip()
                first, second, third = self.queued(*(self.worker(f"{name}{i}") for i in range(3)))
                self.until_checks(before + 1)
                # The second batch has the two others, and then its publisher ends.
                self.go(before + 1)
                self.end(first)
                self.until_checks(before + 2)
                middle = self.tip()
                self.assertNotEqual(middle, base)
                os.kill(second.pid, sent)
                self.end(second, status)
                self.until_checks(before + 3)
                self.go(before + 2, before + 3)
                self.assertEqual(self.end(third)[0], self.published(self.tip()))
                self.assertEqual(self.parents(self.tip()), [middle, self.head(self.base / f"{name}2")])
                self.until(lambda: not [p for p in pathlib.Path("/proc").glob("[0-9]*") if self.runs_in(p)], "a check goes on")
                self.assert_idle()

    def runs_in(self, process):
        try:
            return str(self.state) in os.readlink(process / "cwd")
        except OSError:
            return False

    # @mara verifies REQ-MERGE-RECOVERY
    def test_a_publisher_killed_around_the_update_costs_no_second_merge(self):
        real = shutil.which("git")
        for name, push in (("after", f'"{real}" "$@" >/dev/null 2>&1\nkill -9 $PPID\nexit 1\n'), ("before", "kill -9 $PPID\nexit 1\n")):
            with self.subTest(name):
                before, base = self.checks_so_far(), self.tip()
                lead, second, third = self.queued(*(self.worker(f"{name}{i}") for i in range(3)))
                self.until_checks(before + 1)
                self.go(before + 1)
                self.end(lead)
                self.until_checks(before + 2)
                middle = self.tip()
                self.assertNotEqual(middle, base)
                once = self.control / "push"
                once.write_text(f'rm "{once}"\n{push}')
                self.go(before + 2, before + 3)
                self.end(second, -signal.SIGKILL)
                self.assertEqual(self.end(third)[0], self.published(self.tip()))
                commits = [self.head(self.base / f"{name}{i}") for i in (1, 2)]
                self.assertEqual(self.parents(self.tip()), [middle, *(commits if name == "after" else commits[1:])])
                self.assertEqual(len(self.lines("checked")) - before, 2 if name == "after" else 3)
                self.assert_idle()

    # @mara verifies REQ-MERGE-RECOVERY
    def test_nothing_goes_on_after_every_call_ended(self):
        paths = [self.repo, self.worker("a"), self.worker("b")]
        calls = self.queued(*paths)
        self.until_checks(1)
        for call in reversed(calls):
            call.send_signal(signal.SIGTERM)
        for call in calls:
            self.end(call, 128 + signal.SIGTERM)
        self.assert_idle()
        self.assert_nothing_published()
        self.go(*range(1, 4))
        self.assertEqual(self.end(self.begin(paths[1]))[0], self.published(self.tip()))

    # @mara verifies REQ-MERGE-QUEUE
    def test_a_bad_commit_stops_no_other_one(self):
        gate = GATE % {"control": self.control}
        self.during(f"{gate}[ ! -e bad ] || {{ echo it is bad >&2; exit 7; }}\n")
        for name, file, status, words, checks in (("bad", "bad", 7, "it is bad", 4), ("clash", "fine-clash", 1, "conflicts with the base", 2)):
            with self.subTest(name):
                before = self.checks_so_far()
                # Both change the same file in the second case, and the later one loses.
                paths = [self.worker(name, file), self.worker(f"fine-{name}", text="other\n")]
                wanted = [status, 0]
                if name == "clash":
                    paths.reverse()
                    wanted.reverse()
                lead, *calls = self.queued(self.worker(f"lead-{name}"), *paths)
                self.go(*range(before + 1, before + 6))
                self.end(lead)
                results = [self.end(call, code) for call, code in zip(calls, wanted)]
                wrong, fine = results if name == "bad" else reversed(results)
                self.assertIn("so each is checked alone", results[0][1])
                self.assertIn(words, wrong[1])
                self.assertEqual((wrong[0], fine[0]), ("", self.published(self.tip())))
                self.assertNotIn("it is bad", fine[1])
                # In the first case the commit before, both together, and each alone. A conflict needs no check.
                self.assertEqual(len(self.lines("checked")) - before, checks)
                self.assert_idle()

    # @mara verifies REQ-MERGE-QUEUE
    def test_a_lost_ticket_is_no_success(self):
        queue = self.base / "runtime/merge"
        self.once("fetch", f'rm -r "{queue}"\n')
        ran = self.merge(status=1)
        self.assertEqual(ran.stdout, "")
        self.assertIn("disappeared", ran.stderr)
        self.assert_nothing_published()

        other = self.worker("other")
        self.once("fetch", f'touch "{self.control}/fetching"\nuntil [ -e "{self.control}/lose" ]; do sleep 0.02; done\n')
        first = self.begin(self.repo)
        self.until((self.control / "fetching").exists, "no fetch")
        second, = self.queued(other)
        min(queue.glob("*/[0-9]*"), key=lambda file: int(file.name.split("-")[0])).unlink()
        (self.control / "lose").touch()
        self.go(1)
        self.assertEqual(self.end(first, 1)[0], "")
        self.assertEqual(self.end(second)[0], self.published(self.tip()))
        self.assertEqual(self.parents(self.tip()), [self.first, self.head(other)])
        self.assert_idle()

    # @mara verifies REQ-MERGE-QUEUE
    # @mara verifies REQ-STATUS
    def test_a_ticket_that_nobody_can_read_stops_only_its_own_queue(self):
        call, = self.queued(self.repo)
        self.until_checks(1)
        (self.base / "runtime/merge/file").touch()
        broken = self.base / "runtime/merge/other/1-1"
        broken.parent.mkdir()
        mine = next((self.base / "runtime/merge").glob("*/[0-9]*[0-9]")).parent / "1-1"
        for path in (broken, mine):
            with path.open("w") as file:
                file.write("nothing\n")
                file.flush()
                fcntl.flock(file, fcntl.LOCK_EX)
                ran = self.call("status", "--json", cwd=self.base, env=self.env)
                self.assertEqual((ran.returncode, [merge["pid"] for merge in json.loads(ran.stdout)["merges"]]), (0, [call.pid]))
                self.assertIn(f"cannot read {path}", ran.stderr)
                if path == mine:
                    ran = self.call("merge", cwd=self.worker("a"), env=self.env)
                    self.assertEqual((ran.returncode, ran.stdout), (1, ""))
                    self.assertIn(f"cannot read {path}", ran.stderr)
        self.go(1)
        self.assertEqual(self.end(call)[0], self.published(self.tip()))

    # @mara verifies REQ-MERGE-RECOVERY
    # @mara verifies REQ-MERGE-PLAN
    def test_a_merge_leaves_the_candidate_of_a_running_preview_alone(self):
        self.once("cherry-pick", f'touch "{self.control}/planning"\nuntil [ -e "{self.control}/plan" ]; do sleep 0.02; done\n')
        preview = self.begin(self.worker("a"), "--plan")
        self.until((self.control / "planning").exists, "no preview")
        self.go(1)
        self.assertEqual(self.end(self.begin(self.repo))[0], self.published(self.tip()))
        (self.control / "plan").touch()
        self.assertIn("check\n  cwd:", self.end(preview)[0])
        self.assert_idle()

    # @mara verifies REQ-MERGE-QUEUE
    def test_every_call_learns_that_the_remote_refused(self):
        lead, *calls = self.queued(self.repo, self.worker("a"), self.worker("b"))
        self.until_checks(1)
        self.go(1)
        self.end(lead)
        self.until_checks(2)
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\necho 'main is protected today' >&2\nexit 1\n")
        hook.chmod(0o755)
        self.go(2)
        for call in calls:
            out, err = self.end(call, 1)
            self.assertEqual(out, "")
            self.assertIn("main is protected today", err)
        self.assertEqual(len(self.lines("checked")), 2)
        self.assert_idle()

    # @mara verifies REQ-MERGE-QUEUE
    def test_commits_for_another_branch_are_no_part_of_the_batch(self):
        git("push", "-q", "origin", f"{self.first}:refs/heads/next", cwd=self.repo)
        other = self.worker("other")
        config = other / "dev.toml"
        config.write_text(config.read_text().replace('branch = "main"', 'branch = "next"'))
        git("commit", "-qa", "--amend", "-m", "feat: other", cwd=other)
        lead, one, two = self.queued(self.repo, other, self.worker("a"))
        self.go(1, 2, 3)
        self.end(lead)
        next_id = git("rev-parse", "next", cwd=self.remote) if self.end(two)[0] else ""
        self.assertEqual(self.end(one)[0], self.published(next_id, "next"))
        self.assertEqual(self.parents(next_id), [self.first, self.head(other)])
        self.assertEqual(self.parents(self.tip())[1:], [self.head(self.base / "a")])

    # @mara verifies REQ-MERGE-QUEUE
    def test_another_clone_does_not_wait(self):
        clone = self.base / "clone"
        git("clone", "-q", str(self.remote), str(clone), cwd=self.base)
        for key, value in (("user.name", "Test"), ("user.email", "test@example.com")):
            git("config", key, value, cwd=clone)
        (clone / "theirs").write_text("theirs\n")
        theirs = commit("feat: theirs", cwd=clone)
        mine, = self.queued(self.repo)
        self.until_checks(1)
        call, = self.queued(clone)
        self.until_checks(2)
        self.go(2)
        self.assertEqual(self.end(call)[0], self.published(self.tip()))
        self.assertEqual(self.parents(self.tip()), [self.first, theirs])
        self.go(1, 3)
        self.end(mine)
        self.assertEqual(self.parents(self.tip())[1:], [self.change])

    # @mara verifies REQ-MERGE-QUEUE
    def test_a_call_that_others_wait_for_cannot_wait_itself(self):
        self.during(f'"{self.dev}" merge\n')
        self.assertIn("a check of dev merge cannot call dev merge", self.merge(status=2).stderr)
        self.env.update({name: value for name, value in queue_environment(str(self.base), "slots = 1\n").items() if name.startswith("XDG_CONFIG") or name == "DEV_RUNTIME_DIR"})
        ran = self.call("exec", self.dev, "merge", cwd=self.repo, env=self.env)
        self.assertEqual(ran.returncode, 2)
        self.assertIn("cannot run inside a command that holds one", ran.stderr)
        for name in ("DEV_RUNTIME_DIR", "XDG_RUNTIME_DIR"):
            self.env.pop(name, None)
        self.assertIn("neither DEV_RUNTIME_DIR nor XDG_RUNTIME_DIR is set", self.merge(status=2).stderr)
        self.assert_nothing_published()
