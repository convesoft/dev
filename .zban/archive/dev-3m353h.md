---
title: Connect dev-cargo to release version and publish tasks
status: done
type: feature
parent: dev-bx7y99
blocked_by:
  - dev-j866ph
  - dev-ndv86n
discovered_from: dev-ndv86n
created_at: 2026-12-27T22:34:44Z
closed_at: 2026-12-28T04:08:00Z
---

Goal: use `dev-cargo` automatically from `dev.toml` once `dev-j866ph` lands `version = { extension = "cargo" }` and `extension = "cargo"` in tasks.

- [x] Verify `version = { extension = "cargo" }` calls `dev-cargo version` and `dev-cargo version VERSION`
- [x] Verify `[task.publish]` with `extension = "cargo"` calls `dev-cargo publish` (and `--dry-run` during `dev release publish --dry-run`)

## Summary of Changes

Verified `dev-cargo` end-to-end with `[release] version = { extension = "cargo" }` and `[task.publish] extension = "cargo"` in PR #91 (`13c8b87`), PR #94 (`fa6dec0`), and PR #98 (`6c585bb`):

- `dev/tests/test_release_version.py::test_extension_cargo_and_mixed_file_source` verifies `version = { extension = "cargo" }` calling real `dev-cargo version` and `dev-cargo version VERSION` alongside file sources.
- `dev/tests/test_extension_task.py::test_real_dev_npm_and_dev_cargo_work_as_extension_tasks_across_projects` verifies `extension = "cargo"` tasks and `dev doctor`.
- `dev/tests/test_release_publish_tasks.py::test_real_dev_cargo_version_and_publish_task_end_to_end` verifies `dev release plan`, `dev release apply`, `dev release publish --dry-run` (calling `dev-cargo publish --dry-run` with `DEV_VERSION`), and `dev release publish` (calling `dev-cargo publish` with `DEV_VERSION`) alongside an npm project in one release, against a local sparse index and local bare Git repository.

### Proof
- `dev checks`: PASS — 496 program tests passed, 0 failed, 0 skipped; 696 source tests run; `dev check --variant assumptions` 0 errors, 0 warnings.
- PR #98 review (Codex `gpt-6.3-astra`, high): **CLEAN** on `a09eb32`, CI PASS on `x86_64` and `arm64`.
