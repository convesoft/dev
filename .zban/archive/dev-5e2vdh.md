---
title: Run mara without Nx
status: done
type: task
blocked_by:
  - dev-922h16
  - dev-bx7y99
created_at: 2026-12-27T17:04:09Z
closed_at: 2026-12-28T10:25:57Z
---

Goal: `dev.toml` of mara calls `cargo`, `tsc`, `oxlint` and `vitest` itself, and mara no longer has Nx and nx-rust.

The operator asked for this plan on 2026-12-27. It needs their word to start, and a thread in mara. It changes ADR-NX-WHERE-IT-COMPILES, which keeps Nx in mara until mara moves to Blood.

## What Nx does there

Checked against `main` of mara on 2026-12-27:

| Job | Without Nx |
| --- | --- |
| Order: Soufflé, the WebAssembly module, the browser files and the Node addon before the tests | `needs` |
| Checks side by side | dev-az0j4k. Each takes a slot, or none if it is `light` |
| Tests, lint, format and types | Direct commands, in four `dev.toml` files |
| Cache | Not replaced. CI runs its tests without it and does not keep it between runs. A local repeat without a change gets slower |
| Tests that a change affects | cargo-affected, called directly |
| Choice of the CI jobs, with `nx affected` | A script in mara |
| Release | `dev release`, in dev-922h16 |

## The files

The operator agreed to this layout on 2026-12-27. The commands come from the Nx targets of mara and were not run there, so options will change. `dev doctor` and `dev checks --plan` of 0.5.0 accept it together with the files of dev-922h16, tried on 2026-12-28.

dev-922h16 comes first. It adds `[release]` to the root and creates `packages/mara-npm/dev.toml` with the task `publish`. This issue keeps both and adds the tasks below. The other two files are new.

| File | Language | Tasks |
| --- | --- | --- |
| Root | Checks for the whole repository | `checks`, `format`, `lint-js`, `assumptions` |
| `crates` | Rust, with the tests in Node and in a browser | `checks`, `test`, `lint` and what the tests need |
| `packages/mara-npm` | JavaScript | `checks`, `types`, `test`, and `publish` from dev-922h16 |
| `souffle` | C++ | `native`, `wasm` |

```toml
# dev.toml, beside [release] from dev-922h16
format = 1

[task.checks]
needs = ["format", "lint-js", "assumptions"]

[task.format]
run = ["cargo fmt --check", "oxfmt --check ."]
weight = "light"

[task.lint-js]
run = "oxlint"
weight = "light"

[task.assumptions]
run = ["mara project validate", "zban check"]
weight = "light"
```

```toml
# crates/dev.toml
format = 1
affected_by = [
  "Cargo.toml", "Cargo.lock", "rust-toolchain.toml", ".config/**",
  "packages/mara-npm/lib/**", "packages/mara-npm/browser/**", "packages/mara-browser/**",
]

[task.checks]
needs = ["lint", "test"]

[task.lint]
run = "cargo clippy --workspace --all-targets"

[task.test]
needs = [{ project = "souffle", task = "native" }, "addon", "browser"]
run = ["cargo nextest run --workspace", "cargo test --doc"]

[task.test.variant.affected]
run = "cargo affected run"

[task.addon]
run = "cargo build -p mara-node"

[task.wasm]
run = "cargo build -p mara-wasm --target wasm32-unknown-unknown"

[task.browser]
needs = ["wasm", { project = "souffle", task = "wasm" }]
run = "node ../packages/mara-browser/copy-module.mjs"
```

```toml
# packages/mara-npm/dev.toml
format = 1
affected_by = [
  "package.json", "pnpm-lock.yaml", "tsconfig.base.json", ".config/nextest.toml",
  "scripts/**", ".github/**", "souffle/**", "crates/mara/tests/**",
]

[task.checks]
needs = ["types", "test"]

[task.types]
run = "tsc --noEmit --project tests/tsconfig.json"
weight = "light"

[task.test]
run = "vitest run"

# From dev-922h16
[task.publish]
extension = "npm"
args = ["{version}", "../../dist/npm"]
```

```toml
# souffle/dev.toml
format = 1

[task.native]
run = "./cached.sh native"

[task.wasm]
run = "./cached.sh wasm"
```

