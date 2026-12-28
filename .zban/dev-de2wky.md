---
title: Pass the base commit of --changed to commands in DEV_BASE
status: in-progress
type: feature
related:
  - dev-sxh41p
  - dev-yw30x7
created_at: 2026-12-28T08:25:21Z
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

- [ ] Lock the requirement in `docs/projects.mara.md` or `docs/configuration.mara.md` before the code, beside those for `--changed` and the other variables of `dev`
- [ ] Set the variable for each step, also for those that another step needs
- [ ] Decide what a `DEV_BASE` declared in `env` means. Follow what `dev` does for `DEV_PROJECT`, `DEV_VERSION` and `DEV_MAIN_CHECKOUT`
- [ ] Test it with `--changed`, with `--base`, without `--changed`, and in a call inside another call
- [ ] Show the package script above in the documentation, and name the variable in the help of `dev`

## Not part of this

- A placeholder `{base}` in `run`. It has no value without `--changed`, so it needs a rule of its own. dev-yw30x7 removed the old one together with `--affected`. Look at it again if several projects need a script only for this.
- Changes in mara or other repositories, and a release.
