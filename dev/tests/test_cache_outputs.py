"""Restores promised files from an earlier run, through the real CLI."""
import json
import os
import shutil
import signal
import subprocess
import time

from cache_support import CacheTest
from support import commit, git

BUILD = """
import pathlib
out = pathlib.Path("out/deep")
out.mkdir(parents=True, exist_ok=True)
(out / "program").write_text("#!/bin/sh\\necho built\\n")
(out / "program").chmod(0o755)
pathlib.Path("out/report").write_text("one test passed\\n")
pathlib.Path("out/report").chmod(0o640)
"""

# Large enough to stop a call while it copies. The file has no data on disk, only the copies do.
BIG = 96 * 1024 * 1024


class CacheOutputsTest(CacheTest):
    def setUp(self):
        super().setUp()
        self.describe(outputs=["out/report", "out/deep/program"])
        self.task(BUILD)
        self.store = self.repo / ".git/dev-outputs-v1"
        self.report = self.repo / "out/report"
        self.program_file = self.repo / "out/deep/program"

    def ran(self, **options):
        before = self.runs()
        result = self.check(**options)
        self.assertEqual(self.runs(), before + 1, result.stderr)
        self.assertNotIn("reused pass", result.stderr)
        return result

    def reused(self, **options):
        before = self.runs()
        result = self.check(**options)
        self.assertEqual(self.runs(), before, result.stderr)
        self.assertIn(f"reused pass from {self.origin}, with 2 files", result.stderr)
        self.assert_no_scraps()
        return result

    def assert_built(self, root):
        report, program = root / "out/report", root / "out/deep/program"
        self.assertEqual(report.read_text(), "one test passed\n")
        self.assertEqual(report.stat().st_mode & 0o7777, 0o640)
        self.assertEqual(program.read_text(), "#!/bin/sh\necho built\n")
        self.assertEqual(program.stat().st_mode & 0o7777, 0o755)

    def assert_no_scraps(self):
        self.assertEqual(list(self.base.rglob(".dev-output-*")), [])

    def copy_of(self, path):
        """The stored copy with the contents of `path`."""
        [found] = [copy for copy in self.store.iterdir() if copy.read_bytes() == path.read_bytes()]
        return found

    def records(self):
        return list((self.repo / ".git/dev-passes-v1").glob("*.json"))

    # @mara verifies REQ-CACHE-RESTORE
    # @mara verifies REQ-CACHE-OUTPUTS
    def test_linked_worktree_gets_every_file_with_its_mode_and_stays_independent(self):
        linked = self.base / "second/linked"
        git("worktree", "add", "-q", "--detach", str(linked), cwd=self.repo)
        self.ran()
        (linked / "out").mkdir()
        (linked / "out/mine").write_text("keep")
        old = os.umask(0o077)
        try:
            self.reused(cwd=linked)
        finally:
            os.umask(old)
        self.assert_built(linked)
        self.assertEqual((linked / "out/mine").read_text(), "keep")
        self.assertEqual(self.call_program(linked), "built\n")

        (linked / "out/report").write_text("changed here")
        self.assert_built(self.repo)
        shutil.rmtree(linked / "out")
        self.reused(cwd=linked)
        self.assert_built(linked)

    def call_program(self, root):
        return os.popen(f"'{root / 'out/deep/program'}'").read()

    # @mara verifies REQ-CACHE-RESTORE
    def test_missing_and_changed_files_come_back_and_current_ones_stay_untouched(self):
        self.ran()
        inode = self.program_file.stat().st_ino
        self.report.unlink()
        self.reused()
        self.assert_built(self.repo)
        self.assertEqual(self.program_file.stat().st_ino, inode)
        self.report.write_text("stale")
        self.program_file.chmod(0o600)
        self.reused()
        self.assert_built(self.repo)

    # @mara verifies REQ-CACHE-RESTORE
    def test_missing_or_damaged_copy_replaces_nothing_and_runs_the_task_again(self):
        seen = self.base / "seen"
        self.task(f"\nimport pathlib\nr = pathlib.Path('out/report')\n"
                  f"pathlib.Path({str(seen)!r}).write_text(r.read_text() if r.exists() else 'none')\n" + BUILD)
        self.ran()
        # The report comes last in the order of restoring, so the other file is ready before it.
        for name, harm in (("damaged", lambda copy: copy.write_text("one test PASSED\n")),
                           ("missing", lambda copy: copy.unlink())):
            with self.subTest(name):
                harm(self.copy_of(self.report))
                self.report.write_text("stale")
                self.program_file.write_text("stale program")
                self.ran()
                self.assertEqual(seen.read_text(), "stale")
                self.assert_built(self.repo)
                self.assert_no_scraps()
                self.report.unlink()
                self.reused()
                self.assert_built(self.repo)

    # @mara verifies REQ-CACHE-RESTORE
    def test_folder_that_refuses_new_files_runs_the_task(self):
        if os.geteuid() == 0:
            self.fail("root can write everywhere, so run this test as another user")
        self.ran()
        self.report.write_text("stale")
        folder = self.report.parent
        folder.chmod(0o555)
        try:
            self.ran()
        finally:
            folder.chmod(0o755)
        self.assert_built(self.repo)
        self.assert_no_scraps()

    # @mara verifies REQ-CACHE-RESTORE
    def test_record_cannot_send_a_file_elsewhere(self):
        self.ran()
        for path in ("../escaped", "src/input"):
            with self.subTest(path):
                [record] = self.records()
                data = json.loads(record.read_text())
                data["outputs"][0]["path"] = path
                record.write_text(json.dumps(data))
                self.ran()
                self.assertFalse((self.base / "escaped").exists())
                self.assertEqual((self.repo / "src/input").read_text(), "one")
                self.reused()

    # @mara verifies REQ-CACHE-OUTPUTS
    def test_run_without_every_ordinary_promised_file_leaves_no_pass(self):
        for name, body in (("missing", BUILD + "pathlib.Path('out/report').unlink()\n"),
                           ("link", BUILD + "r = pathlib.Path('out/report')\nr.unlink()\nr.symlink_to('deep/program')\n"),
                           ("set-user-ID", BUILD + "(out / 'program').chmod(0o4755)\n")):
            with self.subTest(name):
                shutil.rmtree(self.repo / "out", ignore_errors=True)
                self.task(body)
                self.ran()
                self.assertEqual(self.records(), [])
                self.assertEqual(list(self.store.glob(".*")), [])

    # @mara verifies REQ-CACHE-OUTPUTS
    def test_opted_out_caller_stores_and_restores_nothing(self):
        env = {**self.env, "DEV_CACHE": "0"}
        self.ran(env=env)
        self.assertFalse(self.store.exists())
        self.ran()
        self.report.unlink()
        self.ran(env=env)

    # @mara verifies REQ-CACHE-RESTORE
    # @mara verifies REQ-NEEDS
    def test_dependent_step_starts_with_the_restored_file(self):
        (self.repo / "dev.toml").write_text(
            'format = 1\n[task.check]\nextension = "fixture"\nweight = "light"\n'
            '[task.use]\nneeds = ["check"]\nrun = "cat out/report"\nweight = "light"\n')
        self.origin = commit("feat: use the report", cwd=self.repo)
        linked = self.base / "second/linked"
        git("worktree", "add", "-q", "--detach", str(linked), cwd=self.repo)
        first = self.call("use", cwd=self.repo, env=self.env)
        self.assertEqual(first.returncode, 0, first.stderr)
        second = self.call("use", cwd=linked, env=self.env)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("one test passed", second.stdout)
        self.assertIn("with 2 files", second.stderr)
        self.assertEqual(self.runs(), 1)
        self.assert_built(linked)

    def start(self, **changes):
        proc = subprocess.Popen([self.dev, "check"], cwd=self.repo, env={**self.env, **changes},
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        self.addCleanup(proc.stderr.close)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        return proc

    def wait_until(self, holds, proc):
        deadline = time.monotonic() + 20
        while not holds():
            self.assertIsNone(proc.poll(), "dev ended too early")
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.001)

    # @mara verifies REQ-CACHE-OUTPUTS
    def test_overlapping_calls_never_store_the_files_of_each_other(self):
        gate = self.base / "gate"
        self.task(BUILD + f"""
import time
mode = os.environ["MODE"]
pathlib.Path("out/report").write_text(mode)
gate = pathlib.Path({str(gate)!r})
if mode == "one" and not gate.exists():
    gate.touch()
    end = time.monotonic() + 20
    while gate.exists() and time.monotonic() < end:
        time.sleep(0.01)
    gate.touch()
""")
        one, two = {**self.env, "MODE": "one"}, {**self.env, "MODE": "two"}
        # The last mask takes the right to write from the owner, which must not prevent the mark.
        for name, other, mask in (("caching", two, 0o022), ("opted out", {**two, "DEV_CACHE": "0"}, 0o022), ("mask", two, 0o200)):
            with self.subTest(name):
                gate.unlink(missing_ok=True)
                usual = os.umask(mask)
                try:
                    slow = self.start(MODE="one")
                finally:
                    os.umask(usual)
                self.wait_until(gate.exists, slow)
                self.ran(env=other)
                gate.unlink()
                _, err = slow.communicate(timeout=20)
                self.assertEqual(slow.returncode, 0, err)
                self.assertEqual(self.records(), [])
                self.assertEqual(list((self.repo / ".git/dev-running-v1").glob("*.run")), [])
        self.ran(env=one)
        self.assertEqual(self.report.read_text(), "one")
        self.report.unlink()
        self.reused(env=one)
        self.assertEqual(self.report.read_text(), "one")

    # @mara verifies REQ-CACHE-OUTPUTS
    def test_entry_of_a_killed_call_does_not_prevent_later_passes(self):
        gate = self.base / "gate"
        self.task(BUILD + f"""
import time
gate = pathlib.Path({str(gate)!r})
if not gate.exists():
    gate.write_text(str(os.getpid()))
    time.sleep(20)
""")
        proc = self.start()
        self.wait_until(lambda: gate.exists() and gate.read_text(), proc)
        proc.kill()
        proc.wait()
        os.kill(int(gate.read_text()), signal.SIGKILL)
        [entry] = (self.repo / ".git/dev-running-v1").glob("*.run")
        entry.chmod(0o400)
        self.ran()
        self.reused()
        self.assertEqual(list((self.repo / ".git/dev-running-v1").glob("*.run")), [])

    def stop_during_copy(self, folder):
        """Ends a call while it writes a large copy in `folder`."""
        for _ in range(20):
            proc = self.start()
            while proc.poll() is None and not list(folder.glob(".dev-output-*")):
                time.sleep(0.0005)
            if proc.poll() is None:
                proc.send_signal(signal.SIGSTOP)
                time.sleep(0.02)
                part = list(folder.glob(".dev-output-*"))
                if part and part[0].stat().st_size < BIG:
                    proc.send_signal(signal.SIGTERM)
                    proc.send_signal(signal.SIGCONT)
                    self.assertIn(proc.wait(timeout=20), (-signal.SIGTERM, 128 + signal.SIGTERM))
                    self.assertEqual(list(folder.glob(".dev-output-*")), [])
                    return
                proc.send_signal(signal.SIGCONT)
            proc.wait(timeout=20)
            self.reset()
        self.fail("no call was still copying when it was stopped")

    # @mara verifies REQ-CACHE-OUTPUTS
    # @mara verifies REQ-CACHE-RESTORE
    def test_signal_ends_a_large_copy_and_replaces_nothing(self):
        big = self.repo / "out/big"
        self.describe(outputs=["out/big", "out/report"])
        self.task(BUILD + f"with open('out/big', 'wb') as f:\n    f.truncate({BIG})\n")
        self.store.mkdir(mode=0o700)

        def forget():
            for path in [*self.records(), *self.store.iterdir()]:
                path.unlink()

        self.reset = forget
        self.stop_during_copy(self.store)
        self.assertEqual(self.records(), [])

        self.ran()
        runs = self.runs()

        def spoil():
            big.write_text("old")
            self.report.write_text("old")

        self.reset = spoil
        spoil()
        self.stop_during_copy(big.parent)
        self.assertEqual((big.read_text(), self.report.read_text()), ("old", "old"))
        self.assertEqual(self.runs(), runs)
        self.reused()
        self.assertEqual(big.stat().st_size, BIG)
