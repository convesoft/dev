---
title: Build a CI job matrix from the plan
status: draft
type: feature
priority: deferred
related:
  - dev-1e4ee0
created_at: 2026-12-26T21:57:15Z
---

Build this only when it is needed.

Trigger: a CI workflow would use it.

Items: REQ-PLAN, ADR-ONE-PLANNER.

`dev checks --affected --plan --json` prints the steps that become jobs. `dev` does not generate the workflow (ADR-SCOPE).
