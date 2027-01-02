"""Safe publication of local pass records through the real CLI."""
import contextlib
import json
import os
import pathlib
import re
import resource
import signal
import subprocess
import tempfile
import time

from cache_support import CacheTest
from support import alive, commit, git

# Two in-flight checks of the same key both reach the real task and wait for
# each other at a bounded barrier outside the checkout.
BARRIER_TASK = """
import os, pathlib, sys, time
base = pathlib.Path(os.environ["BARRIER"])
pid = os.getpid()
(base / f"{pid}.pid").write_text(str(pid))
(base / f"{pid}.arrived").write_text("arrived")
deadline = time.monotonic() + 10
while len(list(base.glob("*.arrived"))) < 2:
    if time.monotonic() >= deadline:
        sys.exit(97)
    time.sleep(0.01)
(base / f"{pid}.passed").write_text("passed")
"""

# The task holds before success while the control file exists. The script
# stays unchanged between runs, so both runs keep the same input key.
HOLD_TASK = """
import os, pathlib, time
control = pathlib.Path(os.environ["CONTROL"])
pid = os.getpid()
(control / "started").write_text(str(pid))
deadline = time.monotonic() + 25
while (control / "hold").exists() and time.monotonic() < deadline:
    time.sleep(0.01)
"""

START_TIMEOUT = 10
RUN_TIMEOUT = 25
STOP_TIMEOUT = 5


