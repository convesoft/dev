---
title: Name a variant without the flag if a task has only variants
status: done
type: feature
priority: high
parent: dev-1e4ee0
created_at: 2026-12-27T08:57:54Z
closed_at: 2026-12-27T08:58:20Z
---

Goal: `dev verify cli` works like `dev verify --variant cli`.

Items: REQ-VARIANT-WORD.

The operator agreed on 2026-12-27: only for a task without a plain command. For `check` or `test`, the next word is an argument today, so a misspelled variant would run the plain task and pass.

## Tasks

- [x] Read the first word before `--` as the variants of such a task
- [x] Show that form in the help and in error messages
- [x] Use `dev check --variant assumptions` in this repository, as `docs/variants.mara.md` says

## Summary of Changes

`dev verify cli` runs the variant `cli`, and also `dev verify cli,guards`. A word after `--` stays an argument. The suggestion for an unknown flag now puts `--` in front of that flag, so that the variant before it still counts. The version is 0.2.1.

Rejected: the short form for every task, because of the misspelled variant above and because a new variant could change what an existing call does.

Proof: `dev checks` passed with every test in the source, none skipped.
