---
title: Describe Blood builds, checks, and tests with dev-blood
status: in-progress
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-jkfgaf
created_at: 2027-01-01T20:45:37Z
---

Support `extension = "blood"` for build, check, and test. Describe package sources, workspace and package manifests, lockfile, resolved compiler and toolchain, flags, target, `BLOOD_CPU`, and requested outputs. Decline reuse when the description is incomplete.

Propose REQ-BLOOD-TASK and REQ-BLOOD-INPUTS under REQ-EXTENSION-TASK. Keep the pinned compiler.

- [ ] Wait for dev-jkfgaf. Work in the new `blood/` extension, `workspace.blood`, `package.lock`, and extension fixtures.
- [ ] Make `dev build`, `dev check`, and `dev test` use the new extension when the task declares `extension = "blood"`.
- [ ] **Unit.** Add `test_blood_extension` cases for flags, target and CPU changes, source additions, shared dependencies, and unsupported invocations. Include a focused test and a full test.
- [ ] **Live.** Run `dev test test_blood_extension` with the built extension. Compare a direct Blood run with the extension. `dev exec blood map --deps` shows npm and cargo use dev. Check the reported inputs against real rebuilds.
- [ ] **Work count.** Compare with direct Blood invocations. Describing a build starts zero compilations. A cold execution invokes the requested compiler action once.
