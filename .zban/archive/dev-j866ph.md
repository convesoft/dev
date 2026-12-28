---
title: Publish with tasks and extensions
status: done
type: feature
parent: dev-bx7y99
blocked_by:
  - dev-k3yzw1
created_at: 2026-12-27T19:53:29Z
closed_at: 2026-12-28T04:08:00Z
---

Goal: each project declares what it publishes, and one `dev release publish` publishes all of it.

Items: REQ-NPM-VERSION, REQ-EXTENSION-TASK, ADR-EXTENSION-TASK, REQ-RELEASE-VERSION, REQ-RELEASE-PUBLISH-TASKS, ADR-RELEASE-TASKS. The operator agreed to this form on 2026-12-27.

```toml
# dev.toml at the root
[release]
tag = "v{version}"
version = { extension = "cargo" }
publish = { task = "publish" }
```

```toml
# packages/mara-npm/dev.toml
[task.pack]
extension = "npm"

[task.publish]
extension = "npm"
needs = ["pack"]
```

```toml
# crates/dev.toml
[task.publish]
extension = "cargo"
```

- [x] `extension = "npm"` in a task, in place of `run`
- [x] `version` in `[release]`, from an extension or from one line of a file. `read_version` and `set_version` stay for special cases
- [x] `publish = { task = "publish" }` in `[release]` names the task. `dev release publish` runs it in the root and in every project that has it, and what it needs before the tag
- [x] A project takes `publish` from the root, or names another task in its own `[release]`, as REQ-RELEASE-DEFAULTS says. A `tag` in a project stays an error until dev-ttdw0d
- [x] `dev release plan` and `--dry-run` show these tasks in their order, and which of them run before the tag
- [x] `version` accepts a list of files
- [x] `dev npm version` reads and writes `package.json`, for `version = { extension = "npm" }`. No repository of the operator has its version there yet, so a test repository is enough
- [x] `dev release publish --dry-run` calls each `publish` task of an extension with `--dry-run`, so that a missing package, a wrong file or a client that is too old shows before the tag. The operator suggested this on 2026-12-27. Decide what it does if the packed files are not there yet: say that they were not checked, and never count that as a pass
- [x] Each extension with `publish` accepts `--dry-run` and changes nothing with it
- [x] `dev npm publish` takes the version from `DEV_VERSION`, and finds the packed files without a folder in the call
- [x] A command in `publish` of `[release]` works as before, so `dev` and zban change nothing
- [x] ADR-EXTENSION, REQ-EXTENSION-SETTINGS, REQ-RELEASE-SECTION, REQ-RELEASE-PUBLISH and REQ-RELEASE-ARGUMENTS change with the code

To settle when it is built:

- [x] Files in `assets` can come from a task that runs before the tag. So their check moves after these tasks, and a dry run can only name the missing ones
- [x] Arguments after `--` when several projects have the named task: refuse them, as REQ-PROJECT-ARGUMENTS does
- [x] Try the list of files with a two-file Blood test repository (without modifying zban)

A folder that publishes to two registries lists two commands in `run`, or becomes two projects.

This publishes releases, so it gets `thermo-nuclear-review`.

## Summary of Changes

Shipped across four reviewed and merged PRs on `main`:

1. **PR #91 (`13c8b87`):** `version` in `[release]` (`{ extension = "NAME" }`, `{ file = "...", line = "..." }`, or a list) with atomic staging, concurrent-edit-safe rollback and signal handling, plus `dev-npm version [VERSION]` lossless JSON span editing (`package.json`, `package-lock.json`, `npm-shrinkwrap.json`).
2. **PR #94 (`fa6dec0`):** `extension = "NAME"` in tasks and variants, preflight executable checks (127 missing, 126 non-executable) before any step starts, and `dev doctor` coverage matching the nested queue slot rule.
3. **PR #96 (`14b2c64`):** `dev-npm pack [VERSION [DIRECTORY]]` and `dev-npm publish [VERSION [DIRECTORY]] [--dry-run]` defaulting `VERSION` from `DEV_VERSION` and `DIRECTORY` to `dist/npm`, checking the client and failing with "were not checked" when tarballs are absent in `--dry-run`, plus `DEV_PROJECT` scoping on extension tasks so root tasks cover only root packages while direct CLI keeps repository-wide scope.
4. **PR #98 (`6c585bb`):** `publish = { task = "NAME" }` in root and project `[release]`, direct-call refusal, two-phase pre-tag/post-tag planning via `dev.plan.plan_targets`, `assets` check deferred after pre-tag tasks (with non-colliding dry-run placeholders), sparse-checkout refusal in plan and publish, parallel post-tag execution via `dev.parallel.run_report` preserving failing exit status and letting sibling projects finish, post-queue checkout verification, extension `--dry-run` execution during `dev release publish --dry-run`, and end-to-end tests with real `dev-npm` and `dev-cargo`.

### Key Decisions & Ruled-out Approaches
- **Extension task scope:** `dev` sets `DEV_PROJECT` (`""` at root, project name in a project) on `extension = "NAME"` tasks only, avoiding double-packing/publishing at the root without breaking direct `dev npm` CLI calls or root `run` scripts.
- **Dry-run without tarballs:** `dev-npm publish --dry-run` checks npm/pnpm first, then fails explicitly saying tarballs were not checked (never passing silently).
- **Forwarded dry-run/help/version flags:** Refused on extension publish tasks so `dev release publish -- --dry-run` cannot create a permanently finished GitHub release without publishing packages.
- **Remote tag re-check during queue/dependency waits:** Ruled non-blocking by second opinion (`claude-fable-5-2`) under `REQ-RELEASE-TAG-COMMIT` / `REQ-RELEASE-MERGED` and tracked as `dev-6a4brw`.

### Mara & Follow-ups
- Accepted: `REQ-NPM-VERSION`, `REQ-EXTENSION-TASK`, `ADR-EXTENSION-TASK`, `REQ-RELEASE-VERSION`, `REQ-RELEASE-PUBLISH-TASKS`, `ADR-RELEASE-TASKS`.
- Updated: `ADR-EXTENSION`, `REQ-EXTENSION-SETTINGS`, `REQ-DOCTOR`, `REQ-RELEASE-SECTION`, `REQ-RELEASE-PUBLISH`, `REQ-RELEASE-ARGUMENTS`, `REQ-RELEASE-PUBLISH-DRY-RUN`, `REQ-NPM-PACK`, `REQ-NPM-PUBLISH`, `REQ-NPM-PROJECTS`.
- Follow-ups filed: `dev-6ss547`, `dev-s9663g`, `dev-q2988g`, `dev-6a4brw`, `dev-dr7hmf`.

### Proof
- `dev checks` (with native pnpm 12.31.0): PASS — 496 program tests passed, 0 failed, 0 skipped; 696 source tests run, 0 without a pass; `dev check` 0 lint findings; `dev check --variant assumptions` 0 errors, 0 warnings.
- Mara `verification-changes` / `test-changes` against base on every PR: `complete`, 0 lost tests.
- GitHub Actions CI (`x86_64` and `arm64`): PASS on PR #91, PR #94, PR #96, PR #98.
- Independent `thermo-nuclear-review` (Codex `gpt-6.3-astra`, high) on every PR head: PR #91 (0 Blocking/High/Medium, 3 Low tracked), PR #94 (0 Blocking/High/Medium, 1 Low tracked), PR #96 (**CLEAN**), PR #98 (**CLEAN**).
