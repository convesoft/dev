---
title: Move the machines from Berth to the queue of dev
status: draft
type: task
parent: dev-hk4ag9
blocked_by:
  - dev-ncnk2v
created_at: 2026-12-27T13:00:42Z
---

Goal: Berth is uninstalled on every machine of the operator, and their tasks share the queue of `dev`. The two queues do not see each other (ADR-OWN-QUEUE), so a machine changes over in one step.

Each step on a machine needs the yes of the operator.

- [ ] Each machine gets the settings file and the new version of `dev` in one step
- [ ] Then Berth's hooks and program are removed
- [ ] `dev status` shows the tasks of each machine

Berth has no rule for two tasks of one repository either, so this does not wait for dev-ja9289. It comes after 0.4.0.
