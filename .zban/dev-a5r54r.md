---
title: Say in REQ-CARGO-SETTINGS that a wrong exclude stops dev-cargo
status: todo
type: bug
priority: low
discovered_from: dev-ndv86n
created_at: 2026-12-28T06:31:42Z
---

`docs/cargo.mara.md` says that `dev-cargo` checks only the TOML and `format` outside `[extension.cargo]`. Since #108 it looks for projects, so it also refuses an `exclude` of the wrong type at the root. Correct the requirement.

Found in the review of #108.
