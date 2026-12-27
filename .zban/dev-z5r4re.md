---
title: Pack dev itself with dev npm pack and the direct launcher
status: in-progress
type: task
parent: dev-a5z5we
blocked_by:
  - dev-7jxs8q
discovered_from: dev-7jxs8q
created_at: 2026-12-27T17:47:52Z
---

Goal: this repository uses `dev npm pack` like any other and drops its packing script, and `dev` starts without a launcher.

It can start only after the next release: `[extension.npm]` in `dev.toml` needs a `dev` later than 0.4.0 in `.github/tools`, because 0.4.0 refuses the table.

- [ ] `dev.toml` declares `@convesoft/dev` and `@convesoft/dev-npm` with `launcher = "direct"`, `license`, the notices in `platform_files` and `docs` in `files`
- [ ] The two packages have different pages on npm. So `@convesoft/dev-npm` gets a folder with its `README.md` and a small `package.json`, and `from` names it
- [ ] A build step writes `docs/VERSION`, which `dev --help` needs, before `pack` runs. It must not end up in Git
- [ ] `scripts/pack-release.sh` calls `dev npm pack`, and `scripts/pack-npm.sh`, `scripts/npm.sh` and `npm/dev.sh` go, with REQ-NPM-PACKAGES and their tests. The file `VERSION` of `scripts/build.sh` goes too if nothing else reads it
- [ ] The README has the command that approves the install script: `npm install -g --allow-scripts=@convesoft/dev @convesoft/dev`, and `pnpm add -g --allow-build=@convesoft/dev @convesoft/dev`. The same for `@convesoft/dev-npm` in `npm/dev-npm.md`, also for `npx`, which was not tried
- [ ] CI installs the tools with `npm ci --ignore-scripts`. It has to run the scripts of `@convesoft/dev` and `@convesoft/dev-npm`, and no others
- [ ] The job `install` of `release.yml` installs from local files, and npm 12 accepts an approval only for a package from a registry. So it needs a registry on the machine, such as `dev/tests/npm_registry.py`
- [ ] REQ-HELP-DOCS and ADR-DOCS-LOOKUP hold with the program in `bin/` of the main package

`test_declared_packages_match_those_of_the_script` in `dev/tests/test_npm.py` has the settings for both packages with `launcher = "shell"`.

0.4.1-rc.1 is on npm since 2026-12-27 (run 52153524781), and `verify` passed on both processors. So this can start, and it raises `.github/tools` to that version first.
