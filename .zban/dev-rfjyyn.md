---
title: Run standard checks on pull requests and full checks on main
status: todo
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-rf9n9q
  - dev-71z2kc
created_at: 2027-01-01T20:45:38Z
---

Declare the standard and additional checks for this repository. Switch the workflow only when a pinned installation supports the commands and required extensions. Keep the existing bootstrap and branch protections. Use `dev verify` for pull requests and `dev verify --full` for main. Isolate external PR caches. If a release is needed, track it separately with the owner.

Propose REQ-CI-VERIFY. Preserve REQ-RELEASE-TAG-COMMIT and the required CI job.

- [ ] Wait for dev-rf9n9q, dev-71z2kc. Work in `dev.toml`, `.github/tools/`, `.github/workflows/ci.yml`, release workflow fixtures.
- [ ] Preserve assumption checks, release artifacts, and the required CI verdict even when a matrix job is missing.
- [ ] **Unit.** Add `test_ci_verify` for PR, main, and release events. Check required jobs, missing results, and isolation. Release artifacts must come from the exact tested commit on Linux x86-64 and ARM64.
- [ ] **Live.** Run `dev test test_ci_verify`, `dev check`, and both verification plans. Compare with the base workflow. Confirm both platforms build and test the static programs for a full run. Use a disposable workflow trial without publishing a release.
- [ ] **Work count.** Count shared prerequisites across the standard and additional sets. Each runs at most once per platform and invocation. A standard PR run starts zero additional-only tasks.
