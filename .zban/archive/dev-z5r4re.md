---
title: Pack dev itself with dev npm pack and the direct launcher
status: done
type: task
parent: dev-a5z5we
blocked_by:
  - dev-7jxs8q
discovered_from: dev-7jxs8q
created_at: 2026-12-27T17:47:52Z
closed_at: 2026-12-27T18:58:51Z
---

Goal: this repository uses `dev npm pack` like any other and drops its packing script, and `dev` starts without a launcher.

It can start only after the next release: `[extension.npm]` in `dev.toml` needs a `dev` later than 0.4.0 in `.github/tools`, because 0.4.0 refuses the table.

- [x] `dev.toml` declares `@convesoft/dev` and `@convesoft/dev-npm` with `launcher = "direct"`, `license`, the notices in `platform_files` and `docs` in `files`
- [x] The two packages have different pages on npm. So `@convesoft/dev-npm` gets a folder with its `README.md` and a small `package.json`, and `from` names it
- [x] A build step writes `docs/VERSION`, which `dev --help` needs, before `pack` runs. It must not end up in Git
- [x] `scripts/pack-release.sh` calls `dev npm pack`, and `scripts/pack-npm.sh`, `scripts/npm.sh` and `npm/dev.sh` go, with REQ-NPM-PACKAGES and their tests. The file `VERSION` of `scripts/build.sh` goes too if nothing else reads it
- [x] The README has the command that approves the install script: `npm install -g --allow-scripts=@convesoft/dev @convesoft/dev`, and `pnpm add -g --allow-build=@convesoft/dev @convesoft/dev`. The same for `@convesoft/dev-npm` in `npm/dev-npm.md`, also for `npx`, which was not tried
- [x] CI installs the tools with `npm ci --ignore-scripts`. It has to run the scripts of `@convesoft/dev` and `@convesoft/dev-npm`, and no others
- [x] The job `install` of `release.yml` installs from local files, and npm 12 accepts an approval only for a package from a registry. So it needs a registry on the machine, such as `dev/tests/npm_registry.py`
- [x] REQ-HELP-DOCS and ADR-DOCS-LOOKUP hold with the program in `bin/` of the main package

`test_declared_packages_match_those_of_the_script` in `dev/tests/test_npm.py` has the settings for both packages with `launcher = "shell"`.

0.4.1-rc.1 is on npm since 2026-12-27 (run 52153524781), and `verify` passed on both processors. So this can start, and it raises `.github/tools` to that version first.

## Summary of Changes

- `dev.toml` declares both packages with `launcher = "direct"`, and `scripts/pack-release.sh` calls `dev npm pack`. It writes `docs/VERSION` before and removes it after, and `.gitignore` names it. `scripts/pack-npm.sh`, `scripts/npm.sh`, `npm/dev.sh`, the file `VERSION` of `scripts/build.sh` and REQ-NPM-PACKAGES are gone. New: ADR-NPM-OWN-LAUNCHER.
- `npm/dev-npm.md` is now `npm/package/README.md`, beside the `package.json` that `from` names.
- `.github/tools` pins 0.4.1-rc.1. The action runs `npm ci --ignore-scripts`, and then `npm rebuild` for the two packages only.
- The job `install` runs `dev/tests/npm_tarball_registry.py`, which serves `dist/npm` on the machine.
- The tests of the old launcher now check `launcher = "shell"`, packed from this repository.

## Proof

- `dev check`, `dev check --variant assumptions`: no findings. `dev test`: 359 passed, 0 failed, 0 skipped, and 505 tests in the source with none left out.
- `dev pack` with the published 0.4.1-rc.1, on static programs that `scripts/build.sh` built in Ubuntu 24.04 and the published ones for ARM64: six tarballs, and the archives with the same names and members as before. Installed as in the job `install`, both commands start.
- `dev npm publish --dry-run` accepts such tarballs with the version 0.4.1. With 0.4.1-rc.1 it refuses, as it must, because npm has that version with other content.
- The steps of the action with npm 10.9, 11.21 and 12.2, on packages with `direct` and a third package with a script: both programs start, and the third script does not run.
- Updates from 0.4.0 with npm, pnpm and mise, and `npx` and `pnpm dlx`: the results are in `docs/npm.mara.md`. No update leaves a command without an explanation. mise allows the script with `allow_builds`.

## Tried and ruled out

- `mise use` with `allow_builds` does not update a version that is there. It needs `mise upgrade`, or `mise install -f` for the same version.
- `--allow-scripts` does not outrank `ignore-scripts=true`. It needs `--ignore-scripts=false` too.
- After a blocked `npx` with npm 12, `--allow-scripts` does not repair the version in the cache.

## Not proven

The workflows did not run, and nothing ran on ARM64.

Open for `npm/launcher.blood`, which another change holds: the message of a blocked script names neither mise nor `--ignore-scripts=false`.

## Comparison with the merge base

Mara reports the lost links of REQ-NPM-PACKAGES, which went on purpose. `dev/tests/test_npm_pack.py` checks the same promises for REQ-NPM-PACK, REQ-NPM-PACK-CHECKS and REQ-NPM-MISSING, and `test_npm.py` packs this repository itself. The change of `.gitignore` alters the scan, so the comparison ran with the old one.
