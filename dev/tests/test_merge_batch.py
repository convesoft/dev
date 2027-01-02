"""Checks which commits join a batch of `dev merge` while its checks wait for a slot."""
import fcntl
import json
import pathlib
import signal
import subprocess

from merge_case import QueuedMergeTest
from support import commit, git, queue_environment

# `light` runs `control/during`, and a heavy task runs `control/heavy` with its name.
CONFIG = """format = 1

[task.light]
run = "sh ../../../control/check"
weight = "light"

[task.heavy]
run = "sh ../../../control/heavy heavy"
weight = "shared"
needs = ["light"]

[task.second]
run = "sh ../../../control/heavy second"
weight = "WEIGHT"
needs = ["heavy"]

[verify]
checks = ["second"]

[merge]
branch = "main"
"""

HEAVY = """echo "$1 $(git rev-parse HEAD)" >>"%(control)s/heavies"
i=0
until [ -e "%(control)s/free" ]; do i=$((i + 1)); [ $i -lt 1000 ] || exit 99; sleep 0.02; done
"""


class MergeBatchTest(QueuedMergeTest):
    def setUp(self):
        super().setUp()
        self.during("")
        (self.control / "heavy").write_text(HEAVY % {"control": self.control})
        self.publish_config("shared")
        self.machine("slots = 1\n")
        self.holders = []

    def tearDown(self):
        for name, _ in self.holders:
            (self.control / f"end-{name}").touch()
        for _, process in self.holders:
            process.wait(20)
        super().tearDown()

    def publish_config(self, weight):
        """Makes the first commit of every worker one with these tasks."""
        git("switch", "-q", "main", cwd=self.repo)
        self.configure(CONFIG.replace("WEIGHT", weight).replace("../../../control/heavy", str(self.control / "heavy")))
        self.first = commit("chore: tasks", cwd=self.repo)
        git("push", "-q", "origin", "main", cwd=self.repo)
        (self.control / "updates").unlink()
        git("switch", "-q", "-C", "work", cwd=self.repo)
        (self.repo / "new").write_text("new\n")
        self.change = commit("feat: change", cwd=self.repo)

    def machine(self, settings):
        self.env["XDG_CONFIG_HOME"] = queue_environment(str(self.base), settings)["XDG_CONFIG_HOME"]

    def jobs(self, state):
        return json.loads(self.call("status", "--json", cwd=self.base, env=self.env).stdout)[state]

    def hold(self, name):
        """Takes the next slot until `control/end-NAME` exists."""
        count = len(self.jobs("running")) + len(self.jobs("waiting"))
        script = f'echo {name} >>"{self.control}/heavies"; until [ -e "{self.control}/end-{name}" ]; do sleep 0.02; done'
        self.holders.append((name, subprocess.Popen([self.dev, "exec", "sh", "-c", script], cwd=self.base, env=self.env, stderr=subprocess.DEVNULL)))
        self.until(lambda: len(self.jobs("running")) + len(self.jobs("waiting")) == count + 1, "the slot is not asked for")

    def let_go(self, name):
        (self.control / f"end-{name}").touch()

    def until_waiting(self, lights):
        """Waits until the light check ran `lights` times and the heavy one of that candidate waits."""
        def waits():
            return len(self.lines("checked")) == lights and any(job["task"] == "heavy" and job["checkout"] == self.lines("places")[-1] for job in self.jobs("waiting"))
        self.until(waits, f"no heavy check waits: {self.lines('checked')}")

    def heavies(self):
        return [line.split()[0] for line in self.lines("heavies")]

    # @mara verifies REQ-MERGE-BATCH
    # @mara verifies REQ-NEEDS
    def test_commits_join_until_the_first_heavy_check_starts(self):
        self.hold("busy")
        paths = [self.worker(name) for name in "abcdef"]
        calls = self.queued(paths[0])
        self.until_waiting(1)
        for i in (1, 2):
            calls += self.queued(paths[i])
            self.until_waiting(i + 1)
        self.assertEqual(self.heavies(), ["busy"])
        self.let_go("busy")
        self.until(lambda: self.heavies() == ["busy", "heavy"], "the heavy check does not start")
        # It runs now, and so does the next one of this batch, whoever comes.
        calls += self.queued(*paths[3:5])
        self.hold("between")
        (self.control / "free").touch()
        self.until(lambda: "between" in self.heavies(), "the other command gets no slot")
        self.assertEqual(self.lines("checked")[2:], [self.lines("heavies")[1].split()[1]])
        self.assertNotIn("second", self.heavies())
        (self.control / "free").unlink()
        self.let_go("between")
        self.until(lambda: self.heavies()[-1] == "second", "the second check does not start")
        self.hold("later")
        (self.control / "free").touch()
        first = [self.end(call) for call in calls[:3]]
        base = self.lines("checked")[2]
        self.assertEqual({out for out, _ in first}, {self.published(base)})
        self.assertEqual(self.parents(base), [self.first, *(self.head(path) for path in paths[:3])])

        self.until_waiting(4)
        calls += self.queued(paths[5])
        self.until_waiting(5)
        self.let_go("later")
        self.assertEqual({self.end(call)[0] for call in calls[3:]}, {self.published(self.tip())})
        self.assertEqual(self.parents(self.tip()), [base, *(self.head(path) for path in paths[3:])])
        # Six commits, two updates, and each heavy check once for each.
        self.assertEqual(len(self.lines("updates")), 2)
        self.assertEqual([name for name in self.heavies() if name in ("heavy", "second")], ["heavy", "second"] * 2)
        self.assertIn("the commits of this merge changed, so this starts again with them", first[0][1])
        self.assertIn("heavy: starts again", first[0][1])
        self.assertNotIn("failed", first[0][1])
        self.assert_idle()

    # @mara verifies REQ-MERGE-BATCH
    def test_a_larger_batch_keeps_its_place_for_a_slot(self):
        (self.control / "free").touch()
        self.hold("busy")
        call, = self.queued(self.repo)
        self.until_waiting(1)
        self.hold("later")
        other, = self.queued(self.worker("a"))
        self.until_waiting(2)
        self.let_go("busy")
        self.until(lambda: "later" in self.heavies(), "the other command gets no slot")
        self.let_go("later")
        self.assertEqual(self.end(call)[0], self.end(other)[0])
        self.assertEqual(self.heavies()[:3], ["busy", "heavy", "later"])

    # @mara verifies REQ-MERGE-BATCH
    def test_commits_join_wherever_the_runtime_folder_is(self):
        # As from "$TMPDIR/runtime" with a slash at the end of TMPDIR.
        for name, path in (("slashes", f"{self.base}//runtime"), ("dot", f"{self.base}/runtime/."), ("slash", f"{self.base}/runtime/")):
            with self.subTest(path):
                self.env["DEV_RUNTIME_DIR"] = path
                before = len(self.lines("checked"))
                (self.control / "free").touch()
                self.hold(f"busy-{name}")
                call, = self.queued(self.worker(f"a-{name}"))
                self.until_waiting(before + 1)
                other, = self.queued(self.worker(f"b-{name}"))
                self.until_waiting(before + 2)
                self.let_go(f"busy-{name}")
                self.assertEqual(self.end(call)[0], self.end(other)[0])

    # @mara verifies REQ-MERGE-BATCH
    # @mara verifies REQ-NO-QUEUE
    def test_without_slots_commits_join_until_the_heavy_check_starts(self):
        pathlib.Path(self.env["XDG_CONFIG_HOME"], "dev/config.toml").unlink()
        self.during(f'i=0; until [ -e "{self.control}/ready" ]; do i=$((i + 1)); [ $i -lt 1000 ] || exit 99; sleep 0.02; done\n')
        calls = self.queued(self.repo, self.worker("a"))
        (self.control / "ready").touch()
        self.until(lambda: self.heavies() == ["heavy"], "the heavy check does not start")
        calls += self.queued(self.worker("b"))
        (self.control / "free").touch()
        outs = [self.end(call)[0] for call in calls]
        self.assertEqual(outs[0], outs[1])
        self.assertEqual(outs[2], self.published(self.tip()))
        self.assertEqual(self.heavies(), ["heavy", "second"] * 2)
        self.assertEqual(self.parents(self.tip())[1:], [self.head(self.base / "b")])

    # @mara verifies REQ-MERGE-BATCH
    # @mara verifies REQ-MERGE-RECOVERY
    def test_a_call_that_ends_while_the_check_waits_takes_its_commit_along(self):
        (self.control / "free").touch()
        self.hold("busy")
        call, = self.queued(self.repo)
        self.until_waiting(1)
        other, = self.queued(self.worker("a"))
        self.until_waiting(2)
        self.assertEqual(len(self.parents_of(self.lines("checked")[1])), 3)
        other.send_signal(signal.SIGKILL)
        self.end(other, -signal.SIGKILL)
        self.until_waiting(3)
        self.let_go("busy")
        self.assertEqual(self.end(call)[0], self.published(self.tip()))
        self.assertEqual(self.parents(self.tip()), [self.first, self.change])
        self.assert_idle()

    # @mara verifies REQ-MERGE-BATCH
    # @mara verifies REQ-MERGE-QUEUE
    def test_an_arrival_that_breaks_a_light_check_harms_only_itself(self):
        (self.control / "free").touch()
        self.during("[ ! -e a ] || [ ! -e new ] || { echo not together >&2; exit 7; }\n")
        self.hold("busy")
        call, = self.queued(self.repo)
        self.until_waiting(1)
        other, = self.queued(self.worker("a"))
        # The combination fails at once, and then the first commit waits again, alone.
        self.until_waiting(3)
        self.let_go("busy")
        self.assertEqual(self.end(call)[0], self.published(self.tip()))
        self.assertIn("not together", self.end(other, 1)[1])
        self.assertEqual(self.parents(self.tip()), [self.first, self.change])
        self.assertEqual(self.heavies(), ["busy", "heavy", "second"])

    # @mara verifies REQ-MERGE-BATCH
    # @mara verifies REQ-QUEUE-FAILURE
    def test_the_wait_limit_closes_the_batch_or_ends_the_merge(self):
        self.machine("slots = 1\nwait_shared_secs = 1\nwait_exclusive_secs = 1\n")
        self.hold("busy")
        call, = self.queued(self.repo)
        self.until(lambda: self.heavies() == ["busy", "heavy"], "the check does not run without a slot")
        late, = self.queued(self.worker("a"))
        (self.control / "free").touch()
        self.assertEqual(self.end(call)[0], self.published(self.tip()))
        self.end(late)
        self.assertEqual(self.parents(self.tip())[1:], [self.head(self.base / "a")])

        self.publish_exclusive()
        before = self.tip()
        ran, err = self.end(self.begin(self.repo), 1)
        self.assertEqual((ran, self.tip()), ("", before))
        self.assertIn("An exclusive task does not run unless it is alone", err)

    # @mara verifies REQ-MERGE-BATCH
    def test_a_dev_that_a_check_calls_does_its_own_work(self):
        (self.control / "free").touch()
        self.during(f'''"{self.dev}" exec sh -c 'echo "nested $DEV_MERGE_BATCH" >>"{self.control}/heavies"' || true\n''')
        self.hold("busy")
        call, = self.queued(self.repo)
        self.until(lambda: [job["task"] for job in self.jobs("waiting")] == ["exec"], "the call in the check does not wait")
        other, = self.queued(self.worker("a"))
        self.let_go("busy")
        self.assertEqual(self.end(call)[0], self.published(self.tip()))
        self.assertEqual(self.end(other)[0], self.published(self.tip()))
        # It ran for both candidates, and left the batch open until the first check of its own.
        self.assertEqual(self.lines("heavies")[:3], ["busy", "nested ", "nested "])
        self.assertEqual(self.heavies()[3:], ["heavy", "second"])

    # @mara verifies REQ-MERGE-BATCH
    # @mara verifies REQ-STATUS
    def test_a_commit_that_is_merged_elsewhere_leaves_the_batch(self):
        (self.control / "free").touch()
        self.hold("busy")
        paths = [self.worker(name) for name in "ab"]
        call, = self.queued(self.repo)
        self.until_waiting(1)
        merged, = self.queued(paths[0])
        self.until_waiting(2)
        git("push", "-q", "origin", "a:main", cwd=self.repo)
        gone, = self.queued(paths[1])
        self.until_waiting(3)
        self.assertEqual([merge["state"] for merge in self.merges()], ["checking", "waiting", "checking"])
        gone.kill()
        self.end(gone, -signal.SIGKILL)
        self.until_waiting(4)
        self.let_go("busy")
        self.assertEqual(self.end(call)[0], self.published(self.tip()))
        self.assertEqual(self.parents(self.tip()), [self.head(paths[0]), self.change])
        self.assertIn("already merged", self.end(merged)[0])

    # @mara verifies REQ-MERGE-BATCH
    def test_a_check_that_fails_with_the_status_of_a_restart_fails(self):
        self.during("exit 76\n")
        err = self.end(self.begin(self.repo), 1)[1]
        self.assertIn("light: failed with status 76", err)
        self.assertNotIn("starts again", err)
        self.assertEqual(len(self.lines("checked")), 1)

    # @mara verifies REQ-MERGE-BATCH
    def test_an_old_name_of_a_batch_changes_nothing(self):
        for path in (self.base / "gone/1-1", self.base / "runtime/merge/gone/1-1", self.base / "runtime/merge/gone/lock"):
            with self.subTest(path):
                ran = self.call("exec", "sh", "-c", "echo ran", cwd=self.base, env={**self.env, "DEV_MERGE_BATCH": str(path)})
                self.assertEqual((ran.returncode, ran.stdout), (0, "ran\n"))
                self.assertFalse(path.parent.exists())

    # @mara verifies REQ-MERGE-BATCH
    def test_a_ticket_outside_the_merge_queues_is_not_used(self):
        folder = self.base / "runtime"
        (folder / "merge").mkdir(parents=True)
        ticket = folder / "1-1"
        text = json.dumps({name: "x" for name in ("commit", "checkout", "branch", "remote", "target")}) + "\n"
        ticket.write_text(text)
        with ticket.open() as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            ran = self.call("exec", "sh", "-c", "echo ran", cwd=self.base, env={**self.env, "DEV_MERGE_BATCH": f"{folder}/merge/../1-1"})
        self.assertEqual((ran.returncode, ran.stdout, ticket.read_text()), (0, "ran\n", text))

    # @mara verifies REQ-MERGE-BATCH
    def test_a_reused_heavy_check_lets_commits_join_and_runs_no_more(self):
        for name in [name for name in self.env if name == "CI" or name.startswith(("DEV_CACHE", "GITHUB_", "GITLAB_"))]:
            del self.env[name]
        tools = self.base / "tools"
        reply = {"version": 1, "inputs": {"files": ["file"], "trees": [], "env": [], "tools": ["one"], "consumes": [], "outputs": []}}
        for name, body in (("dev-fixture", f'echo fixture >>"{self.control}/heavies"'), ("dev-fixture.inputs-v1", f"cat >/dev/null\necho '{json.dumps(reply)}'")):
            (tools / name).write_text(f"#!/bin/sh\n{body}\n")
            (tools / name).chmod(0o755)
        text = (self.repo / "dev.toml").read_text().replace(f'run = "sh {self.control}/heavy heavy"', 'extension = "fixture"').replace('["second"]', '["heavy"]')
        (self.repo / "dev.toml").write_text(text)
        git("commit", "-qa", "--amend", "-m", "feat: reusable check", cwd=self.repo)
        self.end(self.begin(self.repo))
        self.assertEqual(self.heavies(), ["fixture"])

        self.hold("busy")
        call, = self.queued(self.worker("a"))
        self.until_waiting(2)
        other, = self.queued(self.worker("b"))
        self.until_waiting(3)
        self.let_go("busy")
        outs = [self.end(process) for process in (call, other)]
        self.assertEqual([out for out, _ in outs], [self.published(self.tip())] * 2)
        self.assertIn("reused pass from", outs[0][1])
        self.assertEqual(self.heavies(), ["fixture", "busy"])

    def parents_of(self, id):
        return git("rev-list", "--parents", "-1", id, cwd=self.repo).split()[1:]

    def publish_exclusive(self):
        git("fetch", "-q", "origin", cwd=self.repo)
        git("switch", "-q", "--detach", self.tip(), cwd=self.repo)
        text = (self.repo / "dev.toml").read_text()
        (self.repo / "dev.toml").write_text(text.replace('needs = ["light"]', "").replace('weight = "shared"', 'weight = "exclusive"'))
        commit("test: measure", cwd=self.repo)
