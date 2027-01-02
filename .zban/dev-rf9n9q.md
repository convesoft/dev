---
title: Prove that a Blood change rebuilds only the affected programs
status: in-progress
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-dp5cbn
  - dev-7rvfjb
created_at: 2027-01-01T20:45:37Z
---

Pilot separate cache entries for `dev`, `dev-npm`, and `dev-cargo`. Preserve the existing bootstrap when the new extension is unavailable. Keep license collection, target selection, and version checks. Do not schedule simultaneous Blood commands in one checkout.

Propose REQ-BLOOD-REUSE. Check ADR-BUILD-ON-DEMAND and the existing release build contract.

- [ ] Wait for dev-dp5cbn, dev-7rvfjb. Work in `scripts/build.sh`, build fixtures in `dev/tests/`, repository build tasks in `dev.toml`.
- [ ] Give each binary its own result. Leave temporary build files and compiler internals out of the stored outputs.
- [ ] **Unit.** Add `test_blood_reuse` for isolated npm and Cargo edits, shared dev edits, target and toolchain changes, and missing restored binaries. Verify license and notice files separately.
- [ ] **Live.** Run `dev build` in linked disposable worktrees and `DEV=$PWD/dist/dev dev test` on restored binaries. Compare each warm result with a fresh build. Record the platform and execution counts.
- [ ] **Work count.** Count Blood builds against the unsplit script. Expect three cold, zero unchanged, one for an edit confined to npm or cargo, and three for shared code or a compiler change.
