---
title: Read npm packages from the projects of a monorepo
status: done
type: feature
parent: dev-bx7y99
blocked_by:
  - dev-a5z5we
created_at: 2026-12-27T19:08:39Z
closed_at: 2026-12-28T01:37:55Z
---

Goal: in a monorepo, `dev npm` never leaves out a package without a word, and a project declares its own packages.

Items: REQ-NPM-PROJECTS, REQ-PROJECT-NEEDS. The operator decided on 2026-12-27 that 0.5 is not ready without this.

`dev-npm` takes the nearest `dev.toml` now and merges nothing. With projects, `dev npm pack` at the root would leave out what a project declares, and in the folder of a project it would miss `client` and `workflow` of the root.

```toml
# dev.toml at the root: how the repository publishes
[extension.npm]
client = "pnpm"
workflow = "release.yml"
environment = "release"
```

```toml
# packages/mara-npm/dev.toml: what this project publishes
[task.programs]
needs = [{ root = true, task = "build" }]
run = "scripts/copy-programs.sh"

[[extension.npm.package]]
name = "@convesoft/mara"
from = "."
program = "dist/{platform}/mara"
platforms = ["linux-x64-gnu", "linux-arm64-gnu"]
```

The paths of a package stay inside the folder of its `dev.toml`. If a program is built elsewhere, as in mara, a task of the project copies it in first. This was the idea of the operator.

- [x] The settings `client`, `workflow`, `environment` and `license` belong to the root. In a project they are an error that says so
- [x] At the root, `init`, `pack` and `verify` cover the packages of the root and of all projects, and in the folder of a project only those of that project
- [x] The same package name in two files is an error that names both
- [x] A project without a `LICENSE` file of its own gets those of the root, and says so if there is none at all
- [x] `publish` does not change, because it uploads the tarballs in a folder
- [x] `dev-npm` finds projects with the code of `dev`, so `exclude` counts here too
- [x] Moved to `dev-z44d4r`: `root = true` in place of `project` in `needs`, and `--root` beside `--project`, so that a task of a project can need one of the root. The operator chose this on 2026-12-27. Rejected: `"."` reads as the current folder and means that in `from`, and `"/"` and `"//"` read much the same. `"root"` or the name of the repository as a project can be the name of a folder. `workspace` means all packages in Cargo and npm
- [x] Other extensions: say in the documentation that `dev` hands them no settings of the projects, and that each reads what it needs

`dev npm pack` runs no tasks. A repository that copies programs declares a task which needs the copying and then calls `dev npm pack`.

This touches what a release publishes, so it gets `thermo-nuclear-review`.

## Summary of Changes

Implemented monorepo project support in `dev-npm` on top of `dev.projects.discover` and `dev.config.extension_in`:

- Added `Repository`, `ProjectPackages`, `Scope`, `repository_from`, `repository_of`, `Repository.select`, `Repository.active`, `settings_of`, and `client_settings_of` in `npm/settings.blood`.
- Enforced root-only keys (`client`, `workflow`, `environment`, `license`) in project `dev.toml` files and cross-file duplicate package name detection (including platform packages) naming both files.
- Updated `npm/pack.blood` so each declared package resolves `program`, `files`, `platform_files`, `from`, and `README.md` relative to its own `dev.toml` folder, inherits root `LICENSE*` files when the project has none (failing with both directories if neither has one), and resolves pnpm `workspace:*` dependencies against all packages declared across the repository.
- Ignored leftover `.dev-npm.blood-tmp-*` scratch folders in project discovery, loaded settings before `dev.process.watch()` so signals terminate discovery promptly, and kept single-root `dev.toml` repos (plus `publish`, named `check`, and named `verify`) working without a `git` executable on `PATH`.
- Accepted `REQ-NPM-PROJECTS` in `docs/npm.mara.md`, documented extension project-reading responsibility in `docs/adapters.mara.md`, and documented monorepo usage in `npm/package/README.md`.
- Note: `root = true` in `needs` and `--root` moved to `dev-z44d4r`.

Touched Mara IDs: REQ-NPM-PROJECTS, REQ-NPM-PACK, REQ-NPM-PACK-CHECKS, REQ-NPM-SETTINGS, REQ-NPM-CLIENT, REQ-NPM-INIT, REQ-NPM-PUBLISH, REQ-EXTENSION-SETTINGS, REQ-PROJECT-FOUND.

Proof:
- `dev checks` (with real native pnpm 12.31.0): `dev check` (ok, 0 lint findings), `dev check --variant assumptions` (0 errors, 0 warnings), `dev test` (451 Python tests passed, 637 total tests in source, 0 not run, 0 without a pass).
- `dev test test_npm_projects` after final code commit `e378def`: 10 passed, 0 failed, 0 skipped.
- Single-`dev.toml` parity check: `dev npm pack` of this repository before (`00ba98a`) and after produced byte-for-byte identical tarballs across all 9 packages.
- Mara `verification-changes` and `test-changes` against `71ebde0`: `complete`, 0 test losses; `mara query gate tests-passed --id REQ-NPM-PROJECTS`: passed.
- Independent `thermo-nuclear-review` (Codex `gpt-6.3-astra`, high) across `10c4a9e`, `64ccbb3`, `919c17d`, and `e378def`: all Critical/High/Medium findings fixed and verified; 1 Low finding (`SIGQUIT` during discovery leaving Git running in `std.sys.run_bytes_batch`) filed as `dev-5m92yh`.
