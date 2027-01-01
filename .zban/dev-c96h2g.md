---
title: Verify and publish the exact merge candidate against its expected base
status: todo
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-rqc53s
  - dev-71z2kc
created_at: 2027-01-01T20:45:37Z
---

Add built-in `dev merge` for a clean, reviewed commit and `dev merge --plan` for preview. Verify the combined candidate with the standard task set. Require a fast-forward from the exact fetched base. Refuse an absent or empty plan. Keep the pilot on disposable remotes. Explain migration for a task already named `merge`.

Propose REQ-MERGE-PLAN and REQ-MERGE-PUBLISH. Reconcile REQ-RESERVED-NAMES and ADR-ONE-PLANNER.

- [ ] Wait for dev-rqc53s, dev-71z2kc. Work in `dev/call.blood`, `dev/main.blood`, `dev/help.blood`, new `dev/merge*.blood`.
- [ ] Report the published commit only after confirmation. A verified commit that lost the race must never overwrite the new tip.
- [ ] **Unit.** Add `test_merge_publish` cases for dirty worktrees, stale bases, failed checks, permission errors, and a lost push reply. A fetch must confirm success. An unverifiable outcome stays unknown.
- [ ] **Live.** Run `dev test test_merge_publish`. Move a bare remote during verification. Rebuild and recheck on its new tip. Compare the tested ID with the remote ID and retry the same submission. Never rewrite history.
- [ ] **Work count.** Count candidate checks and updates. A normal submission uses one verification and one update. Preview and a confirmed retry make zero updates. A rejected candidate never becomes the tip.
