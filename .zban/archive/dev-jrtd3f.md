---
title: Run only what a change affects
status: done
type: feature
priority: high
parent: dev-1e4ee0
blocked_by:
  - dev-2xwfhp
created_at: 2026-12-27T07:50:37Z
closed_at: 2026-12-27T08:12:12Z
---

Goal: `dev test --affected` runs the command that a repository declares for its changes, and nothing without a change.

Items: REQ-AFFECTED-CHANGES, REQ-AFFECTED-BASE, REQ-AFFECTED-COMMAND, REQ-AFFECTED-REPOSITORY.

## Decided

- `--base <revision>` also means the merge base with `HEAD`, so it works for a branch in a stack.
- Without a default branch, `dev` does not guess `main`. It says to run `git remote set-head origin --auto` or to pass `--base`.

## Tasks

- [x] Accept the key `affected` and show it in `dev list`
- [x] Find the base and the changes with `git`, without the variables of a surrounding Git hook
- [x] Combine it with `--plan`, `needs`, variants and arguments

## Summary of Changes

- `affected` is a key of a task and a variant, checked with the file, and shown by `dev list` in text and JSON.
- `--affected` and `--base <revision>` work for a run and for `--plan`. `dev/affected.blood` asks Git for the base commit and for changes. The one planner puts the ID in place of `{base}`.
- The four requirements are accepted.

Proof: `scripts/check.sh` and `scripts/check-assumptions.sh` pass. `berth -- scripts/test.sh` passes: 167 tests in the source, 0 without a pass, 22 of them in `dev/tests/test_affected.py`. With one protection removed at a time (submodule options, `diff.autoRefreshIndex`, untracked files in submodules, `--end-of-options`, SIGCHLD, the hook variables, the top directory, the merge base, the variant rule), at least one of those tests fails.

Decided:

- A shallow clone is always refused, because a cut history can show an older merge base.
- `{base}` in `args` or in arguments of the caller stays as it is. Only the words of `affected` get the ID.
- The last `--base` counts.

Tried and ruled out: `git diff-index` reports files whose time changed but not their content, so `git diff` decides. It can refresh the times in the index, also with `--no-optional-locks` and `--plan`.
