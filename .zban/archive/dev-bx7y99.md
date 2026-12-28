---
title: "Version 0.5: run the projects of a monorepo"
status: done
type: epic
blocked_by:
  - dev-hk4ag9
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-28T06:31:42Z
---

Goal: a repository with several projects, also in several languages, runs its tasks with one command.

Items: REQ-PROJECT-FOUND, REQ-PROJECT-RUN, REQ-PROJECT-VARIANT, REQ-PROJECT-ARGUMENTS, REQ-PROJECT-CWD, REQ-PROJECT-NEEDS, REQ-PROJECT-SETTINGS, REQ-AFFECTED-PROJECTS, RISK-MISSING-DEPENDENCY, ADR-PROJECT-FILES, ADR-AFFECTED-BY, ADR-PROJECT-ROOT.

The operator wants this version next, after the release with `dev npm`. It starts with steps side by side (dev-az0j4k), which mara needs too and which make several projects fast. Split the rest when its turn comes.

## Direction

Agreed with the operator on 2026-12-27. `docs/projects.mara.md` shows the settings.

1. Every folder with a `dev.toml` is a project, and its path is its name. The root lists none, and `exclude` there leaves out folders such as test fixtures. `dev test` at the root runs the task in every project that has it, and in a folder only there. `--project` selects one, and can be given several times.
2. A task can need a task of another project.
3. Later: run only the affected projects, by the folder and `affected_by`, on a machine and in CI. CI can also ask for the list as data, to start a job for each project (dev-rc6hf3).

4. `dev npm` covers the packages of all projects, in dev-k3yzw1.
   Each project publishes with a task `publish`, in dev-j866ph. `dev cargo` for the version of mara is in dev-ndv86n.
5. `--affected` goes away, because `--changed` and variants replace it (dev-yw30x7). The release notes show the steps for the upgrade (dev-8jzyd3). A prerelease cannot go backwards (dev-4xq0x7).
6. A project can have a version of its own, in dev-ttdw0d.
7. `dev npm pack` works with pnpm alone, in dev-vtv6gf.
8. Later, and only if repeated runs cost much time: skip a task that already passed.

Not planned: reading the code to find dependencies, storing the output of builds, and installing tools such as Node or Python. These are what makes Nx complicated. Cargo, Go and Turbo have caches for builds.

A `dev.toml` that is in a folder today becomes a project without a transition. The operator decided this on 2026-12-27, because only their own repositories use `dev` so far.

The option for affected projects is `--changed`, so that nobody mixes it up with a variant called `affected`, which a tool of the project handles.

Where a project lacks the variant that the call names, its task runs without it. Nx does the same with a configuration, by `resolveConfiguration` in its source on 2026-12-27, but it says nothing if no project has it. `dev` stops then.

Nothing like `nx run-many` is needed. `dev test` already runs in every project, `--project` and `--changed` select some, and a group such as `checks` names several tasks. `dev lint test` cannot name two tasks, because `test` is an argument of `lint` there.

Considered and dropped: running the full task in place of the variant if the change is outside the folder. The operator decided that the settings of the tool must name such files. Vitest has `forceRerunTriggers`, Turbo has `globalDependencies` and `$TURBO_ROOT$` in `inputs`. For the filter of pnpm by changes, its documentation shows no such setting.

Considered and dropped: running the tasks of the root only after a change outside all projects. A check of the whole repository at the root, such as a linter, would then skip the changed file.

Considered and dropped: a list of the projects at the root. The `dev.toml` in the folder says the same.

### Skip what already passed

An idea, not a requirement yet. A task opts in, for example with `skip_if_passed = true`. `dev` makes a fingerprint of the command and of all files that count for the project, by the same rule as for affected projects. If the task passed with that fingerprint before, `dev` says so and does not run it.

- It fits tests, lint and types. A build cannot use it, because its files may be gone.
- The fingerprint does not see a new version of Node or a changed service outside. So an option must run everything anyway.
- In CI, the record is a small file that the cache of GitHub can keep.

`affected_by` replaces `depends_on`, which named whole projects and could not name one file. Other names considered: `also` is vague, `inputs` means the cache in Nx and Turbo, `watch` sounds like running again on each save, and `extra_paths` does not say what the paths are for.

## The first repository

mara, as ADR-BUILD-ON-DEMAND requires a named one. The operator chose this on 2026-12-27. It has Rust in `crates`, JavaScript in `packages/mara-npm` and Soufflé, which is C++, in a new folder `souffle`. dev-5e2vdh has the files. mara uses found projects, a task that needs a task of another project, running side by side and `--changed`.

## What others do

Checked on 2026-12-27 in 24 popular repositories of apps and services, and in the task files or CI rules of six with several languages:

- With one language, the package manager or Turbo runs all packages already. `dev` helps where languages mix.
- A project is a large folder with its own tools. Immich has `server`, `web`, `mobile`, `machine-learning` and a few more, and most have a task file of their own for mise. Mattermost has a Makefile in each folder. Dify and Infisical have one at the root.
- The folders have much the same tasks: install, lint, check and test.
- 23 of the 24 have rules about paths somewhere in CI. In Immich, the job for `web` also runs after a change to `server/helmet.json`. In Dify, the one for `web` runs after changes to certain Python files. No package manager sees such links.

`dev` 0.4.0 in a scratch repository with two folders: `cwd` works, and so does a `dev.toml` in a folder when called from there. At the root, each task needs a name for each folder and a group, written by hand.

`--changed` keeps `--base`, for a pull request that builds on another branch. The operator decided this on 2026-12-27. No question about the behaviour is open.

The operator put versions for each project (dev-ttdw0d) into this version on 2026-12-27, as its last part.

## Summary of Changes

Version 0.5.0 runs the tasks of all projects of a repository side by side, chooses the changed ones, publishes with tasks and extensions, brings `dev-cargo`, and gives projects versions of their own.

Proof: each part has a review of its merged commit and passed CI on both processors. 0.5.0-rc.1 was published to npm and verified there, and this repository releases 0.5.0 with it. A review of all parts together found two gaps in `dev-cargo` and outdated pages, fixed in #107 and #108. Local release trials with several projects, npm and Cargo packages, own versions, a failure and a resume gave the same results with rc.1 and with the final code.

Moved out: the matrix for CI (dev-rc6hf3), and mara without Nx (dev-5e2vdh, dev-922h16), which the operator put off.
