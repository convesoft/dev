---
title: "Version 0.5: run the projects of a monorepo"
status: draft
type: epic
priority: deferred
blocked_by:
  - dev-hk4ag9
created_at: 2026-12-26T21:57:15Z
---

Goal: a repository with several projects, also in several languages, runs its tasks with one command.

Items: REQ-PROJECT-RUN, REQ-PROJECT-ARGUMENTS, REQ-PROJECT-CWD, REQ-PROJECT-NEEDS, REQ-AFFECTED-PROJECTS, RISK-MISSING-DEPENDENCY.

Split this issue when the operator starts the version.

## Direction

Agreed with the operator on 2026-12-27. `docs/projects.mara.md` shows the settings.

1. The root names the projects, and each has a `dev.toml` in its folder. `dev test` at the root runs the task in every project that has it, and in a folder only there. `--project` selects one.
2. A task can need a task of another project.
3. Later: run only the affected projects, by the folder and `affected_by`, on a machine and in CI. CI can also ask for the list as data, to start a job for each project (dev-rc6hf3).

Not planned: a cache, finding projects automatically, and installing tools such as Node or Python.

`affected_by` replaces `depends_on`, which named whole projects and could not name one file. Other names considered: `also` is vague, `inputs` means the cache in Nx and Turbo, `watch` sounds like running again on each save, and `extra_paths` does not say what the paths are for.

## What others do

Checked on 2026-12-27 in 24 popular repositories of apps and services, and in the task files or CI rules of six with several languages:

- With one language, the package manager or Turbo runs all packages already. `dev` helps where languages mix.
- A project is a large folder with its own tools. Immich has `server`, `web`, `mobile`, `machine-learning` and a few more, and most have a task file of their own for mise. Mattermost has a Makefile in each folder. Dify and Infisical have one at the root.
- The folders have much the same tasks: install, lint, check and test.
- 23 of the 24 have rules about paths somewhere in CI. In Immich, the job for `web` also runs after a change to `server/helmet.json`. In Dify, the one for `web` runs after changes to certain Python files. No package manager sees such links.

`dev` 0.4.0 in a scratch repository with two folders: `cwd` works, and so does a `dev.toml` in a folder when called from there. At the root, each task needs a name for each folder and a group, written by hand.

## Open questions

- Which monorepo is the first? mara needs no projects (dev-5e2vdh), and ADR-BUILD-ON-DEMAND requires a named repository.
- When does the repository's own task run if only affected projects run?
- What is the option for affected projects called? `--affected` leaves `dev` before 1.0 (dev-yw30x7).
- Do `[env]`, `[setup]` and `[doctor]` of the root count for the projects too?

Steps side by side moved to dev-az0j4k. Versions for each package are in dev-ttdw0d and need no projects.
