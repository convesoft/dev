---
title: Run queued tasks in systemd scopes
status: todo
type: feature
parent: dev-hk4ag9
blocked_by:
  - dev-6ccztx
created_at: 2026-12-27T13:00:42Z
---

Goal: the memory ceilings and CPU weights of the settings file hold for tasks that `dev` queues itself.

Items: REQ-SCOPE-FAILURE, REQ-SLICE-LIMITS, ADR-MACHINE-SETTINGS.

While Berth and `dev` both run on a machine, each has a slice with its own ceilings.
