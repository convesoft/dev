---
title: Check entry kind (not only .tgz suffix) when suggesting dev-npm pack on stale tarballs
status: todo
type: bug
priority: low
discovered_from: dev-n32hyn
created_at: 2026-12-28T06:28:36Z
---

In `npm/tarball.blood` (`read_tarballs_with_advice`), `has_other_files` checks only whether every entry name ends with `.tgz`, without checking whether entries are regular files (as `check_directory` in `npm/pack.blood` does).

## Reproduction

1. Declare a package in `dev.toml` under `[[extension.npm.package]]`.
2. Create a directory `links/` containing a symlink `old.tgz` pointing to a valid tarball with version `1.0.0`.
3. Run `dev-npm publish 1.0.1 links --dry-run`.
4. `dev-npm` suggests `dev-npm pack 1.0.1 links`, which then fails because `pack` requires regular files in the target directory.

## Expected

Treat non-regular-file entries (such as symlinks) as non-replaceable directory contents and direct the user to a dedicated directory instead of suggesting `dev-npm pack` into that directory.
