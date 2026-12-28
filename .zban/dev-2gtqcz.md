---
title: Stop dev-cargo at once on SIGTERM while Git looks for projects
status: todo
type: bug
priority: low
discovered_from: dev-ndv86n
created_at: 2026-12-28T06:31:42Z
---

`dev-cargo` waits for Git when it looks for projects, and only then exits with 143. With a Git that takes 1.5 seconds, SIGTERM took 1.5 seconds. No call of Cargo or of the registry follows. The calls are in `cargo/settings.blood` and `cargo/manifest.blood`, through `dev.projects`. dev-5m92yh is the same place in `dev` for SIGQUIT.

Found in the review of #108.
