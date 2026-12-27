---
title: Refuse direct commands of agents
status: draft
type: feature
priority: deferred
created_at: 2026-12-27T13:00:42Z
---

Goal: an agent that calls a heavy command directly is told which call of `dev` to use.

Items: REQ-GUARD-REFUSE, REQ-GUARD-OPEN, ADR-GUARD-REFUSES.

It covers Claude Code, Codex and Antigravity, as Berth does.

## Deferred

The operator deferred this on 2026-12-27. Trigger: agents often start heavy commands directly in repositories that have `dev`. Until then, `AGENTS.md` of each repository tells them to use `dev`.

A finished version without an independent review is on the branch `feat/guard-hook` at 620fff6, pull request 7. It has the hook for the three agents, `dev hook install` and `uninstall`, and tests. Known limits: nobody has seen a refusal inside a running agent, and a `dev.toml` with `[guard]` does not load in an older `dev`.

In the two weeks before, the agents of one kind on one machine started about 1,700 heavy commands directly. Most of those repositories had no `dev` yet, so the number says little about the need.
