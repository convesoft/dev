"""Keeps the cache within its limit, through the real CLI."""
import json
import os
import shutil
import time

from cache_support import CacheTest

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
