---
title: "Version 0.4: replace Berth with a built-in queue"
status: draft
type: epic
priority: deferred
blocked_by:
  - dev-kxj5m7
created_at: 2026-12-26T21:57:15Z
---

Goal: Berth is uninstalled, and heavy work still shares the machine safely.

Items: REQ-TASK-SLOTS, REQ-QUEUE-ORDER, REQ-QUEUE-FAILURE, REQ-NESTED-SLOT, REQ-SLOT-RELEASE, REQ-WAIT-SIGNALS, REQ-SCOPE-FAILURE, REQ-SLICE-LIMITS, REQ-MACHINE-LIMITS, REQ-STATUS, REQ-GUARD-REFUSE, REQ-GUARD-OPEN, ADR-GUARD-REFUSES.

These requirements restate Berth's contracts as of 2026-12-26. Compare them with `docs/execution.mara.md` in the Berth repository when the version starts. Split this issue then.

## Open questions

- Berth also sets a shared sccache wrapper, `--no-cache`, `CARGO_BUILD_JOBS` from its machine file, and memory ceilings per project. The draft names only order, wait limits, scopes and memory limits. Which of the others does `dev` keep?
- How do machines move over? While Berth and `dev` both grant slots, the machine can run twice the intended load.
- Which agents get the refusing hook, and what installs it? Berth has hooks for Claude Code, Codex and Antigravity.
