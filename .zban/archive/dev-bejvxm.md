---
title: Document cargo as a test prerequisite for dev-cargo tests
status: done
type: task
priority: low
discovered_from: dev-ndv86n
created_at: 2026-12-27T23:10:43Z
closed_at: 2026-12-28T04:15:50Z
---

Goal: list `cargo` alongside the other required tools in `AGENTS.md` and consider `[doctor]` in `dev.toml`, because `dev/tests/test_cargo_*.py` run `cargo`.

Reproduction: run `dev test test_cargo_version` on a machine without `cargo` on `PATH`; `dev doctor` reports no missing program while the Cargo integration tests fail.

## Summary of Changes

AGENTS.md and `[doctor]` in `dev.toml` name `cargo`. Proof: `dev doctor` passes with `cargo` on the PATH.
