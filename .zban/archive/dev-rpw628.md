---
title: Refuse direct commands of agents
status: done
type: feature
parent: dev-hk4ag9
created_at: 2026-12-27T13:00:42Z
closed_at: 2026-12-27T13:09:56Z
---

Goal: an agent that calls a heavy command directly is told which call of `dev` to use.

Items: REQ-GUARD-REFUSE, REQ-GUARD-OPEN, ADR-GUARD-REFUSES.

It covers Claude Code, Codex and Antigravity, as Berth does.

## Summary of Changes

- `[guard] refuse` in `dev.toml`. The name `hook` is now reserved for tasks.
- `dev hook claude|codex|antigravity` reads the event of a shell command and refuses a listed one with the closest call of `dev`. Whatever fails, it exits 0 without output.
- `dev hook install` and `dev hook uninstall`, with `--dry-run` (REQ-GUARD-INSTALL). They change the text in place, so all other bytes stay.

Proof: `scripts/test.sh` (312 tests, 0 without a pass), `scripts/check.sh` and `scripts/check-assumptions.sh` pass. The views `verification-changes` and `test-changes` show no loss against `main`. 100 calls of the hook took 0.05 s.

Decided:

- An entry matches the first words of a command, not words further on, so that a refusal is easy to predict.
- `dev` does not write the trust entry of Codex. Its hash comes from Codex alone, so `install` names the step `/hooks` instead.
- A program from npm installs its command on `PATH`, because the path of the program holds its version. Under npx, `install` stops.
- Command substitutions are read, because skipping them needs the same reader. Backquotes, here-documents, `eval` and `xargs` are not.

Not verified: a refusal inside a running Claude Code, Codex or Antigravity. The formats follow Berth, which was tested with all three.
