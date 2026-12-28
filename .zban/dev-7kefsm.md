---
title: Distinguish npm discovery/config errors from absent package declarations in publish advice
status: todo
type: bug
priority: low
discovered_from: dev-n32hyn
created_at: 2026-12-28T06:28:36Z
---

In `npm/main.blood` (`publish_pack_advice`), any failure from `hint_repository` or `repo.for_env()` (for example duplicate package declarations between root and project `dev.toml` files) maps to `PackAdvice.External`, causing `publish` to print `(no [[extension.npm.package]] is declared in dev.toml for dev-npm pack)`.

## Reproduction

1. Declare the same `[[extension.npm.package]]` name in both the root `dev.toml` and a project's `dev.toml`.
2. Run `dev-npm publish 1.0.0 --dry-run` before packing.
3. The error message says `no [[extension.npm.package]] is declared in dev.toml for dev-npm pack`, even though both files declare it (running `dev-npm pack` reports the duplicate declaration).

## Expected

Distinguish discovery or configuration validation failures from an actually empty `[[extension.npm.package]]` list so the error message does not falsely claim no package is declared.
