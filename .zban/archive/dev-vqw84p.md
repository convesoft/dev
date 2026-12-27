---
title: Move dev to Blood 0.0.25
status: done
type: task
parent: dev-kxj5m7
created_at: 2026-12-27T10:35:37Z
closed_at: 2026-12-27T10:35:37Z
---

Goal: `dev` builds with the current Blood release, so that the ARM64 work starts from it.

- [x] Pin the toolchain, the lock file and the CI download, with the checksum that the release publishes
- [x] Update the version in README.md and AGENTS.md
- [x] Look for a new Blood grammar for Mara
- [x] Pass `dev checks`

## Summary of Changes

`workspace.blood`, `package.lock` and CI use Blood 0.0.25. The checksum is the one in SHA256SUMS.txt of the release. The code needed no change, and the grammar for Mara is still 0.0.24, which `mara code update blood` calls up to date.

Proof: `dev checks` passed on x86-64 with 183 tests in the source, 0 without a pass.
