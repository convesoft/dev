---
title: Ask the pnpm on the PATH for its version, not the one in packageManager
status: in-progress
type: bug
discovered_from: dev-vtv6gf
created_at: 2026-12-27T21:32:38Z
---

Goal: `dev npm publish`, `check` and `verify` with `client = "pnpm"` download no other pnpm and write no lockfile into the repository.

`check_client` in `npm/client.blood` calls plain `pnpm --version`. If `packageManager` in `package.json` names another version, pnpm can download and start that one, and write a `pnpm-lock.yaml`. `pack` avoids this with `--config.pm-on-fail=ignore` (`OWN_PNPM` in `npm/pnpm.blood`).

- [x] Find out with the real pnpm 12.1 and the newest one what each call of `publish`, `check` and `verify` does in a repository with another `packageManager`
- [x] These calls use the pnpm on the `PATH`, or the documentation says why not
- [x] A test covers it
