---
title: Find projects in a monorepo and share settings from the root
status: done
type: feature
parent: dev-bx7y99
created_at: 2026-12-27T22:57:03Z
closed_at: 2026-12-27T23:07:10Z
---

Goal: discover every project folder with a dev.toml below the Git root (ignoring Git-ignored files, submodules, and root exclude patterns), expose reusable discovery functions for dev and extensions such as dev-npm, and share root settings across projects.

Items: REQ-PROJECT-FOUND, ADR-PROJECT-FILES, REQ-PROJECT-SETTINGS (env, setup, cleanup, doctor).

- [x] Path glob matcher supporting *, ?, [a-z] and **
- [x] Root exclude key in dev.toml (refused in project dev.toml)
- [x] Reusable dev.projects discovery API (root, projects sorted by path, current project, extension settings per directory)
- [x] Root [env] inherited by project tasks, setup, cleanup and doctor (project [env] wins)
- [x] dev list and dev list --json include projects and their tasks
- [x] dev doctor validates root and all projects and names the project for missing programs
- [x] dev setup runs root then projects (or root + current project inside a project); dev cleanup runs projects then root

## Summary of Changes

Added monorepo project discovery (`dev/projects.blood`) and repository-relative glob matching (`dev/glob.blood`), root `exclude` support in `dev.toml`, reusable `dev.projects.discover` / `dev.config.extension_in` APIs for `dev` and `dev-npm`, root `[env]` inheritance into projects, project-aware `dev list` / `dev list --json`, `dev doctor` across root and all projects, and `dev setup` / `dev cleanup` ordering across root and projects. Accepted REQ-PROJECT-FOUND, ADR-PROJECT-FILES, and REQ-PROJECT-SETTINGS.

Proof:
- `dev check`: ok: check, ok: 0 lint findings, shell/workflow lint clean.
- `dev check --variant assumptions`: zban check, mara schema validate, mara project validate passed with 0 errors, 0 warnings.
- Mara revision comparison against `origin/main`: 0 verification losses, 516 -> 528 tests (+12).
- `blood test`: 166 passed, 0 failed, 0 skipped.
- `dev test test_projects test_list test_doctor test_setup test_tasks test_variants test_extensions test_plan test_needs test_guard`: 129 passed, 0 failed, 0 skipped.

Ruled out:
- Reimplementing `.gitignore` parsing in Blood: used `git ls-files --cached --others --exclude-standard -z -- ':(glob)**/dev.toml'` instead, which honors nested `.gitignore`, `.git/info/exclude`, global ignores, submodules, and untracked nested Git repositories.
- Checking `has_git` on an empty `.git/` directory: unit-test fixtures create empty `.git/` markers without `git init`, so `has_real_git` requires either a `.git` file (worktree/submodule) or `.git/HEAD`.