- `setup`, `doctor`, `build` and the variants `performance` and `evidence` are left out here, and mara keeps them.
- The crates stay in one piece, because they share one `Cargo.toml` and one build folder. Cargo works from `crates` and finds the workspace above it. `lint-js` and `format` cover the whole repository, so they stay at the root.
- The Node addon and the browser part are no projects of their own. The addon is the crate `mara-node`. `packages/mara-browser` has no tests and is not published alone, because its files go into `@convesoft/mara`. The tests of both are in `crates/mara/tests/hosts`, where Rust tests start Vitest. They use the Rust build, `packages/mara-npm` and `packages/mara-browser`.
- [x] Check both lists in `affected_by` against what the tests really read. They are a first guess
- The tasks of `souffle` are not called `build`, or `dev build` at the root would run them too.
- [x] The three scripts, two patches and the test of Soufflé move from `scripts/` to `souffle/`. About 25 files name them, such as workflows, tests and `packages/mara-browser/project.json`. Its cache depends on the text of the scripts, so expect one new build
- [x] Compare the time of `dev checks` before and after. Cargo lets one build at a time write to its folder, so `lint`, `addon` and the build of the tests partly wait for each other and hold their slots meanwhile

## Building the packages

`release.yml` still packs and checks the packages through Nx after dev-922h16: `mara-npm:pack-dispatcher`, `mara-npm:pack-native:release` and `mara-npm:verify-install`. The plan above does not cover them yet.

- [x] Give them tasks in `packages/mara-npm/dev.toml`, with the release builds that they need, or replace them with `dev npm pack` and `dev npm verify`
- [x] `publish` must not need the packing, because the job that publishes takes the tarballs that the earlier jobs verified

## Selecting tests

A variant `affected` of `test`, called as `dev test --changed --variant affected`, runs `cargo affected run`, with the options that mara needs (dev-yw30x7). By itself it selects by coverage and applies the path rules, which `Cargo.toml` of mara already has in its format. It runs every test without usable coverage, or after a change of `Cargo.lock`, a `Cargo.toml` or the compiler.

- [x] A path rule runs every test for files that coverage cannot see, such as fixtures and templates. Without a rule, such a change selects no test
- [x] `scripts/refresh-coverage-baseline.sh` and the nightly workflow collect with cargo-affected itself, and decide when `--diff` is enough. nx-rust also leaves the dependencies out of the instrumentation, which about halved the time of a collection in another repository. Measure whether mara needs that
- [x] Before the switch, both ways select tests for about 20 past changes. Each test that only nx-rust selects has an explanation
- [x] CI on `main` still runs every test

Not replaced: nx-rust also compares the version of Node and nextest and `TMPDIR` with those of the collection. The operator does not need that. They do not change which code a test runs, and the full run on `main` finds a test that they break.

No work for mara: it has no macro crate and no `.cargo/config.toml`, and its only `build.rs` is in the generated `workspace-hack`.

## Also

- [x] nx-rust writes one JUnit file for each crate. `scripts/test-evidence.mjs`, CI and the documentation read those, so they change to the report of nextest
- [x] Doctests run with `cargo test --doc`
- [x] The lists of cache inputs in `nx.json` and the manifests go away
- [x] The documents of mara and ADR-NX-WHERE-IT-COMPILES here describe the new way

Selection saves little on a developer machine: mara documents 28 to 88 seconds with it and 60 to 80 for all tests. CI is where it counts.

## Later

- ripple replaces cargo-affected when it is released. That changes the command, the rules and the scripts for collecting, and nothing in `dev`.
- ripple also uses Nx and nx-rust. After both have left, the operator decides whether nx-rust goes on.

## Summary of Changes

Merged in mara on 2026-12-28 as https://github.com/convesoft/mara/pull/443 (mara-0ksjt5 there). It did not wait for the real prerelease of dev-922h16, as the operator asked.

- mara has four `dev.toml` files, and no `nx.json`, no `project.json` of Nx and no dependency on Nx or nx-rust. Its own packing and its check of the installed packages are tasks in `packages/mara-npm`.
- `dev checks` takes 49 s. Before dev-922h16 it took 95 s, and after it 69 s without hits in the cache of Nx. mara reported these times.
- 1,107 tests in Rust and 219 in Vitest, as after dev-922h16.
- 20 past commits and 4 made-up edits compared the selection of tests. After new path rules for files that coverage cannot see, no miss is unexplained. For five commits, nx-rust selected more tests than read the changed files.
- mara keeps a small `RUSTC_WRAPPER` that leaves the dependencies out of the coverage. Without it, a trial took 122 s in place of 56 s.
- CI, the test coverage run and the dry run of the release passed on `main` at a8c25827.

Ruled out: calling `oxfmt`, `tsc` and others without `pnpm exec`, because `dev` adds no tool directory to `PATH`. A variant `evidence` of `test` at the root, because the root has no task `test`, so it is the task `evidence`.

ADR-NX-WHERE-IT-COMPILES now says that mara left Nx. Whether nx-rust goes on is open until ripple has left it too.
