"""Checks cached checks resolve relative working directories and PATH entries per checkout."""
import os

from cache_support import CacheTest
from support import commit, git

RUN = 'import os, sys\nwith open(os.environ["RUNS"], "a") as f:\n    f.write("run\\n")\n'
HELPER = 'import os, sys\nsys.stdin.read()\nprint(open(os.environ["REPLY"]).read())\n'
VERDICT = (
    "\n"
    'verdict = open("verdict").read().strip()\n'
    'if verdict != "allow":\n'
    "    sys.exit(42)\n"
)


class CachePathsTest(CacheTest):
    def linked_worktree(self):
        (self.base / "second").mkdir()
        linked = self.base / "second" / "linked"
        git("worktree", "add", "-q", "-b", "linked", str(linked), cwd=self.repo)
        return linked

    def script_pair(self, directory, task_body):
        directory.mkdir(parents=True, exist_ok=True)
        self.script(directory / "dev-fixture", task_body)
        self.script(directory / "dev-fixture.inputs-v1", HELPER)

    def assert_linked_checkout_reruns_and_fails(self, linked, env=None):
        first = self.check(cwd=self.repo, env=env)
        self.assertEqual(self.runs(), 1, first.stderr)
        self.assertIn("running", first.stderr)
        self.assertNotIn("reused pass", first.stderr)
        second = self.check(cwd=linked, env=env, status=42)
        self.assertEqual(self.runs(), 2, second.stderr)
        self.assertIn("running", second.stderr)
        self.assertNotIn("reused pass", second.stderr)

    # @mara verifies REQ-CACHE-KEY
    def test_parent_relative_cwd_is_resolved_per_linked_worktree(self):
        config = self.repo / "dev.toml"
        config.write_text(config.read_text() + 'cwd = "../sibling"\n')
        self.origin = commit("feat: check in sibling", cwd=self.repo)
        linked = self.linked_worktree()
        for directory, verdict in (
            (self.base / "sibling", "allow"),
            (self.base / "second" / "sibling", "deny"),
        ):
            directory.mkdir(parents=True)
            (directory / "verdict").write_text(verdict)
        self.task(VERDICT)
        self.assert_linked_checkout_reruns_and_fails(linked)

    # @mara verifies REQ-CACHE-KEY
    def test_symlinked_relative_cwd_is_resolved_per_linked_worktree(self):
        config = self.repo / "dev.toml"
        config.write_text(config.read_text() + 'cwd = "sub"\n')
        self.origin = commit("feat: check in sub", cwd=self.repo)
        linked = self.linked_worktree()
        for directory, verdict in ((self.base / "allow", "allow"), (self.base / "deny", "deny")):
            directory.mkdir()
            (directory / "verdict").write_text(verdict)
        os.symlink(self.base / "allow", self.repo / "sub")
        os.symlink(self.base / "deny", linked / "sub")
        self.task(VERDICT)
        self.assert_linked_checkout_reruns_and_fails(linked)

    # @mara verifies REQ-CACHE-KEY
    def test_relative_path_entry_is_resolved_per_linked_worktree(self):
        linked = self.linked_worktree()
        body = (
            RUN
            + 'policy = open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "policy")).read().strip()\n'
            + 'if policy != "allow":\n'
            + "    sys.exit(42)\n"
        )
        for directory, policy in (
            (self.base / "extbin", "allow"),
            (self.base / "second" / "extbin", "deny"),
        ):
            self.script_pair(directory, body)
            (directory / "policy").write_text(policy)
        env = dict(self.env)
        env["PATH"] = "../extbin:/usr/bin:/bin"
        self.assert_linked_checkout_reruns_and_fails(linked, env=env)

    # @mara verifies REQ-CACHE-KEY
    def test_checkout_relative_bin_reuses_pass_across_linked_worktree(self):
        linked = self.linked_worktree()
        self.script_pair(self.repo / "bin", RUN)
        self.script_pair(linked / "bin", RUN)
        env = dict(self.env)
        env["PATH"] = "bin:/usr/bin:/bin"
        first = self.check(cwd=self.repo, env=env)
        self.assertEqual(self.runs(), 1, first.stderr)
        self.assertIn("running", first.stderr)
        self.assertNotIn("reused pass", first.stderr)
        second = self.check(cwd=linked, env=env)
        self.assertEqual(self.runs(), 1, second.stderr)
        self.assertIn("reused pass", second.stderr)
        self.assertNotIn("running", second.stderr)
