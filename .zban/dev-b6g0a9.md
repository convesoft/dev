---
title: Move the machines from Berth to the queue of dev
status: draft
type: task
parent: dev-hk4ag9
blocked_by:
  - dev-ncnk2v
  - dev-rpw628
  - dev-ja9289
created_at: 2026-12-27T13:00:42Z
---

Goal: Berth is uninstalled on every machine of the operator, and the way through it is gone from `dev`.

Each step on a machine needs the yes of the operator.

- [ ] Each machine has the settings file and the hook
- [ ] Berth's hooks and program are removed
- [ ] `dev` no longer looks for Berth, and ADR-BERTH-FIRST is retired
