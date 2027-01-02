---
title: Verify and publish the exact merge candidate against its expected base
status: done
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-rqc53s
  - dev-71z2kc
created_at: 2027-01-01T20:45:37Z
closed_at: 2027-01-02T15:41:11Z
---

Add built-in `dev merge` for a clean, reviewed commit and `dev merge --plan` for preview. Verify the combined candidate with the standard task set. Require a fast-forward from the exact fetched base. Refuse an absent or empty plan. Keep the pilot on disposable remotes. Explain migration for a task already named `merge`.

Propose REQ-MERGE-PLAN and REQ-MERGE-PUBLISH. Reconcile REQ-RESERVED-NAMES and ADR-ONE-PLANNER.

- [x] Wait for dev-rqc53s, dev-71z2kc. Work in `dev/call.blood`, `dev/main.blood`, `dev/help.blood`, new `dev/merge*.blood`.
- [x] Report the published commit only after confirmation. A verified commit that lost the race must never overwrite the new tip.
- [x] **Unit.** Add `test_merge_publish` cases for dirty worktrees, stale bases, failed checks, permission errors, and a lost push reply. A fetch must confirm success. An unverifiable outcome stays unknown.
- [x] **Live.** Run `dev test test_merge_publish`. Move a bare remote during verification. Rebuild and recheck on its new tip. Compare the tested ID with the remote ID and retry the same submission. Never rewrite history.
- [x] **Work count.** Count candidate checks and updates. A normal submission uses one verification and one update. Preview and a confirmed retry make zero updates. A rejected candidate never becomes the tip.

## Summary of changes

Added `dev merge` and `dev merge --plan` with REQ-MERGE-OPT-IN, REQ-MERGE-PLAN, REQ-MERGE-PUBLISH and ADR-MERGE-DIRECT in docs/merge.mara.md. REQ-RESERVED-NAMES now covers `merge`, and ADR-ONE-PLANNER names the temporary candidate of the preview.

It works only where the root dev.toml has `[merge] branch`. This repository has none, so the pilot stays on disposable remotes. It runs `dev setup`, `dev verify` and `dev cleanup` of the same program in the candidate, so the plan, the cache and the queue are those of the usual commands. The push has a lease on the exact base. Afterwards `dev` asks the remote which commit the branch has, whatever the push said.

`dev checks` passed 885 tests on Linux x86-64, 25 of them in test_merge_publish with a bare remote on disk. Counted there: one check and one update for a submission, none for a preview or a confirmed retry, two checks and one own update after the branch moved once. The tested, published and remote commit IDs were equal. There is no earlier command to compare with.

Ruled out: candidates below `.git`, because many tools skip files there, and a merge wherever `[verify]` exists, because one wrong word would publish. Left for dev-wvcd08: removing the candidate of a killed merge.

The first review found a push that `pushInsteadOf` led to another remote, children of Git that outlived a signal, replaced commits that counted as merged, and a combined dev.toml without `[merge]` that still published. Each has a test now. Accepted: a check that marks a file as `assume-unchanged` hides its change, and a read-only folder that a check makes can keep the candidate on disk, which `dev` reports.

A signal test hung on ARM64 in CI. The state of the processes there showed that `dev` had passed the signal on everywhere, and that the shell of the test caught it just before it started `sleep`. With `exec sleep`, the same load on that runner went from 23 failures in 983 runs to none in 978.
