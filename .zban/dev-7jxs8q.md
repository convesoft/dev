---
title: Pack programs and libraries with dev npm pack
status: draft
type: feature
parent: dev-a5z5we
blocked_by:
  - dev-wtgxh5
created_at: 2026-12-27T16:29:32Z
---

Goal: `dev` and zban drop their packing scripts, about 150 and 190 lines, and other repositories never write one.

Four kinds of package:

- [ ] `shell`, the default: a small script that the program replaces. As fast as 4 ms and without install scripts
- [ ] `node`: Node starts the program and stays its parent. Also for Windows
- [ ] `direct`: an install script puts the program in place
- [ ] No `program`: a JavaScript library, such as nx-rust. There are no platform packages and there is no launcher

It also adds the licences, the notices and `files` such as `docs/`, and fails if one is missing.

`direct` has no fallback, as the operator decided. If install scripts are blocked, the command does not work until the user allows them. Tried on 2026-12-27:

- pnpm 12.30 says so and how to allow it. In a project it fails with `ERR_PNPM_IGNORED_BUILDS`. For a global install it only lists the package and succeeds.
- npm 11.21 warns, and `npm install --ignore-scripts` says nothing.
- npm makes no command at all if the file is missing from the package. So the package needs a file in that place, which says how to allow the script.

- [ ] Look at the packing of mara before promising anything there. Its package also has a library, browser files and a launcher of its own, which checks the version of glibc and Node

## Approving the script in the install command

The operator wants `direct` for `dev` too, with a command in the README that approves the script in advance. Tried on 2026-12-27 with esbuild, whose script also replaces its launcher, and npm 12.2 and pnpm 12.30:

| Command | Works |
| --- | --- |
| `npm install -g --allow-scripts=NAME NAME` | Yes. An older npm, 10, runs the script anyway |
| `npm_config_allow_scripts=NAME npm install -g NAME` | Yes |
| `pnpm add -g --allow-build=NAME NAME` | Yes, and pnpm saves the approval in its own settings |
| `pnpm_config_allow_builds='{"NAME":true}' pnpm add -g NAME` | Yes, and saves nothing |
| `npm_config_allow_build`, `pnpm_config_allow_build` | No |

- npm 12 blocks the script without this, and npm 11.21 only warns.
- npm did not accept the approval for a package from a local file, so test `direct` with a registry.
- mise does not run install scripts unless the tool has `allow_builds`, by its documentation. Not tried.
- The CI of this repository installs with `npm ci --ignore-scripts`, so it needs a change before `dev` becomes `direct`.
