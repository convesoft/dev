---
title: Let dev cargo version accept a private crate with a version of its own
status: todo
type: bug
priority: low
discovered_from: dev-922h16
created_at: 2026-12-28T08:24:05Z
---

Goal: `dev cargo version` works in a workspace with a private crate of another version.

mara has `crates/workspace-hack`, which cargo-hakari generates with the version 0.1.0 and `publish = false`. With `version = { extension = "cargo" }`, `dev release plan` of 0.5.0 fails there:

```text
dev-cargo: Workspace crates have different versions (workspace.package.version is 0.4.1-rc.4, workspace-hack is 0.1.0). Align them first.
```

cargo-hakari writes that version for every project that uses it, so others meet this too. To give the crate a `tag` of its own is no way out, because it is never released.

mara can set `version.workspace = true` in the crate (dev-922h16), so this does not block it.

- [ ] Decide whether a crate with `publish = false` and a version of its own is left out of the version, or whether the message only says how to align it. A repository can also release programs from crates with `publish = false`, as mara does, so those that inherit the version must stay in
- [ ] REQ-CARGO-VERSION in `docs/cargo.mara.md` says it, and a test covers it
