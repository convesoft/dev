---
title: Describe Blood builds, checks, and tests with dev-blood
status: done
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-jkfgaf
created_at: 2027-01-01T20:45:37Z
closed_at: 2027-01-02T10:55:17Z
---

Support `extension = "blood"` for build, check, and test. Describe package sources, workspace and package manifests, lockfile, resolved compiler and toolchain, flags, target, `BLOOD_CPU`, and requested outputs. Decline reuse when the description is incomplete.

Propose REQ-BLOOD-TASK and REQ-BLOOD-INPUTS under REQ-EXTENSION-TASK. Keep the pinned compiler.

- [x] Wait for dev-jkfgaf. Work in the new `blood/` extension, `workspace.blood`, `package.lock`, and extension fixtures.
- [x] Make `dev build`, `dev check`, and `dev test` use the new extension when the task declares `extension = "blood"`.
- [x] **Unit.** Add `test_blood_extension` cases for flags, target and CPU changes, source additions, shared dependencies, and unsupported invocations. Include a focused test and a full test.
- [x] **Live.** Run `dev test test_blood_extension` with the built extension. Compare a direct Blood run with the extension. `dev exec blood map --deps` shows npm and cargo use dev. Check the reported inputs against real rebuilds.
- [x] **Work count.** Compare with direct Blood invocations. Describing a build starts zero compilations. A cold execution invokes the requested compiler action once.

## Summary of changes

Implemented REQ-BLOOD-TASK and REQ-BLOOD-INPUTS for build, check and test on Blood 0.0.28. The sibling helper reads metadata only. Incomplete descriptions leave the original command runnable. No distribution or release changes.

At efb3b5f, PATH="/usr/bin:$PATH" dev checks passed all 770 tests. The six test_blood_extension cases compare real output and exit status, count zero actions during description and one per cold execution, and exercise target, CPU, focused and full runs. Both Mara comparisons to 948244a completed with 15 new passing cases.

dev exec blood map --deps --json confirmed edges from npm and cargo to dev. A dependency-only description was too narrow. Adding a broken file in an unrelated member failed a real build. A regression test reproduces this. On this repository the helper returned blood, cargo, dev and npm for all three commands and only dist/dev-npm for the requested npm.main output. For dev-rf9n9q, require a separate workspace validation before narrowing executable inputs.

Review reproduced three incomplete descriptions on a87c29c. All three new CLI cases failed there. At d6eba45, dev checks passed 775 tests and both Mara comparisons to 948244a completed. Build, check and test now require the lock entries of test dependencies. Missing compilers, custom standard libraries and symlinked outputs cause a decline. A build through a symlink still succeeds with no invalid-description warning.

At b0e138c a reviewer produced different binaries via native settings and a failed build via an unlisted local standard library. The new regression failed there. At c201cee, BLOOD_VERSION=0.0.28 BLOOD_SHA256=fixture dev checks passed 776 tests with both Mara comparisons complete. The helper names BLOOD_KEEP_SYMS and declines unsupported BLOOD_* settings, including profile inputs and native target overrides. A local std/package.blood also prevents reuse.
