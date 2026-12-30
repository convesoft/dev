---
title: Upgrade dev from Blood 0.0.25 to 0.0.28
status: in-progress
type: task
priority: high
created_at: 2026-12-30T22:21:24Z
---

Goal: Upgrade `dev` (packages `dev`, `npm`, and `cargo`) from Blood 0.0.25 to official upstream release 0.0.28 while preserving all existing functionality, public interfaces, scheduling behavior, resource management guarantees, the installed `dev` binary, and the machine default Blood toolchain.

- [x] Install Blood 0.0.28 alongside 0.0.25 without changing the machine default
- [x] Review upstream release notes, UPGRADE.md, and api-diff for 0.0.26, 0.0.27, and 0.0.28
- [x] Update `workspace.blood`, `package.lock`, CI compiler pins and SHA-256 checksums, and docs (`AGENTS.md`, `README.md`)
- [x] Check Mara Blood grammar and `blood test --json` report compatibility with Mara
- [x] Migrate `dev`, `npm`, and `cargo` packages and audit for silent semantic, ownership, and FFI changes
- [x] Verify compiler 0.0.28 is actually used across checks, tests, and builds
- [x] Pass `dev checks` and `--release` `DEV=... dev test` locally (`dev build` musl static binaries verified in CI)
- [x] Run Mara verification comparison (`verification-changes`, `test-changes`) against merge base
- [ ] Complete independent review and resolve any findings
- [ ] Open PR, verify CI on both linux-x86_64 and linux-arm64 (static binaries), and merge
