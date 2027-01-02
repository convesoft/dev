"""What `dev merge` does with the other commits when one fails, conflicts or cannot be checked."""
from merge_case import CONFIG, GATE, QueuedMergeTest
from support import commit, git


class MergeFailureTest(QueuedMergeTest):
    def check_with(self, script):
        """Every check waits for `go`, and then runs `script` in the candidate."""
        self.during(GATE % {"control": self.control} + script)

    def behind_a_lead(self, *paths):
        """Calls that all wait in the queue, so that they become one batch."""
        lead, *calls = self.queued(self.worker("lead"), *paths)
        self.go(*range(1, 12))
        self.end(lead)
        self.before = self.tip()
        return calls

    def checks(self):
        """How many checks ran after the one of the lead."""
        return len(self.lines("checked")) - 1

    def has(self, name):
        return name in git("ls-tree", "--name-only", "main", cwd=self.remote).split()

    # @mara verifies REQ-MERGE-FAILURE
    def test_a_pair_that_only_fails_together_loses_the_later_commit(self):
        self.check_with("[ ! -e a ] || [ ! -e b ] || { echo not together >&2; exit 7; }\n")
        a, b = (self.worker(name) for name in "ab")
        first, second = self.behind_a_lead(a, b)
        out, err = self.end(first)
        self.assertEqual(out, self.published(self.tip()))
        self.assertIn("2 commits do not pass together, so each is checked alone", err)
        out, err = self.end(second, 7)
        self.assertEqual(out, "")
        self.assertIn("not together", err)
        self.assertIn(f"{self.head(b)} did not pass with main of origin at {self.tip()}", err)
        self.assertEqual(self.parents(self.tip()), [self.before, self.head(a)])
        # Both, the first, and the second on top of the first.
        self.assertEqual(self.checks(), 3)
        self.assert_idle()

    # @mara verifies REQ-MERGE-FAILURE
    def test_halves_find_the_bad_commit_and_later_ones_stay_out(self):
        self.check_with("[ ! -e bad ] || exit 7\n")
        paths = [self.worker(name) for name in ("a", "b", "c", "bad")]
        # The fourth check is of the second half, and a call comes while it runs.
        calls = self.queued(self.worker("lead"), *paths)
        self.go(1, 2, 3)
        self.until_checks(4)
        late, = self.queued(self.worker("late"))
        self.go(*range(4, 12))
        outs = [self.end(call, status)[0] for call, status in zip(calls + [late], (0, 0, 0, 0, 7, 0))]
        lead, half, same, alone, bad, later = outs
        self.assertEqual(half, same)
        self.assertEqual(bad, "")
        ids = [out.split()[1] for out in (lead, half, alone, later)]
        heads = [self.head(path) for path in paths]
        self.assertEqual([self.parents(id) for id in ids[1:]], [[ids[0], *heads[:2]], [ids[1], heads[2]], [ids[2], self.head(self.base / "late")]])
        self.assertEqual(self.tip(), ids[3])
        # All four, each half, the two commits of the second half, and the late one.
        self.assertEqual(self.checks(), 6)
        self.assert_idle()

    def conflict(self, script):
        """The ends of three calls: the second conflicts with the first, and the third with none."""
        self.check_with(script)
        paths = [self.worker("first", "shared", "first\n"), self.worker("clash", "shared", "clash\n"), self.worker("other")]
        return paths, self.behind_a_lead(*paths)

    # @mara verifies REQ-MERGE-FAILURE
    def test_a_conflict_with_an_earlier_commit_holds_up_no_other(self):
        (first, clash, other), calls = self.conflict("")
        out, err = self.end(calls[0])
        self.assertIn(f"{self.head(clash)} waits until the earlier commits have a result", err)
        self.assertEqual(self.end(calls[2])[0], out)
        self.assertIn("conflicts with the base in shared", self.end(calls[1], 1)[1])
        self.assertEqual(self.parents(self.tip()), [self.before, self.head(first), self.head(other)])
        self.assertEqual(self.checks(), 1)
        self.assert_idle()

    # @mara verifies REQ-MERGE-FAILURE
    def test_a_conflict_with_a_commit_that_fails_is_merged(self):
        (_, clash, other), calls = self.conflict("! grep -qs first shared || exit 7\n")
        self.end(calls[0], 7)
        self.end(calls[1])
        self.end(calls[2])
        self.assertTrue(self.has("other"))
        self.assertEqual(git("show", "main:shared", cwd=self.remote), "clash")
        self.assert_idle()

    # @mara verifies REQ-MERGE-FAILURE
    def test_a_commit_on_top_of_an_earlier_one_follows_it(self):
        below = self.worker("below")
        above = self.base / "above"
        git("worktree", "add", "-q", "-b", "above", str(above), "below", cwd=self.repo)
        (above / "above").write_text("new\n")
        commit("feat: above", cwd=above)
        first, second = self.behind_a_lead(below, above)
        out, err = self.end(first)
        self.assertIn("also brings the commit", err)
        id = out.split()[1]
        self.assertEqual(self.end(second)[0], self.published(self.tip()))
        self.assertEqual(self.parents(self.tip()), [id, self.head(above)])
        self.assertEqual(self.checks(), 2)

    # @mara verifies REQ-MERGE-FAILURE
    def test_a_failed_setup_ends_the_batch_without_a_split(self):
        self.configure(CONFIG + f'\n[setup]\nrun = "sh {self.control}/setup"\n')
        git("switch", "-q", "main", cwd=self.repo)
        setup = self.control / "setup"
        setup.write_text(f'echo setup >>"{self.control}/setups"\n')
        self.first = commit("chore: setup", cwd=self.repo)
        git("push", "-q", "origin", "main", cwd=self.repo)
        paths = [self.worker(name) for name in "abc"]
        lead, *calls = self.queued(self.worker("lead"), *paths)
        # Its setup is over then, and only the next one shall fail.
        self.until_checks(1)
        setup.write_text(setup.read_text() + "echo no network >&2\nexit 9\n")
        self.go(*range(1, 12))
        self.end(lead)
        before = self.tip()
        results = [self.end(call, status)[1] for call, status in zip(calls, (9, 1, 1))]
        self.assertIn("no network", results[0])
        self.assertIn("dev setup failed for the merge candidate, so nothing was checked", results[0])
        for err in results[1:]:
            self.assertIn(f"process {calls[0].pid} in {paths[0]} could not prepare the merge candidate", err)
        self.assertEqual((self.tip(), len(self.lines("setups")), self.checks()), (before, 2, 0))
        self.assert_idle()

    # @mara verifies REQ-MERGE-FAILURE
    def test_a_candidate_without_a_place_ends_the_batch_once(self):
        calls = self.queued(self.worker("lead"), *(self.worker(name) for name in "ab"))
        places = self.state / "dev/merge"
        # The next `git fetch` is after the sweep and before the candidate of the second batch.
        self.once("fetch", f'mv "{places}" "{places}-old"; : >"{places}"\n')
        self.go(*range(1, 12))
        self.end(calls[0])
        errs = [self.end(call, status)[1] for call, status in zip(calls[1:], (2, 1))]
        places.unlink()
        places.with_name("merge-old").rename(places)
        self.assertIn("cannot place the merge candidate", errs[0])
        self.assertIn("could not prepare the merge candidate for this commit", errs[1])
        self.assertEqual(self.checks(), 0)

    # @mara verifies REQ-MERGE-FAILURE
    def test_a_failed_setup_does_not_speak_for_a_commit_that_is_merged(self):
        self.configure(CONFIG + f'\n[setup]\nrun = "sh {self.control}/setup"\n')
        git("switch", "-q", "main", cwd=self.repo)
        setup = self.control / "setup"
        setup.write_text("")
        self.first = commit("chore: setup", cwd=self.repo)
        git("push", "-q", "origin", "main", cwd=self.repo)
        paths = [self.worker(name) for name in "ab"]
        lead, first, second = self.queued(self.worker("lead"), *paths)
        self.go(1)
        self.end(lead)
        self.until_checks(2)
        other = self.head(paths[1])
        git("fetch", "-q", "origin", cwd=self.repo)
        merged = git("commit-tree", f"{other}^{{tree}}", "-p", self.tip(), "-p", other, "-m", "merge", cwd=self.repo)
        git("push", "-q", "origin", f"{merged}:main", cwd=self.repo)
        setup.write_text("exit 9\n")
        self.go(2)
        self.end(first, 9)
        self.assertIn("already merged", self.end(second)[0])

    # @mara verifies REQ-MERGE-FAILURE
    # @mara verifies REQ-MERGE-PUBLISH
    def test_a_removed_function_and_its_new_caller_do_not_meet(self):
        git("switch", "-q", "main", cwd=self.repo)
        (self.repo / "library").write_text("greet() { echo hello; }\n")
        self.first = commit("feat: library", cwd=self.repo)
        git("push", "-q", "origin", "main", cwd=self.repo)
        self.check_with("[ ! -e caller ] || { . ./library; . ./caller; } >/dev/null\n")
        removes = self.worker("removes", "library", "# empty\n")
        calls = self.worker("calls", "caller", "greet || exit 1\n")
        third = self.worker("third")
        results = self.behind_a_lead(removes, calls, third)
        self.assertEqual(self.end(results[0])[0].split()[0], "published")
        self.assertIn("greet", self.end(results[1], 1)[1])
        self.assertEqual(self.end(results[2])[0], self.published(self.tip()))
        self.assertFalse(self.has("caller"))
        self.assertTrue(self.has("third"))
        self.assertEqual(git("show", "main:library", cwd=self.remote), "# empty")