class CacheStoreTest(CacheTest):
    def pass_dir(self):
        return self.repo / ".git" / "dev-passes-v1"

    def published_records(self):
        folder = self.pass_dir()
        if folder.is_symlink() or not folder.is_dir():
            return []
        return sorted(
            path for path in folder.iterdir()
            if path.is_file() and re.fullmatch(r"[0-9a-fA-F]{64}\.json", path.name)
        )

    def assert_one_complete_record(self, *, entries_only=True):
        folder = self.pass_dir()
        self.assertTrue(folder.is_dir() and not folder.is_symlink())
        records = self.published_records()
        self.assertEqual(len(records), 1, sorted(p.name for p in folder.iterdir()))
        record = records[0]
        if entries_only:
            self.assertEqual(sorted(p.name for p in folder.iterdir()), [record.name])
        data = json.loads(record.read_text())
        self.assertEqual(set(data), {"version", "key", "origin", "duration_ns", "outputs"})
        self.assertEqual(data["version"], 2)
        self.assertEqual(data["key"], record.stem)
        self.assertEqual(data["origin"], self.origin)
        self.assertIsInstance(data["duration_ns"], int)
        self.assertNotIsInstance(data["duration_ns"], bool)
        self.assertGreaterEqual(data["duration_ns"], 0)
        return record, data

    def start_check(self, stderr=subprocess.PIPE):
        return subprocess.Popen(
            [self.dev, "check"], cwd=self.repo, env=self.env,
            stdout=subprocess.PIPE, stderr=stderr, text=True,
        )

    def wait_for_task(self, proc, control):
        deadline = time.monotonic() + START_TIMEOUT
        while not (control / "started").exists():
            if proc.poll() is not None:
                _, err = proc.communicate(timeout=STOP_TIMEOUT)
                self.fail(f"dev exited before the task started: {err}")
            if time.monotonic() >= deadline:
                self.fail("the task did not start before the deadline")
            time.sleep(0.02)

    def cleanup_process(self, proc):
        if proc is None:
            return
        if proc.poll() is None:
            proc.kill()
        try:
            proc.wait(timeout=STOP_TIMEOUT)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=STOP_TIMEOUT)
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass

    def cleanup_pid(self, pid_file):
        try:
            pid = int(pathlib.Path(pid_file).read_text())
        except (OSError, ValueError):
            return
        if not alive(pid):
            return
        try:
            cmdline = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes()
        except OSError:
            return
        if str(self.program).encode() not in cmdline:
            return
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            return
        deadline = time.monotonic() + STOP_TIMEOUT
        while alive(pid) and time.monotonic() < deadline:
            time.sleep(0.01)

    # @mara verifies REQ-CACHE-PASS
    def test_concurrent_same_key_checks_publish_one_complete_record_and_later_hit(self):
        barrier = self.base / "barrier"
        barrier.mkdir()
        self.env["BARRIER"] = str(barrier)
        self.task(BARRIER_TASK)
        procs = []
        outputs = []
        try:
            procs = [self.start_check(), self.start_check()]
            for proc in procs:
                outputs.append(proc.communicate(timeout=RUN_TIMEOUT))
        finally:
            for proc in procs:
                self.cleanup_process(proc)
            for pid_file in barrier.glob("*.pid"):
                self.cleanup_pid(pid_file)
        for proc, (_, err) in zip(procs, outputs):
            self.assertEqual(proc.returncode, 0, err)
            self.assertIn("running", err)
        self.assertEqual(self.runs(), 2)
        self.assertEqual(len(list(barrier.glob("*.passed"))), 2)

        self.assert_one_complete_record()
        hit = self.check()
        self.assertEqual(hit.returncode, 0, hit.stderr)
        self.assertIn("reused pass", hit.stderr)
        self.assertEqual(self.runs(), 2)
        self.assert_one_complete_record()

    # @mara verifies REQ-CACHE-PASS
    def test_sigterm_to_dev_before_success_publishes_no_pass_and_next_run_hits(self):
        control = self.base / "control"
        control.mkdir()
        (control / "hold").write_text("hold")
        self.env["CONTROL"] = str(control)
        self.task(HOLD_TASK)
        proc = self.start_check()
        try:
            self.wait_for_task(proc, control)
            self.assertEqual(self.published_records(), [])
            proc.send_signal(signal.SIGTERM)
            _, err = proc.communicate(timeout=START_TIMEOUT)
            self.assertIn(proc.returncode, (-signal.SIGTERM, 128 + signal.SIGTERM), err)
        finally:
            self.cleanup_process(proc)
            (control / "hold").unlink(missing_ok=True)
            self.cleanup_pid(control / "started")

        self.assertEqual(self.published_records(), [])
        self.assertEqual(self.runs(), 1)
        ran = self.check()
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertIn("running", ran.stderr)
        self.assertEqual(self.runs(), 2)
        self.assert_one_complete_record()
        hit = self.check()
        self.assertEqual(hit.returncode, 0, hit.stderr)
        self.assertIn("reused pass", hit.stderr)
        self.assertEqual(self.runs(), 2)
        self.assert_one_complete_record()

    def stop_while_nobody_reads_stderr(self):
        """Stops a check that cannot report its progress, and returns its status and report."""
        read, write = os.pipe()
        try:
            os.set_blocking(write, False)
            with contextlib.suppress(BlockingIOError):
                while True:
                    os.write(write, b"x" * 4096)
            os.set_blocking(write, True)
            proc = self.start_check(stderr=write)
        finally:
            os.close(write)
        try:
            # The helper runs just before the report.
            deadline = time.monotonic() + START_TIMEOUT
            while not self.described.exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(self.described.exists())
            with self.assertRaises(subprocess.TimeoutExpired):
                proc.wait(timeout=0.5)
            proc.send_signal(signal.SIGTERM)
            return proc.wait(timeout=STOP_TIMEOUT), b"".join(iter(lambda: os.read(read, 65536), b""))
        finally:
            self.cleanup_process(proc)
            os.close(read)

    # @mara verifies REQ-CACHE-PASS
    def test_sigterm_ends_a_miss_and_a_hit_whose_report_nobody_reads(self):
        self.described = self.base / "described"
        self.script(self.helper, "import os, sys\nsys.stdin.read()\n"
                    f"open({str(self.described)!r}, 'w').close()\n"
                    'print(open(os.environ["REPLY"]).read())\n')
        status, report = self.stop_while_nobody_reads_stderr()
        self.assertIn(status, (-signal.SIGTERM, 128 + signal.SIGTERM))
        self.assertNotIn(b"running", report)
        self.assertEqual(self.runs(), 0)
        self.assertEqual(self.published_records(), [])

        self.check()
        self.assertEqual(self.runs(), 1)
        self.described.unlink()
        status, report = self.stop_while_nobody_reads_stderr()
        self.assertIn(status, (-signal.SIGTERM, 128 + signal.SIGTERM))
        self.assertNotIn(b"reused pass", report)
        self.assertEqual(self.runs(), 1)

    # @mara verifies REQ-CACHE-PASS
    def test_truncated_record_reruns_and_repairs(self):
        first = self.check()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("running", first.stderr)
        self.assertEqual(self.runs(), 1)
        record, original = self.assert_one_complete_record()
        raw = record.read_text()
        record.write_text(raw[: max(1, len(raw) // 2)])
        self.assertNotEqual(record.read_text(), raw)

        rerun = self.check()
        self.assertEqual(rerun.returncode, 0, rerun.stderr)
        self.assertIn("running", rerun.stderr)
        self.assertEqual(self.runs(), 2)
        repaired, data = self.assert_one_complete_record()
        self.assertEqual(repaired, record)
        self.assertEqual(data["key"], original["key"])

        hit = self.check()
        self.assertEqual(hit.returncode, 0, hit.stderr)
        self.assertIn("reused pass", hit.stderr)
        self.assertEqual(self.runs(), 2)
        self.assert_one_complete_record()

    # @mara verifies REQ-CACHE-PASS
    def test_wrong_key_record_reruns_and_repairs(self):
        first = self.check()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("running", first.stderr)
        self.assertEqual(self.runs(), 1)
        record, original = self.assert_one_complete_record()
        data = json.loads(record.read_text())
        wrong = "0" * 64 if original["key"] != "0" * 64 else "f" * 64
        data["key"] = wrong
        record.write_text(json.dumps(data))

        rerun = self.check()
        self.assertEqual(rerun.returncode, 0, rerun.stderr)
        self.assertIn("running", rerun.stderr)
        self.assertEqual(self.runs(), 2)
        repaired, repaired_data = self.assert_one_complete_record()
        self.assertEqual(repaired, record)
        self.assertEqual(repaired_data["key"], original["key"])
        self.assertNotEqual(repaired_data["key"], wrong)

        hit = self.check()
        self.assertEqual(hit.returncode, 0, hit.stderr)
        self.assertIn("reused pass", hit.stderr)
        self.assertEqual(self.runs(), 2)
        self.assert_one_complete_record()

    # @mara verifies REQ-CACHE-PASS
    def test_unrelated_temp_record_is_ignored(self):
        first = self.check()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(self.runs(), 1)
        record, data = self.assert_one_complete_record()
        folder = self.pass_dir()
        temp = folder / f"{data['key']}.json.tmp"
        temp.write_text(record.read_text())
        record.unlink()
        unrelated = folder / "unrelated.tmp"
        unrelated.write_text("{not json")

        rerun = self.check()
        self.assertEqual(rerun.returncode, 0, rerun.stderr)
        self.assertIn("running", rerun.stderr)
        self.assertEqual(self.runs(), 2)
        record, _ = self.assert_one_complete_record(entries_only=False)

        extra = folder / f"{'a' * 64}.json.tmp"
        extra.write_text(json.dumps({
            "version": 2, "key": "a" * 64, "origin": self.origin, "duration_ns": 1, "outputs": [],
        }))
        hit = self.check()
        self.assertEqual(hit.returncode, 0, hit.stderr)
        self.assertIn("reused pass", hit.stderr)
        self.assertEqual(self.runs(), 2)
        self.assert_one_complete_record(entries_only=False)

    # @mara verifies REQ-CACHE-PASS
    def test_symlink_cache_directory_cannot_suppress_task_or_write_outside(self):
        first = self.check()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(self.runs(), 1)
        record, _ = self.assert_one_complete_record()
        outside = self.base / "outside"
        outside.mkdir()
        saved = record.read_bytes()
        moved = outside / record.name
        record.rename(moved)
        folder = self.pass_dir()
        folder.rmdir()
        os.symlink(str(outside), str(folder), target_is_directory=True)
        before = os.stat(moved)

        rerun = self.check()
        self.assertEqual(rerun.returncode, 0, rerun.stderr)
        self.assertIn("running", rerun.stderr)
        self.assertNotIn("reused pass", rerun.stderr)
        self.assertEqual(self.runs(), 2)
        self.assertEqual(sorted(p.name for p in outside.iterdir()), [moved.name])
        self.assertEqual(moved.read_bytes(), saved)
        after = os.stat(moved)
        self.assertEqual((after.st_ino, after.st_mtime_ns), (before.st_ino, before.st_mtime_ns))

    # @mara verifies REQ-CACHE-PASS
    def test_regular_file_cache_path_cannot_suppress_task(self):
        folder = self.pass_dir()
        folder.write_text("not a directory\n")
        before = folder.read_bytes()
        ran = self.check()
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertIn("running", ran.stderr)
        self.assertEqual(self.runs(), 1)
        self.assertTrue(folder.is_file() and not folder.is_symlink())
        self.assertEqual(folder.read_bytes(), before)

    # @mara verifies REQ-CACHE-PASS
    def test_pass_record_size_limit_keeps_check_successful_and_retries(self):
        short = tempfile.TemporaryDirectory(prefix="r", dir=tempfile.gettempdir())
        self.addCleanup(short.cleanup)
        repo = pathlib.Path(short.name)
        (repo / "src").mkdir()
        git("init", "-q", "--object-format=sha256", cwd=repo)
        (repo / "src/input").write_text("one")
        (repo / "dev.toml").write_text(
            'format = 1\n[task.check]\nextension = "fixture"\nweight = "light"\n'
        )
        self.origin = commit("feat: fixture", cwd=repo)
        self.assertEqual(len(self.origin), 64)
        self.repo = repo

        described = self.base / "described"
        self.script(
            self.helper,
            'import os, sys\nsys.stdin.read()\n'
            f'with open({str(described)!r}, "a") as f:\n    f.write("described\\n")\n'
            'print(open(os.environ["REPLY"]).read())\n',
        )
        # Set the limit after description. The request names the checkout twice
        # and can itself exceed 180 bytes when the temporary path is long.
        control = self.base / "control"
        control.mkdir()
        (control / "hold").touch()
        self.env["CONTROL"] = str(control)
        self.task(HOLD_TASK)
        proc = self.start_check()
        try:
            self.wait_for_task(proc, control)
            resource.prlimit(proc.pid, resource.RLIMIT_FSIZE, (180, 180))
            (control / "hold").unlink()
            _, err = proc.communicate(timeout=RUN_TIMEOUT)
            self.assertEqual(proc.returncode, 0, err)
            self.assertIn("running", err)
            self.assertNotIn("ignoring an invalid input description", err)
        finally:
            self.cleanup_process(proc)
            (control / "hold").unlink(missing_ok=True)
            self.cleanup_pid(control / "started")
        self.assertEqual(described.read_text().splitlines(), ["described"])
        self.assertEqual(self.runs(), 1)
        self.assertEqual(self.published_records(), [])

        retry = self.check()
        self.assertEqual(retry.returncode, 0, retry.stderr)
        self.assertIn("running", retry.stderr)
        self.assertEqual(described.read_text().splitlines(), ["described", "described"])
        self.assertEqual(self.runs(), 2)
        self.assert_one_complete_record()
        hit = self.check()
        self.assertEqual(hit.returncode, 0, hit.stderr)
        self.assertIn("reused pass", hit.stderr)
        self.assertEqual(self.runs(), 2)
        self.assert_one_complete_record()

    # @mara verifies REQ-CACHE-PASS
    def test_full_stderr_file_does_not_stop_eligible_check(self):
        full = self.base / "stderr-full"
        payload = b"x" * 1024
        full.write_bytes(payload)
        limit = 1024

        def cap_files():
            resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))

        with open(full, "ab") as sink:
            ran = subprocess.run(
                [self.dev, "check"], cwd=self.repo, env=self.env,
                stdout=subprocess.PIPE, stderr=sink,
                preexec_fn=cap_files, timeout=RUN_TIMEOUT,
            )
        self.assertEqual(ran.returncode, 0, ran.stdout)
        self.assertEqual(self.runs(), 1)
        self.assertEqual(full.read_bytes(), payload)
        self.assert_one_complete_record()
