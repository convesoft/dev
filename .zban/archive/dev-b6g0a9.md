---
title: Move the machines from Berth to the queue of dev
status: done
type: task
parent: dev-hk4ag9
blocked_by:
  - dev-ncnk2v
created_at: 2026-12-27T13:00:42Z
closed_at: 2026-12-27T14:27:13Z
---

Goal: Berth is uninstalled on every machine of the operator, and their tasks share the queue of `dev`. The two queues do not see each other (ADR-OWN-QUEUE), so a machine changes over in one step.

Each step on a machine needs the yes of the operator.

- [x] Each machine gets the settings file and the new version of `dev` in one step
- [x] Then Berth's hooks and program are removed
- [x] `dev status` shows the tasks of each machine

Berth has no rule for two tasks of one repository either, so this does not wait for dev-ja9289. It comes after 0.4.0.

## Summary of Changes

The operator agreed on 2026-12-27, after seeing the steps. Each of the three machines got the settings file and 0.4.0 while Berth's queue was empty. A command with `dev exec` then ran in its scope with the slot, the environment and all three memory limits of the settings, and `dev status` showed it. After that, `berth uninstall` removed the program and its hooks. The settings files of the agents are valid and name Berth no more. The instructions of the agents now tell them to use the tasks of `dev` or `dev exec`, because the hook is deferred (dev-rpw628).
