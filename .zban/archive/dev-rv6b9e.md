---
title: Call an extension as a subcommand
status: done
type: feature
parent: dev-kxj5m7
related:
  - dev-z4dwjt
created_at: 2026-12-27T13:12:50Z
closed_at: 2026-12-27T13:15:24Z
---

Goal: `dev npm publish 1.2.3 dist/npm` runs the program `dev-npm` with the words after `npm`, as Git and Cargo do. `dev` still knows nothing about npm.

Items: REQ-EXTENSION, ADR-EXTENSION, REQ-RUN-TASK.

This starts a program, so it needs `thermo-nuclear-review`.

- [x] A name that is no command, reserved name or declared task starts `dev-NAME` from PATH with the same bytes
- [x] It works outside a repository, and starts nothing if `dev.toml` is invalid
- [x] `dev --help` and the README name extensions

## Summary of Changes

- `dev/extension.blood` looks for `dev-NAME` on `PATH` and becomes it with `execv`, before `dev` reads its words or changes signals, environment or directory. So words and variables keep every byte.
- Commands of `dev`, reserved names and declared tasks win. A `dev.toml` that is not valid is reported, and nothing starts.
- The list of reserved names is now the function `is_own_command`, which `dev.toml` and extensions share.
- `dev --help` and the README name extensions. `dev list` and `--json` are unchanged.

Proof: `scripts/test.sh` (241 of the built program, 302 in the source, none without a pass), `scripts/check.sh` and `scripts/check-assumptions.sh` pass. Tests fail without the rule for own commands, the one for tasks, or the one that refuses a slash.

Tried and ruled out:

- `std.sys.exec_replace`: it takes only UTF-8 text.
- `check_name` alone: a task name can contain `/`, and a program name with a slash is a path.
- A search from `.`: `is_program` needs an absolute path, so relative directories on `PATH` were not searched.

The independent review of the pushed commit is still to come.
