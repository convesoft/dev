---
title: "Version 0.4: replace Berth with a built-in queue"
status: done
type: epic
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-27T16:39:46Z
---

Goal: Berth is uninstalled, and heavy work still shares the machine safely.

Items: REQ-TASK-SLOTS, REQ-QUEUE-ORDER, REQ-QUEUE-FAILURE, REQ-NESTED-SLOT, REQ-SLOT-RELEASE, REQ-WAIT-SIGNALS, REQ-SCOPE-FAILURE, REQ-SLICE-LIMITS, REQ-MACHINE-LIMITS, REQ-STATUS, ADR-OWN-QUEUE, ADR-QUEUE-SWITCH, ADR-MACHINE-SETTINGS.

The operator decided on 2026-12-27 to build this beside the rest of 0.3, before zban has moved.

The operator decided on the same day that the queue has no dependency on Berth, so each machine changes over as a whole. The agent hook is no longer part of 0.4.

The requirements restate Berth's contracts. They were compared with `docs/execution.mara.md` in the Berth repository on 2026-12-27. Changes to code that starts or signals processes need `thermo-nuclear-review`.

## Summary of Changes

All 6 children are closed. The machines use the queue of `dev` 0.4.0 instead of Berth (dev-b6g0a9).
