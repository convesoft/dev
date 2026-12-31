---
title: Update Mara to 0.4.1-rc.6 and Blood grammar to 0.0.28
status: done
type: task
created_at: 2026-12-30T23:52:33Z
closed_at: 2026-12-31T00:00:30Z
---

Update `dev` from Mara `0.4.1-rc.4` to `0.4.1-rc.6` and update the pinned Blood grammar in `.mara/config.toml` from `0.0.24` to `0.0.28`.

- [x] Update pinned `@convesoft/mara` version in `.github/tools/package.json` and `.github/tools/package-lock.json` and `AGENTS.md` to `0.4.1-rc.6`
- [x] Run `mara code update blood` to update `.mara/config.toml` to Blood `0.0.28` and confirm `dev setup` caches cleanly
- [x] Run `mara project validate`, `dev checks`, and Mara revision comparison against `main`
- [x] Open PR, pass independent review and CI on both architectures, and squash-merge

## Summary of Changes

Updated `dev` from Mara `0.4.1-rc.4` to `0.4.1-rc.6` and updated the pinned Blood grammar in `.mara/config.toml` from `0.0.24` to `0.0.28`:

- Updated `@convesoft/mara` (and platform packages `@convesoft/mara-linux-x64-gnu`, `@convesoft/mara-linux-arm64-gnu`) in `.github/tools/package.json` and `.github/tools/package-lock.json` from `0.4.1-rc.4` to `0.4.1-rc.6`.
- Updated `AGENTS.md` prerequisite from `mara` `0.4.1-rc.4` to `0.4.1-rc.6`.
- Updated `[code.languages.blood]` grammar in `.mara/config.toml` via `mara code update blood` from `0.0.24` (`blake3:412c06e46d6556e127f84d04a76532bd3f531bba674d28d18155b02753a237e7`) to `0.0.28` (`blake3:b44054db880db3d1110f9061bdd4812ddf6844dd94ba415d160e36657c02fba2`).
- Left unrelated pins untouched (`@convesoft/zban` `1.0.0`, `@convesoft/dev` `0.5.1`, `@convesoft/dev-npm` `0.5.1`, Python grammar `0.25.0`, Blood test query commit `8ac9f3d0390eaea43993214d7074988eaf3d368b`).

Mara items grounded: ADR-BLOOD-BINARY, RISK-BLOOD-CHANGES (no `.mara.md` contract changes required).

### Tried and ruled out

- Updating `@convesoft/zban` in `.github/tools/package.json` from `1.0.0` to `2.0.0-rc.5`: ruled out to keep this change focused on Mara `0.4.1-rc.6` and the Blood `0.0.28` grammar.
- Running `dev checks` directly with mise's bash-wrapped `npm` on `PATH`: hit pre-existing `dev-bac6cz` in two minimal-`PATH` tests; reran full `dev checks` with Node 26 `npm-cli.js` ahead of mise's wrapper so all 727 tests and `scripts/check-results.py` executed end to end.

### Verification

- `mara --version`: `mara 0.4.1-rc.6`.
- `scripts/setup.sh`: confirmed Blood grammar `0.0.28` (`blake3:b44054db880db3d1110f9061bdd4812ddf6844dd94ba415d160e36657c02fba2`) and Python grammar `0.25.0` cache cleanly.
- `npm ci --prefix <scratch> --ignore-scripts --no-audit --no-fund` on `.github/tools`: installed 8 packages cleanly and ran `mara --version` -> `mara 0.4.1-rc.6`.
- `zban check`, `mara schema validate`, `mara project validate`: `No problems found.`, `valid: 0 errors, 0 warnings` (0 `outdated-pin` warnings).
- `dev checks` (Node 26 `npm-cli.js` on `PATH`): passed (`ok: check`, `ok: 0 lint findings`, `514 passed, 0 failed, 0 skipped`, `727 tests in the source, 0 not run, 0 without a pass`, 0 unmatched cases).
- Mara baseline (`49af8da`) vs candidate snapshot comparison: both complete (`2,774` records), all `2,772` contract, code-link, test, decision, and waiver facts identical (only the 2 `code.languages.blood.grammar.*` `snapshot-setting` rows changed).
- Independent `thermo-nuclear-review` (`gpt-6.3-astra`, `high`) on pushed head `97477ed`: 0 findings across High, Medium, and Low.
- CI run `52866008299` on PR #123 (`97477ed`): `Test (linux-x86_64)`, `Test (linux-arm64)`, and `ci` all passed. Final `.zban/`-only closure commit is exempt from re-review per `AGENTS.md` and gated by PR #123 CI before squash-merge.
