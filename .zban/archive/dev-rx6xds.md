---
title: Support separate releases in Cargo workspaces and root settings in monorepos
status: done
type: bug
created_at: 2026-12-28T05:55:04Z
closed_at: 2026-12-28T06:03:22Z
---

Fixes two monorepo release gaps found in the 0.5.0-rc.1 integration review (thread `f50d33ed-277c-4ecf-8f7a-7874f3cab070`):

1. **Cargo workspace member with its own release**: `dev-cargo version` (read and write) and `dev-cargo publish` must leave out workspace members belonging to another release (a member belongs to the project with the nearest `dev.toml` above it, and is another release if its `[release]` sets a `tag` differing from the one applying to the current folder, resolved via `dev.projects` and `dev.release_groups`). Writing a member's version updates `Cargo.lock` at the workspace root and updates path+version dependency requirements in crates of another release only when Cargo could not otherwise resolve the workspace.
2. **`dev cargo init` in a monorepo**: `[extension.cargo]` (`workflow`, `environment`) belongs only in the root `dev.toml` (matching `dev-npm`) and applies to project folders as well. At the repository root without a `Cargo.toml`, `dev cargo init` names the project folders that contain a `Cargo.toml`.



## Summary of Changes

- `cargo/client.blood`: Added `NoCargoTokenEnv` effect layer and `filtered_env_entries` so calling `dev.projects` never leaks `CARGO_REGISTRY_TOKEN` or `CARGO_REGISTRIES_*_TOKEN` to `git`.
- `cargo/settings.blood`: Switched `[extension.cargo]` discovery to `dev.projects.discover`, enforcing that `workflow` and `environment` belong only in the root `dev.toml` and apply to project folders as well (matching `dev-npm`), and collecting project folders containing a `Cargo.toml`.
- `cargo/init.blood`: At the repository root without a `Cargo.toml`, fails cleanly naming the project folders that contain a `Cargo.toml`.
- `cargo/manifest.blood`, `cargo/version.blood`, `cargo/publish.blood`: Added `discover_for_release` using `dev.projects.load` and `dev.release_groups.resolve` so `version` (read/write) and `publish` leave out workspace members belonging to another release, refuse an excluded member inheriting `version.workspace = true`, and update path-and-version dependency requirements in manifests of another release only when Cargo could not otherwise resolve the workspace.
- `docs/cargo.mara.md`, `cargo/package/README.md`: Documented both behaviors and updated `REQ-CARGO-SETTINGS`, `REQ-CARGO-VERSION`, `REQ-CARGO-PUBLISH`, `REQ-CARGO-INIT`.

Tried & ruled out:
- Running multi-project `dev cargo init` from a root without `Cargo.toml`: adds duplicate-crate and partial-state complexity across separate workspaces; naming the project folders with a `Cargo.toml` is smaller and clearer.
- Re-parsing `[release]` in `dev-cargo`: reused `dev.projects` and `dev.release_groups` directly.

Proof:
- `blood test cargo/`: 18 passed, 0 failed.
- `dev check --variant assumptions`: 0 errors, 0 warnings (`zban check` clean).
- `dev check`: `ok: check`, `ok: 0 lint findings`.
- `dev build && DEV="$PWD/dist/dev" dev test test_cargo_init test_cargo_publish test_cargo_version test_release_publish_tasks`: 24 passed, 0 failed, 0 skipped.
- Mara `verification-changes` and `test-changes` against `origin/main`: `complete`, 0 losses.
