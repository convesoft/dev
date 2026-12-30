---
title: Upgrade dev from Blood 0.0.25 to 0.0.28
status: done
type: task
priority: high
created_at: 2026-12-30T22:21:24Z
closed_at: 2026-12-30T22:38:45Z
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
- [x] Complete independent review and resolve any findings
- [x] Open PR, verify CI on both linux-x86_64 and linux-arm64 (static binaries), and merge

## Summary of Changes

Upgraded `dev`, `npm`, and `cargo` from Blood 0.0.25 to the official upstream release 0.0.28 (`c3b7430d145ebedb7248e0b92a86780d14c8c211`):

- Installed Blood `0.0.28` alongside `0.0.25` in `~/.blood/toolchains/v0.0.28` while keeping `~/.blood/default` at `toolchains/v0.0.25` and keeping the installed `dev` 0.5.1 binary unchanged (`sha256: 1c2c2aa8a040039430f036be84c40919e7b1acee8b1d4990ee3e8e454d0d5543`).
- Updated `workspace.blood` (`toolchain: "0.0.28"`), `package.lock` (`semver` and `toml` at `refs/tags/v0.0.28`), `.github/workflows/ci.yml` (`BLOOD_VERSION: 0.0.28` and official SHA-256 checksums for `linux-x86_64` and `linux-arm64`), `AGENTS.md`, and `README.md`.
- Added root `package.blood` (`name: "dev"`, `entry: "dev.main"`) so `dev.main` remains an authorized program root under Blood 0.0.26+ (`#8271`) while `npm` and `cargo` continue to list `dev` in `deps`.
- Updated `scripts/build.sh` to resolve Blood third-party license files (`LICENSE`, `THIRD-PARTY-NOTICES.md`, `UNICODE-LICENSE.txt`) from the dispatched `blood --version` toolchain when `workspace.blood` pins a version other than the machine default, with fallback to the resolved `blood` directory (for CI flat installs).
- Verified Mara Blood grammar (`mara code update blood`: up to date at `0.0.24`) and Mara JSON report parsing (`mara results read --reporter blood`: all 213 Blood test cases parsed).
- Audited 0.0.26–0.0.28 breaking and silent-semantic changes (`#7118` pattern bindings, FFI/ownership/concurrency rules, `std.cli.report`, and upstream `pkg/semver` and `pkg/toml` diffs between `v0.0.25` and `v0.0.28`): 0 code changes needed across `dev/`, `npm/`, and `cargo/`.
- Filed follow-up `dev-bac6cz` for minimal-`PATH` tests in `dev/tests/test_npm_projects.py` when `npm` on `PATH` is mise's `#!/usr/bin/env bash` wrapper.

Mara items touched/grounded: ADR-BLOOD-BINARY, RISK-BLOOD-CHANGES.

### Tried and ruled out

- Splitting `dev` into a separate library package and CLI binary package to satisfy Blood 0.0.26 `#8271`: ruled out in favor of Blood's canonical root `package.blood` (`entry: "dev.main"`), which preserves all package paths, `dev.*` symbols, build commands, and `@mara` links with zero churn.
- Local `dev build` (`x86_64-unknown-linux-musl`): ruled out on the Arch Linux host because `musl` and Debian/Ubuntu's `/usr/share/doc/musl-dev/copyright` are not installed; verified `--release` binaries locally and static musl binaries on both `ubuntu-24.04` and `ubuntu-24.04-arm` in CI.

### Verification

- `blood --version` in repo: `blood 0.0.28 (#de7e0ab5, store vintage #b6a0044a)`; in `$HOME`: `blood 0.0.25 (store vintage #e480e909)`.
- Local `dev checks` (Node 26 `npm-cli.js` ahead of mise bash wrapper): passed (`ok: check`, `ok: 0 lint findings`, `514 passed, 0 failed, 0 skipped`, `727 tests in the source, 0 not run, 0 without a pass`, `zban check` and `mara project validate` clean).
- Local `--release` builds (`dev.main`, `npm.main`, `cargo.main`) + `DEV=$SCRATCH/dev dev test`: `514 passed, 0 failed, 0 skipped`, `727 tests in the source, 0 not run, 0 without a pass`.
- Mara revision comparison against `72227ddbf6690f6126621b036c9a5bf4c7750c13`: `verification-changes` `complete` (0 losses), `test-changes` `complete` (727 -> 727).
- Independent `thermo-nuclear-review` (`gpt-6.3-astra`, `high`) on pushed head `b1d5745`: 0 High, 0 Medium, 1 Low note (upstream Blood dispatcher reads `$HOME/.blood` rather than a custom `BLOOD_HOME`; `AGENTS.md` and `README.md` already document `~/.blood/bin` or `PATH`).
- CI run `52853647829` on PR #122 (`b1d5745`): `Test (linux-x86_64)` passed (`dev-linux-x86_64` artifact `18282888195`, 3,169,937 bytes), `Test (linux-arm64)` passed (`dev-linux-arm64` artifact `18283057883`, 3,087,021 bytes), `ci` passed.
