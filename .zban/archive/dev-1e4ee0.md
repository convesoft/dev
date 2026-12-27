---
title: "Version 0.2: use dev in every repository"
status: done
type: epic
priority: high
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-27T10:24:31Z
---

Goal: mara, nx-rust and berth use `dev` too, agent skills read commands from `dev`, and `t3.json` holds only worktree hooks.

Items: REQ-AFFECTED-CHANGES, REQ-AFFECTED-COMMAND, REQ-AFFECTED-REPOSITORY, REQ-PLAN, REQ-LONG-RUNNING, REQ-CLEANUP, REQ-DOCTOR, ADR-HOOKS-ONLY.

## Decided

- Agents read `dev list --json`, so only `dev` parses the file.
- The default branch is the one that the remote names. Without it, `dev` asks for `--base`.
- Tasks use `--plan`. Version 0.3 decides the name for releases.

The last task of 0.1 is the pull request in zban, which waits for its move to Blood. The operator asked to go on with this version meanwhile.

## Trial in three repositories

2026-12-27, with `dev` 0.1 in scratch worktrees of berth (f6dd635), nx-rust (9ff2549) and mara (5202e58). Every command that finished in both forms gave the same exit status and test counts, for a pass and for a failure. No defect of `dev` was found. After an interruption nothing kept running, except Mara's test daemons, which detach themselves in both forms.

Not compared: `dev setup` with the direct commands, Mara's performance test and `test:affected`, and a real terminal.

What to know when these repositories get their `dev.toml`:

- **berth:** all commands fit, `test` is `cargo nextest run --locked --no-fail-fast`. Four tests need `sccache`.
- **nx-rust:** `test` is `pnpm nx test nx-rust --output-style=static -- {args}`, so arguments reach Vitest. Options of Nx have no place there and need a variant. 26 tests fail there without `dev` too.
- **mara:** `build`, `test` and `check` need `NX_DAEMON=false` and `NX_USE_LOCAL=true`. `test:affected` ignores `--projects`. An interrupted test leaves daemons behind.
- Steps for reports with `>` or `$(...)` need a script, because `dev` starts no shell.

## Summary of Changes

Released as 0.2.0 and 0.2.1. ripple is left for later: dev-mzw8fr.
