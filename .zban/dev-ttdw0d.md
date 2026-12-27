---
title: Release many packages with versions of their own
status: draft
type: feature
priority: deferred
related:
  - dev-kxj5m7
  - dev-bx7y99
created_at: 2026-12-26T21:57:15Z
---

Build this only when it is needed.

Trigger: a repository ships packages with different versions.

Items: REQ-RELEASE-GROUPS, REQ-RELEASE-DEPENDENTS. Both are drafts and describe the older idea, in which groups name projects. Change them before the work starts.

## Direction

The operator put this here on 2026-12-27, apart from the work on monorepos (dev-bx7y99). It needs no projects: a repository has several named releases, each with a tag, folders and commands of its own.

```toml
[release.vite]
tag = "v{version}"
paths = ["packages/vite"]

[release.create-vite]
tag = "create-vite@{version}"
paths = ["packages/create-vite"]
```

- [ ] `dev release plan NAME`, and the same for `apply` and `publish`, handle one release at a time
- [ ] The commits that changed files in `paths` count for the version and the notes. This answers the earlier question which commits count for which package
- [ ] Packages that share a version are one release with several paths, so `fixed` and `independent` groups are not needed
- [ ] Only one release that the repository names becomes "Latest" on GitHub
- [ ] `dev npm pack` packs only the packages of one release. `verify` takes names already, and `publish` takes a folder
- [ ] A repository with one `[release]` works as before

Not included: releasing the dependents of a package automatically. Whoever releases must remember them.

## What others do

Checked on 2026-12-27 in the tags, settings and workflows of 24 popular repositories of libraries:

| Versions | Count | Repositories |
| --- | --- | --- |
| One main version | 12 | React, Vue, Next.js, tRPC, Sentry JavaScript, Storybook, Playwright, Angular, Kubernetes, Ruff, Bevy, Babel |
| A few groups | 7 | Vite, Biome, TanStack Query, Airflow, OpenTelemetry Go, clap, Cargo |
| One for each package | 5 | Astro, Tokio, LangChain, Google Cloud Python, AWS SDK for Go |

Vite and LangChain release one package at a time, named by the person who starts it.
