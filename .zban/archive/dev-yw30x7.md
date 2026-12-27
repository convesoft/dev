---
title: Replace --affected with a variant
status: done
type: task
parent: dev-bx7y99
discovered_from: dev-5e2vdh
created_at: 2026-12-27T17:09:58Z
closed_at: 2026-12-27T22:43:54Z
---

Goal: `dev` has one way to run a task differently, the variant, before 1.0 fixes the format of `dev.toml`.

Found by the operator on 2026-12-27: `affected` is a second command of a task under a fixed name, and that is what a variant is.

```toml
[task.test.variant.affected]
run = "cargo affected run"
```

`dev test --variant affected` then does what `dev test --affected` does now. `affected` is the usual name, but `dev` gives it no meaning.

## What goes away

| Part | Why it is not needed |
| --- | --- |
| The key `affected` and the flag `--affected` | The variant |
| `{base}`, and `--base` for `--affected` | `--base` comes back with `--changed` in version 0.5 (dev-bx7y99). For a variant, Nx finds the merge base itself from `--base=origin/main`, and cargo-affected compares with the commit of its coverage |
| Nothing runs without a change | Little use: nobody tests without a change |
| `dev checks --affected` | A variant of `checks` that names its members |

Skipping projects without a change was the main reason for the flag. It was never built, and it stays an idea for monorepos (dev-bx7y99), if `dev` ever supports them. Then it selects projects and not commands.

## Tasks

- [x] No repository of the operator uses it any more. mara has a variant `affected`, and the instructions of the other repository no longer call the flag
- [x] `dev` drops both keys and flags. A `dev.toml` with `affected` gets an error that shows the variant to write instead
- [x] `dev release` keeps its checks for uncommitted changes and for the remote, which are in `dev/affected.blood`. Move them to a file with a fitting name
- [x] The requirements REQ-AFFECTED-COMMAND and REQ-AFFECTED-REPOSITORY are retired. REQ-AFFECTED-CHANGES and REQ-AFFECTED-BASE say how `--changed` finds the changed files in version 0.5 (dev-bx7y99). They stay for it, and so does their code. REQ-AFFECTED-PROJECTS stays a draft. A decision says why
- [x] The table of old names in `docs/variants.mara.md`, the README, the help and `AGENTS.md` show the variant
- [x] It is a breaking change, so the release raises the middle number, and its notes say what to write instead

`dev/publish.blood` uses the shared checks, so this gets `thermo-nuclear-review`.

The operator put this into version 0.5 on 2026-12-27. Build it together with `--changed`, or just before it.

## Summary of Changes

Dropped the `affected` key in `dev.toml` and the `--affected` and `--base` flags. A `dev.toml` with `affected` now fails with a message showing the variant table and `dev <task> --variant ...` call to write instead. Moved `dev/affected.blood` to `dev/changes.blood` so `dev release` keeps its remote, submodule, and dirty-tree checks while `base` stays ready for `--changed`. Retired REQ-AFFECTED-COMMAND and REQ-AFFECTED-REPOSITORY, added ADR-AFFECTED-VARIANT, and moved REQ-AFFECTED-CHANGES and REQ-AFFECTED-BASE to Draft until `--changed` lands.

Proof:
- `dev check`: ok: check, ok: 0 lint findings, shell/workflow lint clean.
- `dev check --variant assumptions`: zban check, mara schema validate, mara project validate passed with 0 errors, 0 warnings.
- `blood test`: 160 passed, 0 failed, 0 skipped.
- `dev test test_list test_variants test_tasks test_plan test_publish test_release test_extensions`: 120 passed, 0 failed, 0 skipped (3 `test_npm_pack_pnpm.Real.*` failures on this host are pre-existing because `pnpm` is a vite-plus shim needing `/usr/bin`).

Ruled out: keeping `dev.changes.base` as `pub fn` before `--changed` lands triggers Blood's `unwired_export` lint, so `base` and its helpers stay `priv fn` in `dev/changes.blood` with unit tests in `dev/changes_tests.blood` until `--changed` wires them into `dev.main`.
