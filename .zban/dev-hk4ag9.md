---
title: "Version 0.4: replace Berth with a built-in queue"
status: in-progress
type: epic
created_at: 2026-12-26T21:57:15Z
---

Goal: Berth is uninstalled, and heavy work still shares the machine safely.

Items: REQ-TASK-SLOTS, REQ-QUEUE-ORDER, REQ-QUEUE-FAILURE, REQ-NESTED-SLOT, REQ-SLOT-RELEASE, REQ-WAIT-SIGNALS, REQ-SCOPE-FAILURE, REQ-SLICE-LIMITS, REQ-MACHINE-LIMITS, REQ-STATUS, REQ-GUARD-REFUSE, REQ-GUARD-OPEN, ADR-GUARD-REFUSES, ADR-SHARED-TICKETS, ADR-QUEUE-SWITCH, ADR-MACHINE-SETTINGS.

The operator decided on 2026-12-27 to build this beside the rest of 0.3, before zban has moved.

The requirements restate Berth's contracts. They were compared with `docs/execution.mara.md` in the Berth repository on 2026-12-27. Changes to code that starts or signals processes need `thermo-nuclear-review`.
