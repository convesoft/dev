---
title: Pass the base commit of --changed to commands in DEV_BASE
status: done
type: feature
related:
  - dev-sxh41p
  - dev-yw30x7
created_at: 2026-12-28T08:25:21Z
closed_at: 2026-12-28T08:58:37Z
---

Goal: a test tool that selects affected tests can compare with the same commit as `dev --changed`.

`--changed` finds a base commit, chooses the projects with it and then drops it. A command cannot read it. In a branch built on another branch, `dev test --changed --base PARENT --variant affected` compares with the parent, but a tool with a fixed `--base=origin/main` compares with `main` and runs more tests than needed.

The operator agreed to this on 2026-12-28.

## Behavior

- With `--changed`, every command of the call gets `DEV_BASE`, the full ID of the commit that `dev` compared with. That is the merge base, also with `--base REVISION`.
- Without `--changed`, `DEV_BASE` is empty, so that a call inside another call of `dev` never sees an old value.
- `dev` starts no shell, so `$DEV_BASE` in `run` stays text. A script maps the variable to the option of its tool. With a package script:

  ```json
  "test:affected": "nx affected -t test --base=${DEV_BASE:-origin/main}"
  ```

## Tasks

- [x] Lock the requirement in `docs/projects.mara.md` or `docs/configuration.mara.md` before the code, beside those for `--changed` and the other variables of `dev`
- [x] Set the variable for each step, also for those that another step needs
- [x] Decide what a `DEV_BASE` declared in `env` means. Follow what `dev` does for `DEV_PROJECT`, `DEV_VERSION` and `DEV_MAIN_CHECKOUT`
- [x] Test it with `--changed`, with `--base`, without `--changed`, and in a call inside another call
- [x] Show the package script above in the documentation, and name the variable in the help of `dev`

## Not part of this

- A placeholder `{base}` in `run`. It has no value without `--changed`, so it needs a rule of its own. dev-yw30x7 removed the old one together with `--affected`. Look at it again if several projects need a script only for this.
- Changes in mara or other repositories, and a release.

## Summary of Changes

Every command of a task gets DEV_BASE: the merge base that --changed compared with, or an empty value. Declaring it in an env is an error, as for DEV_MAIN_CHECKOUT, because dev always sets it. The text of --plan leaves out the empty value, the JSON has it. Items: REQ-BASE-VARIABLE, ADR-BASE-VARIABLE.

Proof: test_commands_get_the_base_commit covers --changed, --base, a needed task, a variant, no --changed and nested calls. dev check and dev check --variant assumptions pass. dev test: 508 of 514 passed under load. Three that hit time limits passed when run again, and the three pnpm tests also fail on the base (dev-302be0). The comparison with the merge base shows no lost check. An independent review of 2689cf5 found no defect.

Ruled out: showing the empty value in the text of each plan, which added a line to every step. Setup, cleanup, dev exec and the commands of [release] keep the environment of the caller, because --changed belongs to tasks.
