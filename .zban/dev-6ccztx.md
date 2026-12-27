---
title: Queue tasks without Berth
status: in-progress
type: feature
parent: dev-hk4ag9
created_at: 2026-12-27T13:00:42Z
---

Goal: a machine with `~/.config/dev/config.toml` queues tasks without the program Berth, in one queue with the calls of Berth that are still there.

Items: REQ-TASK-SLOTS, REQ-QUEUE-ORDER, REQ-QUEUE-FAILURE, REQ-NESTED-SLOT, REQ-SLOT-RELEASE, REQ-WAIT-SIGNALS, REQ-MACHINE-LIMITS, REQ-STATUS, ADR-SHARED-TICKETS, ADR-QUEUE-SWITCH, ADR-MACHINE-SETTINGS.

- [ ] Tickets, order, wait limits, nested calls and signals
- [ ] The settings file, with every key of ADR-MACHINE-SETTINGS read and checked
- [ ] `dev status`, also with `--json`
- [ ] A test in which the real Berth and `dev` share one queue
