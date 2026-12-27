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

Each setting decides one thing, as the operator asked on 2026-12-27. This replaces the four kinds of package planned before:

| Setting | Decides |
| --- | --- |
| `platforms` | Which platform packages there are. Without it there are none, and the package is a plain library such as nx-rust |
| `launcher` | Whether `dev npm` makes the command, and how. Without it there is none, and the package brings its own code to start the program, or a `bin` of its own |

- [ ] `platforms` works without `launcher`. ripple has platform packages and no command, because its library starts the program. `launcher` without `platforms` is an error
- [ ] `launcher = "shell"`: a small script that the program replaces. As fast as 4 ms and without install scripts. It also works on macOS, which zban supports
- [ ] `launcher = "node"`: Node starts the program and stays its parent. Also for Windows
- [ ] `launcher = "direct"`: an install script puts the program in place
- [ ] One repository can have several packages. This one has two, `@convesoft/dev` and `@convesoft/dev-npm`, and both have platform packages after the rewrite
- [ ] A platform can name its C library: `linux-x64-gnu` sets `libc` to `glibc`, as in mara and ripple. `linux-x64` sets none, for static programs as in `dev` and zban
- [ ] The settings say where the finished program for each platform is. A platform package can hold more than the program: the notices, and in mara also a second program and a Node addon
- [ ] The main package can start from a folder with a `package.json` of its own, which keeps `exports`, `dependencies` and the like. `dev npm` adds the version, the platform packages and the licences

Proposed settings. They replace the draft in dev-32092k, which had room for only one package and no place for the programs. The TOML reader of `dev` accepts lists of tables like these:

```toml
[extension.npm]
client = "npm"                         # or "pnpm"

[[extension.npm.package]]
name = "@convesoft/zban"
launcher = "shell"                     # or "node", "direct". Without it: no command
program = "dist/{platform}/zban"       # the finished program for each platform
platforms = ["linux-x64", "linux-arm64", "darwin-x64", "darwin-arm64"]
files = ["docs/"]                      # in the main package
platform_files = ["dist/{platform}/THIRD-PARTY-NOTICES.txt"]

[[extension.npm.package]]
name = "@convesoft/ripple"             # a library that starts the program itself
from = "packages/ripple"               # has its own package.json
program = "dist/{platform}/cargo-ripple"
platforms = ["linux-x64-gnu", "linux-arm64-gnu"]
```

It also adds the licences, the notices and `files` such as `docs/`, and fails if one is missing.

`direct` has no fallback, as the operator decided. If install scripts are blocked, the command does not work until the user allows them. Tried on 2026-12-27:

- pnpm 12.30 says so and how to allow it. In a project it fails with `ERR_PNPM_IGNORED_BUILDS`. For a global install it only lists the package and succeeds.
- npm 11.21 warns, and `npm install --ignore-scripts` says nothing.
- npm makes no command at all if the file is missing from the package. So the package needs a file in that place, which says how to allow the script.

- [x] Look at the packing of mara before promising anything there. Its package also has a library, browser files and a launcher of its own, which checks the version of glibc and Node

## The five projects

Checked on 2026-12-27 against their `main`:

| Project | Main package | Platform packages |
| --- | --- | --- |
| `dev` | Command, `docs/` | 2, static. The same for `dev-npm` after the rewrite |
| zban | Command, `docs/` | 4, static, also macOS |
| ripple | Library, no command | 2 with glibc |
| nx-rust | Library, built into `dist/nx-rust` | None |
| mara | Library, browser files, `docs/` and a command with its own launcher | 2 with glibc, each with two programs and a Node addon |

mara builds some files while it packs, such as its licence list, and takes `docs/` from the commit. It can prepare a folder and let `dev npm pack` do the rest, or keep its script and use only `publish` and `verify`. Decide that with its own plan. ripple also has a packing script, `packages/ripple/scripts/pack.mjs`, of about 170 lines.

The checks that these scripts do and `pack` must keep: the program is for the right processor, it has the version of the package, the tarball holds every file, and the program is executable in it.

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

## Names of the platforms

The operator agreed to this rule on 2026-12-27. A platform is `os-cpu` or `os-cpu-libc`, in the words of npm and Node:

| Part | Values | In `package.json` |
| --- | --- | --- |
| `os` | `linux`, `darwin`, `win32` | `os` |
| `cpu` | `x64`, `arm64` | `cpu` |
| `libc`, only on Linux | `gnu`, `musl`, or left out | `libc`: `glibc`, `musl`, or not set |

- The name of a platform package is the main name, `-` and the platform, such as `@convesoft/mara-linux-x64-gnu`. The published packages already have these names.
- `{platform}` in a path is the same word: `dist/{platform}/zban` is `dist/linux-x64/zban`.
- Any other word is an error that names the accepted form.

A static program has no `libc`, because it runs on every Linux. With `musl`, npm would install it only on systems such as Alpine.

Rejected: the target triples of Rust. They mean nothing to npm, the packages would have other names than their platforms, and `musl` in a triple does not say whether the program is static. So `dev npm` does not translate them. For comparison:

| Rust target | Platform |
| --- | --- |
| `x86_64-unknown-linux-gnu` | `linux-x64-gnu` |
| `aarch64-unknown-linux-gnu` | `linux-arm64-gnu` |
| `x86_64-unknown-linux-musl`, static | `linux-x64` |
| `aarch64-unknown-linux-musl`, static | `linux-arm64` |
| `x86_64-apple-darwin` | `darwin-x64` |
| `aarch64-apple-darwin` | `darwin-arm64` |

A build with Cargo copies its program from `target/TARGET/release/` to the folder of the platform.

- [ ] The build folders of this repository change from `dist/x86_64` and `dist/arm64` to `dist/linux-x64` and `dist/linux-arm64`. The files on GitHub keep their names, such as `dev-VERSION-linux-x86_64.tar.gz`
