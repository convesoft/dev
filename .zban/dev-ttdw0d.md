---
title: Release projects with versions of their own
status: draft
type: feature
parent: dev-bx7y99
blocked_by:
  - dev-j866ph
related:
  - dev-kxj5m7
  - dev-bx7y99
created_at: 2026-12-26T21:57:15Z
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

- [ ] `tag` in a project gives it a version of its own, and projects with the same tag are one release
- [ ] A commit counts by the folders of the projects, for the version and for the notes
- [ ] `plan`, `apply` and `publish` accept `--project` and `--root`, and work on several releases as REQ-RELEASE-OWN-VERSION says
- [ ] `latest = true` for a root without a tag
- [ ] A repository with one `[release]` works as before

To settle when it is built:

- [ ] `publish` for one selected project needs a task `publish` of another release that is not finished. Stop and name that release, or publish it too
- [ ] `apply` for `crates/engine` also changes `Cargo.lock` at the root, which then counts as a commit for the release of the root
- [ ] A release that stopped belongs to its commit, but `dev release publish` of a later commit must still publish the other releases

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
