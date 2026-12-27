---
title: Show env and cwd of a task in dev list
status: done
type: feature
priority: high
parent: dev-1e4ee0
discovered_from: dev-v2fggm
created_at: 2026-12-27T01:41:50Z
closed_at: 2026-12-27T07:52:53Z
---

Goal: someone who reads `dev list` or its JSON sees everything that decides what a task runs.

Today neither shows `env` or `cwd`. In Mara three tasks set `NX_DAEMON` and `NX_USE_LOCAL`, and nothing in the list says so. REQ-LIST names only commands, needs and weight, so change it first.

## Tasks

- [x] Show `env` and `cwd` in the text and in the JSON
- [x] Print `{args}` without quotes in the text. Today it is `'{args}'`
- [x] Decide on a key `description` for a task, for notes that now stand in the table of `AGENTS.md`

## Decided

- No key `description`. No repository has asked for it, and `AGENTS.md` keeps what `dev` cannot know.
- `env` holds what the command gets from `dev.toml`, with the variant combined. In JSON it is an object of names and values. `cwd` is the value from the file, and null without one.
- The note about `long_running` is not needed, because version 0.2 builds it.

## Summary of Changes

- `dev list`, its JSON and the help of a task show `env` and `cwd`, with a variant combined with its task. The text quotes values like a shell command. `{args}` has no quotes, but a word such as `{args}x` keeps them.
- Without commands (a group, or a task that runs only as a variant) there is no `env` and no `cwd`, as with `weight`: no command gets them. The variants show the values that they inherit.
- REQ-LIST states this.

Proof: `scripts/test.sh`, `scripts/check.sh` and `scripts/check-assumptions.sh` pass. With the old `dev/list.blood`, `test_list_holds_every_task_and_variant` and `test_list_shows_the_variables_and_the_directory_of_each_command` fail.

## Fix after the review

The list showed a declared `PWD`, which `dev` always replaces. `dev.toml` now refuses it.
