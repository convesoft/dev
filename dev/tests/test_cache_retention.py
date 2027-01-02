"""Keeps the cache within its limit, through the real CLI."""
import json
import os
import shutil
import signal
import subprocess
import time

from cache_support import CacheTest
from support import commit, git

GIB = 1024 ** 3
MINUTE = 60
DAY = 24 * 60 * MINUTE


class CacheRetentionTest(CacheTest):
    def setUp(self):
        super().setUp()
        self.env.pop("MODE", None)
        self.describe(outputs=["out/report"])
        self.task("import pathlib\npathlib.Path('out').mkdir(exist_ok=True)\n"
                  "pathlib.Path('out/report').write_text(os.environ.get('MODE', 'none'))\n")
        self.common = self.repo / ".git"
        self.records = self.common / "dev-passes-v1"
        self.copies = self.common / "dev-outputs-v1"

    def mode(self, name):
        return {**self.env, "MODE": name}

    def ran(self, name):
        before = self.runs()
        result = self.check(env=self.mode(name))
        self.assertEqual(self.runs(), before + 1, result.stderr)

    def reused(self, name):
        before = self.runs()
        result = self.check(env=self.mode(name))
        self.assertEqual(self.runs(), before, result.stderr)
        self.assertEqual((self.repo / "out/report").read_text(), name)

    def age(self, path, seconds):
        then = time.time() - seconds
        os.utime(path, (then, then))

    def fake(self, letter, size, age, copy=None):
        """A result with a copy that has `size` bytes but takes no space on the disk."""
        key, copy = letter * 64, copy or letter * 64
        record = self.records / f"{key}.json"
        record.write_text(json.dumps(dict(version=2, key=key, origin=self.origin, duration_ns=1,
                                          outputs=[dict(path="out/report", mode=0o644, hash=copy)])))
        self.age(record, age)
        path = self.copies / copy
        if not path.exists():
            with open(path, "wb") as out:
                out.truncate(size)
            self.age(path, age)
        return record, path

    def total(self):
        return sum(path.stat().st_size for folder in (self.records, self.copies) for path in folder.iterdir())

    def assert_kept(self, *paths):
        for path in paths:
            self.assertTrue(path.exists(), path)

    def assert_gone(self, *paths):
        for path in paths:
            self.assertFalse(path.exists(), path)

    # @mara verifies REQ-CACHE-RETENTION
    def test_longest_unused_results_go_until_the_cache_fits(self):
        self.ran("mine")
        other = self.base / "other"
        shutil.copytree(self.repo, other)
        oldest = self.fake("a", GIB, 5 * DAY)
        middle = self.fake("b", GIB, 4 * DAY)
        newest = self.fake("c", GIB * 9 // 10, 3 * DAY)
        neighbor = self.common / "dev-outputs-v1-other"
        neighbor.write_text("keep")
        self.age(neighbor, 90 * DAY)
        self.assertGreater(self.total(), 2 * GIB)
        self.ran("new")
        self.assert_gone(*oldest)
        self.assert_kept(*middle, *newest, neighbor)
        self.assertLessEqual(self.total(), 2 * GIB)
        self.reused("mine")
        self.assertEqual(len(list((other / ".git/dev-passes-v1").iterdir())), 1)

    # @mara verifies REQ-CACHE-RETENTION
    def test_a_reuse_renews_a_result_and_a_removed_one_runs_again(self):
        for name in ("first", "second"):
            self.ran(name)
        for path in [*self.records.iterdir(), *self.copies.iterdir()]:
            self.age(path, 6 * DAY)
        self.reused("first")
        self.fake("a", 2 * GIB, 5 * DAY)
        self.ran("third")
        self.reused("first")
        self.ran("second")

    # @mara verifies REQ-CACHE-RETENTION
    def test_shared_copy_stays_until_its_last_result_goes(self):
        self.ran("mine")
        first, shared = self.fake("a", GIB, 5 * DAY)
        second, _ = self.fake("b", GIB, 2 * DAY, copy=shared.name)
        third = self.fake("c", GIB * 3 // 2, 3 * DAY)
        self.ran("new")
        self.assert_gone(first, *third)
        self.assert_kept(second, shared)

    # @mara verifies REQ-CACHE-RETENTION
    def test_recent_files_stay_above_the_limit(self):
        self.ran("mine")
        recent = self.fake("a", 2 * GIB, MINUTE)
        orphan = self.copies / ("d" * 64)
        orphan.write_text("about to get a record")
        self.age(orphan, 20 * 60 * MINUTE)
        self.ran("new")
        self.assertGreater(self.total(), 2 * GIB)
        self.assert_kept(*recent, orphan)
        # The result is old, but another call just wrote the same copy again.
        self.age(recent[0], 2 * DAY)
        self.ran("newer")
        self.assert_gone(recent[0])
        self.assert_kept(recent[1])

    # @mara verifies REQ-CACHE-RETENTION
    def test_idle_damaged_and_interrupted_files_go_once_a_day(self):
        self.ran("mine")
        old = self.fake("a", 10, 31 * DAY)
        idle = self.fake("b", 10, 29 * DAY)
        damaged = self.records / f"{'c' * 64}.json"
        damaged.write_text("{")
        scrap = self.copies / ".dev-output-1-1"
        scrap.write_text("half")
        for path in (damaged, scrap):
            self.age(path, 2 * DAY)
        self.ran("same day")
        self.assert_kept(*old, damaged, scrap)
        self.age(self.common / "dev-cache-swept", 2 * DAY)
        self.ran("next day")
        self.assert_gone(*old, damaged, scrap)
        self.assert_kept(*idle)

    # @mara verifies REQ-CACHE-RETENTION
    # @mara verifies REQ-CACHE-PASS
    def test_impossible_times_and_sizes_end_no_task_and_protect_no_file(self):
        self.ran("mine")
        swept = self.common / "dev-cache-swept"
        for number, seconds in enumerate((300 * 365 * DAY, -10 * DAY)):
            with self.subTest(seconds):
                odd = self.fake("a", 3 * GIB, seconds)
                self.age(swept, seconds)
                self.ran(f"run {number}")
                self.assert_gone(*odd)
                self.assertLess(abs(time.time() - swept.stat().st_mtime), MINUTE)
        # The sum of these would overflow. ext4 refuses such a size, but also allows no file that could.
        size = 2 ** 62
        try:
            with open(self.base / "probe", "wb") as probe:
                probe.truncate(size)
        except OSError:
            size = 2 ** 43
        huge = [self.fake(letter, size, 2 * DAY) for letter in "abcde"]
        self.ran("huge")
        for pair in huge:
            self.assert_gone(*pair)

    # @mara verifies REQ-CACHE-RETENTION
    def test_what_cannot_be_removed_counts_and_keeps_its_copies(self):
        if os.geteuid() == 0:
            self.fail("root can remove everything, so run this test as another user")
        self.ran("mine")
        record, copy = self.fake("a", 3 * GIB, 5 * DAY)
        self.records.chmod(0o500)
        try:
            self.reused("mine")
        finally:
            self.records.chmod(0o700)
        self.assert_kept(record, copy)

        # Checks store no copy, so they can go on while that directory refuses changes.
        self.describe()
        other, _ = self.fake("b", 10, 4 * DAY)
        self.copies.chmod(0o500)
        try:
            self.ran("check")
        finally:
            self.copies.chmod(0o700)
        self.assert_gone(record, other)
        self.assert_kept(copy)

    # @mara verifies REQ-CACHE-RETENTION
    def test_restore_in_progress_finishes_after_its_result_is_removed(self):
        big = 96 * 1024 * 1024
        self.task("import pathlib\npathlib.Path('out').mkdir(exist_ok=True)\n"
                  "with open('out/report', 'w') as out:\n"
                  "    out.write(os.environ['MODE'])\n"
                  f"    out.truncate({big} if os.environ['MODE'] == 'big' else 5)\n")
        linked = self.base / "second/linked"
        git("worktree", "add", "-q", "--detach", str(linked), cwd=self.repo)
        report = self.repo / "out/report"
        for attempt in range(20):
            self.assertEqual(self.check(env=self.mode("big")).returncode, 0)
            for path in [*self.records.iterdir(), *self.copies.iterdir()]:
                self.age(path, 5 * DAY)
            self.fake("a", 2 * GIB, 4 * DAY)
            report.write_text("old")
            runs = self.runs()
            proc = subprocess.Popen([self.dev, "check"], cwd=self.repo, env=self.mode("big"),
                                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            try:
                while proc.poll() is None and not list(report.parent.glob(".dev-output-*")):
                    time.sleep(0.0005)
                proc.send_signal(signal.SIGSTOP)
                time.sleep(0.02)
                part = list(report.parent.glob(".dev-output-*"))
                caught = bool(part) and part[0].stat().st_size < big
                if caught:
                    other = self.check(cwd=linked, env=self.mode(f"{attempt:05}"))
                    self.assertIn("running", other.stderr)
                    self.assertEqual([p for p in self.copies.iterdir() if p.stat().st_size == big], [])
                proc.send_signal(signal.SIGCONT)
                _, err = proc.communicate(timeout=20)
            finally:
                proc.kill()
                proc.wait()
                proc.stderr.close()
            if caught:
                self.assertIn("reused pass", err)
                self.assertEqual(self.runs(), runs + 1)
                self.assertEqual(report.stat().st_size, big)
                # The reuse must not bring back the record of a copy that is gone.
                self.assertEqual(len([p for p in self.records.iterdir() if p.name != f"{'a' * 64}.json"]), 1)
                return
        self.fail("no call was still restoring when it was stopped")

    # @mara verifies REQ-CACHE-RETENTION
    def test_long_group_keeps_the_copies_of_all_its_steps(self):
        (self.repo / "dev.toml").write_text(
            'format = 1\n[task.slow]\nextension = "fixture"\nweight = "light"\n'
            '[task.fast]\nextension = "fixture"\nweight = "light"\n'
            '[task.both]\nneeds = ["slow", "fast"]\n')
        self.origin = commit("feat: group", cwd=self.repo)
        self.script(self.helper, "import json, sys\nname = json.load(sys.stdin)['task']\n"
                    "print(json.dumps(dict(version=1, inputs=dict(files=['dev.toml'], trees=['src'], env=[],"
                    " tools=[], consumes=[], outputs=['out/' + name]))))\n")
        gate = self.base / "gate"
        self.task(f"""import pathlib, time
pathlib.Path('out').mkdir(exist_ok=True)
pathlib.Path('out', sys.argv[1]).write_text(sys.argv[1])
end = time.monotonic() + 20
while sys.argv[1] == 'slow' and not pathlib.Path({str(gate)!r}).exists() and time.monotonic() < end:
    time.sleep(0.01)
""")
        proc = subprocess.Popen([self.dev, "both"], cwd=self.repo, env=self.env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        try:
            end = time.monotonic() + 20
            while not (self.copies.exists() and [p for p in self.copies.iterdir() if len(p.name) == 64]):
                self.assertLess(time.monotonic(), end)
                time.sleep(0.01)
            for path in self.copies.iterdir():
                self.age(path, 15 * MINUTE)
            self.records.mkdir(mode=0o700, exist_ok=True)
            self.fake("a", 3 * GIB, 5 * DAY)
            gate.touch()
            _, err = proc.communicate(timeout=20)
        finally:
            proc.kill()
            proc.wait()
            proc.stderr.close()
        self.assertEqual(proc.returncode, 0, err)
        before = self.runs()
        shutil.rmtree(self.repo / "out")
        again = self.call("both", cwd=self.repo, env=self.env)
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(self.runs(), before, again.stderr)
