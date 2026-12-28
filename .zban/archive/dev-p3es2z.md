---
title: Ask the pnpm on the PATH for its version, not the one in packageManager
status: done
type: bug
discovered_from: dev-vtv6gf
created_at: 2026-12-27T21:32:38Z
closed_at: 2026-12-28T02:08:42Z
---

Goal: `dev npm publish`, `check` and `verify` with `client = "pnpm"` download no other pnpm and write no lockfile into the repository.

`check_client` in `npm/client.blood` calls plain `pnpm --version`. If `packageManager` in `package.json` names another version, pnpm can download and start that one, and write a `pnpm-lock.yaml`. `pack` avoids this with `--config.pm-on-fail=ignore` (`OWN_PNPM` in `npm/pnpm.blood`).

- [x] Find out with the real pnpm 12.1 and the newest one what each call of `publish`, `check` and `verify` does in a repository with another `packageManager`
- [x] These calls use the pnpm on the `PATH`, or the documentation says why not
- [x] A test covers it

## Summary of Changes

Passed `--config.pm-on-fail=ignore` (`OWN_PNPM`) to every pnpm invocation of `dev-npm` (`--version`, `view`, `dist-tag ls`, `publish`, and `verify`'s `add`, matching `pack` and `config get catalogs`):

- Updated `registry_options` and `check_pnpm` in `npm/client.blood` and simplified the `check_pnpm` call in `npm/pack.blood`.
- Updated `docs/npm.mara.md` (`REQ-NPM-CLIENT` and prose) and `npm/package/README.md`.
- Added unit tests in `npm/client_tests.blood` and `npm/verify_tests.blood`, enforced `--config.pm-on-fail=ignore` in `dev/tests/test_npm.py`, and added real-pnpm regression test `test_pnpm_uses_binary_on_path_not_package_manager` in `dev/tests/test_npm_verify.py`.

Touched Mara IDs: REQ-NPM-CLIENT, REQ-NPM-ASK, REQ-NPM-PUBLISH, REQ-NPM-VERIFY.

Empirical findings (2026-12-28, real pnpm `12.1.0` and `12.31.0`):
- Without `--config.pm-on-fail=ignore`, `--version`, `view`, `dist-tag ls`, and `publish` all attempt to download the `packageManager` version, and `--version` writes `pnpm-lock.yaml`.
- `--config.manage-package-manager-versions=false` was tried and ruled out because pnpm 12 ignores it and still downloads or fails under `pmOnFail: error`.
- With `--config.pm-on-fail=ignore`, `--version`, `view`, `dist-tag ls`, `publish`, and `add` all use the pnpm binary on `PATH` with zero downloads and no lockfile, even when `pnpm-workspace.yaml` sets `pmOnFail: error`.

Proof:
- `dev checks` (with real native pnpm 12.31.0): `dev check` (0 lint findings), `dev check --variant assumptions` (0 errors, 0 warnings), 443 Python tests and 630 total source tests passed, 0 failures.
- Rebased onto `origin/main` (`4fae9f3`): `dev check`, `dev check --variant assumptions`, and `dev test test_npm test_npm_verify test_npm_projects` (51 passed, 0 failed).
- Mara `verification-changes` and `test-changes` against `4fae9f3`: `complete`, 0 losses (647 -> 649 tests).
- Independent `thermo-nuclear-review` on Codex `gpt-6.3-astra` (high) of `dbe40a0fa6fa0dd5e5d5b447a394a57cbb250cb5`: `PASS`, zero findings.
