"""Restores promised files from an earlier run, through the real CLI."""
import json
import os
import shutil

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
