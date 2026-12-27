---
title: Replace --affected with a variant
status: draft
type: task
discovered_from: dev-5e2vdh
created_at: 2026-12-27T17:09:58Z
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

- [ ] No repository of the operator uses it any more. `dev.toml` of mara has the only `affected` key, and the instructions of another repository call `--affected`. Each needs a plan that the operator agrees to and a thread there
- [ ] `dev` drops both keys and flags. A `dev.toml` with `affected` gets an error that shows the variant to write instead
- [ ] `dev release` keeps its checks for uncommitted changes and for the remote, which are in `dev/affected.blood`. Move them to a file with a fitting name
- [ ] The requirements REQ-AFFECTED-COMMAND and REQ-AFFECTED-REPOSITORY are retired. REQ-AFFECTED-CHANGES and REQ-AFFECTED-BASE say how `--changed` finds the changed files in version 0.5 (dev-bx7y99). If 0.5 is built first, they stay for `--changed`. Otherwise they become drafts, and their code goes away until then. REQ-AFFECTED-PROJECTS stays a draft. A decision says why
- [ ] The table of old names in `docs/variants.mara.md`, the README, the help and `AGENTS.md` show the variant
- [ ] It is a breaking change, so the release raises the middle number, and its notes say what to write instead

`dev/publish.blood` uses the shared checks, so this gets `thermo-nuclear-review`.

Wait for the word of the operator.
