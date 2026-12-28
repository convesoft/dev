---
title: Document mixed-directory and external-tarball exceptions in REQ-NPM-PUBLISH
status: todo
type: task
priority: low
discovered_from: dev-n32hyn
created_at: 2026-12-28T06:28:36Z
---

`REQ-NPM-PUBLISH` in `docs/npm.mara.md` currently states that when `DIRECTORY` does not exist, holds no `*.tgz` yet, or holds a tarball of another version, `dev-npm publish` gives a working pack command and directory to run it in.

## Reproduction

Compare `docs/npm.mara.md` (`REQ-NPM-PUBLISH`) with `npm/tarball.blood` (`format_pack_advice`):
- When `DIRECTORY` holds other files (such as `.gitkeep` or the repository root `.`), `dev-npm` intentionally directs the user to a dedicated directory rather than suggesting `dev-npm pack` into `DIRECTORY`.
- When no `[[extension.npm.package]]` is declared for the active scope, `dev-npm` intentionally tells the user to supply externally packed tarballs rather than suggesting `dev-npm pack`.

## Expected

Update `REQ-NPM-PUBLISH` in `docs/npm.mara.md` to mention both exceptions so the requirement matches the CLI behavior exactly.
