---
title: Run the daily commands of zban through dev
status: done
type: task
priority: high
parent: dev-xkd8qa
blocked_by:
  - dev-4jphbz
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-27T10:13:23Z
---

Goal: zban's daily commands give the same results through `dev`.

Ask the operator before changing the zban repository. Compare first with an untracked `dev.toml` in a separate worktree.

| Today | With `dev` |
| --- | --- |
| `cargo build --locked` | `dev build` |
| `cargo test --locked` | `dev test` |
| `cargo test --locked --test suite <name>::` | `dev test -- --test suite <name>::` |
| `pnpm run check` | `dev check` |
| `pnpm run check:assumptions` | `dev check --variant assumptions` |
| `pnpm run benchmark:cli` | `dev benchmark --variant cli` |
| `pnpm install --frozen-lockfile` | `dev setup` |

The Rust example in the documentation is not zban's configuration. zban uses `cargo test`, not nextest. Its assumptions check also validates the Mara schema and uses the Mara version in `node_modules`, which `pnpm run` puts on `PATH` and `dev` does not.

## Tasks

- [x] Agree on the list above with the operator
- [x] Compare exit status, output and test counts for a pass and for a failure of each command
- [x] Compare the time of `dev test` with the direct command
- [x] Interrupt a running test and a queued benchmark, and check that nothing keeps running
- [x] Ask the operator, then open the pull request in zban

## Done when

- [x] Every agreed command has a recorded comparison with no unexplained difference

## Comparison

With `dev` at 350591f in a clone of zban at d19dec7, on the development machine. The benchmark and the interruptions were compared before with an older build of `dev` and zban at 9a6cbc7.

| Command | Pass | Failure |
| --- | --- | --- |
| build | same | same, 101 with a type error |
| test | same: 65, 1 and 168 passed | same, 101 with a type error |
| test of `relations::` | same, 13 passed | same, 101 with 13 passed and 1 failed |
| check | same | same, 1 with a badly formatted function |
| check, assumptions | same | same, 1 with a broken `.zban/config.toml` |
| setup | same | same, 1 with a lockfile that does not match |
| verify, cli (new in zban) | same | same, 2 with a program that does not exist |
| benchmark, cli | same tables, times differ | not compared |

Compared are the exit status, the lines of output without times and temporary paths, and the test counts. The only other difference: Cargo prints `Compiling` or `Checking` in the first of two runs.

- **Time:** eight runs each in turn, with the machine reserved: `cargo test` median 9.04 s (8.99 to 10.07), `dev test` 9.41 s (8.98 to 10.88). `dev` alone adds 1.2 ms to a command that does nothing. So the rest is the spread of the tests.
- **Interruption of a test:** Ctrl-C leaves nothing running in either form. After SIGTERM, plain `cargo test` leaves the test and its child running, `dev test` nothing.
- **Interruption of a queued benchmark:** nothing keeps running.

The pull request in zban waits. The operator approved it, but a branch there now moves zban from Rust to Blood and changes most of these commands. After it is merged, write `dev.toml` for the new commands and compare them again. The version for the Rust layout:

```toml
format = 1

[setup]
run = "pnpm install --frozen-lockfile"

[task.build]
run = "cargo build --locked"
weight = "light"

[task.test]
run = "cargo test --locked"
weight = "light"

[task.check]
run = ["cargo fmt --all -- --check", "cargo clippy --locked --all-targets -- -D warnings"]
weight = "light"

[task.check.variant.assumptions]
run = ["zban check", "node_modules/.bin/mara --no-daemon schema validate", "node_modules/.bin/mara --no-daemon project validate"]

[task.benchmark.variant.cli]
run = "node bench/cli.mjs"
weight = "exclusive"

[task.verify.variant.cli]
run = "node reference/cli.mjs"
```

The commands on the Blood branch of zban, settled apart from review findings: setup is `pnpm install --frozen-lockfile`, `scripts/blood pkg fetch` and `rustup toolchain install`, build is `scripts/blood build`, test is `scripts/test.sh`. Check, assumptions, benchmark and the three `verify` commands (contracts, cli, guards) are scripts in `package.json`.

## Summary of Changes

zban #136 is merged: `dev.toml` replaces `t3.json`, for the commands of the Blood port. Each of the seven old commands and the build gave the same exit status, results and test counts through `dev`, for a pass and for a failure. `dev checks` passed with 167 Blood tests, 117 Rust tests and 32 contracts. All 47 guards were caught, in three calls side by side. The call of `dev verify guards` without a pattern was not run in full.

Found there: a relative path in an argument starts from the repository root and not from the directory of the caller. `docs/command-line.mara.md` says so now.
