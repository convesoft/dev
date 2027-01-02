"""Checks cached checks notice changes to files, trees, consumed files and submodules."""
import os
import subprocess

from cache_support import CacheTest
from support import commit, git


class CacheFilesTest(CacheTest):
    def expect_runs(self, runs, *, timeout=10):
        result = subprocess.run(
            [self.dev, "check"], cwd=self.repo, env=self.env,
            capture_output=True, text=True, timeout=timeout,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.runs(), runs, result.stderr)

    # @mara verifies REQ-CACHE-KEY
    # @mara verifies REQ-CACHE-PASS
    def test_tree_hits_and_tracks_modes_ignored_files_renames_and_removals(self):
        (self.repo / ".gitignore").write_text("src/ignored.txt\n")
        src = self.repo / "src"
        input_file = src / "input"

        self.expect_runs(1)
        self.expect_runs(1)

        input_file.chmod(0o755)
        self.expect_runs(2)
        self.expect_runs(2)

        ignored = src / "ignored.txt"
        ignored.write_text("ignored one")
        git("check-ignore", "-q", "src/ignored.txt", cwd=self.repo)
        self.expect_runs(3)
        self.expect_runs(3)

        ignored.write_text("ignored two")
        self.expect_runs(4)
        self.expect_runs(4)

        renamed = src / "renamed"
        input_file.rename(renamed)
        self.expect_runs(5)
        self.expect_runs(5)

        renamed.unlink()
        self.expect_runs(6)
        self.expect_runs(6)

    # @mara verifies REQ-CACHE-KEY
    def test_missing_declared_file_bypasses_cache(self):
        declared = self.repo / "manifest"
        declared.write_text("present")
        self.describe(files=["dev.toml", "manifest"])

        self.expect_runs(1)
        self.expect_runs(1)

        declared.unlink()
        self.expect_runs(2)
        self.expect_runs(3)

    # @mara verifies REQ-CACHE-KEY
    def test_tree_symlink_bypasses_cache(self):
        self.expect_runs(1)
        self.expect_runs(1)

        os.symlink("input", self.repo / "src/link")
        self.expect_runs(2)
        self.expect_runs(3)

    # @mara verifies REQ-CACHE-KEY
    def test_tree_dangling_symlink_bypasses_cache(self):
        self.expect_runs(1)
        self.expect_runs(1)

        os.symlink("missing-target", self.repo / "src/dangling")
        self.expect_runs(2)
        self.expect_runs(3)

    # @mara verifies REQ-CACHE-KEY
    def test_tree_fifo_bypasses_cache_without_hanging(self):
        self.expect_runs(1)
        self.expect_runs(1)

        os.mkfifo(self.repo / "src/fifo")
        self.expect_runs(2, timeout=10)
        self.expect_runs(3, timeout=10)

    # @mara verifies REQ-CACHE-KEY
    # @mara verifies REQ-CACHE-PASS
    def test_consumed_file_change_mode_and_missing_invalidate(self):
        lib = self.repo / "obj" / "lib"
        lib.parent.mkdir()
        lib.write_text("library one")
        self.describe(consumes=["obj/lib"])

        self.expect_runs(1)
        self.expect_runs(1)

        lib.write_text("library two")
        self.expect_runs(2)
        self.expect_runs(2)

        lib.chmod(0o755)
        self.expect_runs(3)
        self.expect_runs(3)

        lib.unlink()
        self.expect_runs(4)
        self.expect_runs(5)

    # @mara verifies REQ-CACHE-PASS
    def test_input_changed_during_execution_publishes_no_pass(self):
        marker = self.base / "once"
        input_file = self.repo / "src" / "input"
        self.task(
            "import pathlib\n"
            f"marker = pathlib.Path({str(marker)!r})\n"
            "if not marker.exists():\n"
            f"    pathlib.Path({str(input_file)!r}).write_text('two')\n"
            "    marker.write_text('done')\n"
        )

        self.expect_runs(1)
        self.assertTrue(marker.exists())
        self.assertEqual(input_file.read_text(), "two")

        input_file.write_text("one")
        self.expect_runs(2)
        self.expect_runs(2)

        # The state after the changing task was never a valid pass either.
        input_file.write_text("two")
        self.expect_runs(3)

    # @mara verifies REQ-CACHE-KEY
    # @mara verifies REQ-CACHE-PASS
    def test_submodule_head_worktree_and_ignored_files_change_the_key(self):
        upstream = self.base / "upstream"
        upstream.mkdir()
        git("init", "-q", cwd=upstream)
        (upstream / ".gitignore").write_text("ignored.txt\n")
        (upstream / "lib.txt").write_text("sub one\n")
        first = commit("feat: first", cwd=upstream)

        sub = self.repo / "src" / "sub"
        git("submodule", "add", str(upstream), "src/sub", cwd=self.repo)
        commit("feat: add submodule", cwd=self.repo)

        self.expect_runs(1)
        self.expect_runs(1)

        git("commit", "--allow-empty", "-qm", "same files", cwd=upstream)
        second = git("rev-parse", "HEAD", cwd=upstream)
        self.assertNotEqual(second, first)
        git("fetch", "-q", cwd=sub)
        git("checkout", "-q", second, cwd=sub)
        self.expect_runs(2)
        self.expect_runs(2)

        (sub / "lib.txt").write_text("dirty edit\n")
        self.expect_runs(3)
        self.expect_runs(3)

        ignored = sub / "ignored.txt"
        ignored.write_text("ignored one\n")
        git("check-ignore", "-q", "ignored.txt", cwd=sub)
        self.expect_runs(4)
        self.expect_runs(4)

        ignored.write_text("ignored two\n")
        self.expect_runs(5)
        self.expect_runs(5)
