---
title: Release projects with versions of their own
status: done
type: feature
parent: dev-bx7y99
blocked_by:
  - dev-j866ph
related:
  - dev-kxj5m7
  - dev-bx7y99
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-28T05:00:03Z
---

Goal: a project of a monorepo has a version of its own, with two lines in its `dev.toml`.

Items: REQ-RELEASE-OWN-VERSION, REQ-RELEASE-DEFAULTS, ADR-RELEASE-TAG-GROUPS.

The operator put this into version 0.5 on 2026-12-27, as its last part. No repository needs it yet. ADR-BUILD-ON-DEMAND asks for one, and ADR-RELEASE-TAG-GROUPS says why this is an exception. Before the start, name a repository to try it in, or make one for the test.

## Direction

Two ideas of the operator replaced the tables `[release.<name>]` with `paths`: `[release]` stands in the project, and the root holds the usual settings.

```toml
# dev.toml at the root
[release]
tag = "v{version}"
version = { extension = "cargo" }
publish = { task = "publish" }
```

```toml
# crates/engine/dev.toml
[release]
tag = "engine-v{version}"
```

- [x] `tag` in a project gives it a version of its own, and projects with the same tag are one release
- [x] A commit counts by the folders of the projects, for the version and for the notes
- [x] `plan`, `apply` and `publish` accept `--project` and `--root`, and work on several releases as REQ-RELEASE-OWN-VERSION says
- [x] `latest = true` for a root without a tag
- [x] A repository with one `[release]` works as before

To settle when it is built:

- [x] `publish` for one selected project needs a task `publish` of another release that is not finished. Stop and name that release, or publish it too (`ADR-RELEASE-STOP-ON-UNSELECTED`)
- [x] `apply` for `crates/engine` also changes `Cargo.lock` at the root, which then counts as a commit for the release of the root (`ADR-RELEASE-FOLDER-ONLY`)
- [x] A release that stopped belongs to its commit, but `dev release publish` of a later commit must still publish the other releases (`ADR-RELEASE-SKIP-STALE`)

`publish` can leave a tag or a package that nobody can take back, so this gets `thermo-nuclear-review`.

Not included: a release of the dependents of a package without a call for it. Whoever releases must remember them.

## What others do

Checked on 2026-12-27 in the tags, settings and workflows of 24 popular repositories of libraries:

| Versions | Count | Repositories |
| --- | --- | --- |
| One main version | 12 | React, Vue, Next.js, tRPC, Sentry JavaScript, Storybook, Playwright, Angular, Kubernetes, Ruff, Bevy, Babel |
| A few groups | 7 | Vite, Biome, TanStack Query, Airflow, OpenTelemetry Go, clap, Cargo |
| One for each package | 5 | Astro, Tokio, LangChain, Google Cloud Python, AWS SDK for Go |

Vite and LangChain release one package at a time, named by the person who starts it.

## Cost

Read in the code on 2026-12-27, nothing was built. `plan`, `apply` and `publish` already work on one tag pattern and see only the tags that fit it, so several releases do not disturb each other. New are the filter for commits, several releases in one run, and the tests.

## Proof & Resolution

Merged in PR #101 (`https://github.com/convesoft/dev/pull/101`, squash commit `a0b5a15`, reviewed head `8910898f0634fc8a4b80f7f4cea51ef20125ee30`).

### Settled decisions (accepted in `docs/releases.mara.md`)
- `ADR-RELEASE-STOP-ON-UNSELECTED`: if a selected unfinished release depends on an unselected release that is unfinished (or `0.0.0`), `dev release publish` stops before any change and names it; if already finished on GitHub, it proceeds without re-running that release's publish task.
- `ADR-RELEASE-FOLDER-ONLY`: commits count strictly by nearest-folder ownership (no hardcoded lockfile exceptions, no skipping tagged commits).
- `ADR-RELEASE-SKIP-STALE`: in multi-release repos, an unfinished release whose remote tag names an earlier commit blocks only itself and its dependents while independent releases publish; stderr names the tag and commit and tells the caller to check out that commit, run `dev release plan` there, and publish only that release (printing no guessed runnable command that could publish another release).

### Verification commands & verdicts
- `dev check && dev check --variant assumptions`: passed (0 errors, 0 lint findings, 0 Mara/zban warnings).
- Full `dev checks` (with `pnpm.native` for `dev-302be0`): passed (209 Blood tests + 510+ Python integration tests + `scripts/check-results.py`).
- Mara `govern-verification` revision comparison (`verification-changes`, `test-changes`) and `tests-passed` gates for `REQ-RELEASE-OWN-VERSION`, `REQ-RELEASE-DEFAULTS`, `ADR-RELEASE-TAG-GROUPS`, `ADR-RELEASE-STOP-ON-UNSELECTED`, `ADR-RELEASE-FOLDER-ONLY`, `ADR-RELEASE-SKIP-STALE`, `REQ-RELEASE-PUBLISH`, `REQ-RELEASE-PUBLISH-TASKS`, `REQ-RELEASE-PLAN`, `REQ-RELEASE-APPLY`, `REQ-RELEASE-LATEST`: all passed.
- Byte-for-byte single-release parity verified on `dev` itself (`dev release plan`, `dev release plan --json`, `dev release publish --dry-run` rc=0).
- GitHub Actions CI on `8910898`: 3/3 checks passed (x86-64 and ARM64).
- Final independent `thermo-nuclear-review` on `8910898` (Codex `gpt-6.3-astra` high, thread `thread:delegated-task:command%3Amcp%3Ac629e1f0-f824-440e-9d47-c050da2ab2cc%3Adelegate-task%3A1dee43fe-0451-48f5-b743-0c9338be3f45`): zero code findings; single Low PR-body JSON migration wording detail updated before merge.
- Deferred low-priority finding filed and committed as `dev-52306z`.

### Tried & ruled-out approaches
- Replaying repository `set_version` commands backwards for undo during `apply`: ruled out (reversing dependent commands breaks files; `apply` runs `set_version` once forwards and points to `git diff`).
- Reading/verifying unselected bystander projects during `apply`: ruled out (contradicts `--dry-run` and scope rules; a project with its own `tag` must keep its version in its own manifest).
- Reopening a finished GitHub release based on local files matching an asset glob or trying to compute historical tag ownership across commits for a runnable stale-tag command: ruled out (reopened finished releases with unrelated local files, and guessed selectors can publish the wrong release after regrouping).
