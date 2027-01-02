---
title: Reuse matching successful checks across linked worktrees
status: in-progress
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-jkfgaf
created_at: 2027-01-01T20:45:37Z
---

Fingerprint the resolved invocation, effective inputs, tools, platform, and consumed prerequisite results. Handle file contents, modes, submodules, additions, and removals. Store successful output-free results with duration and origin. Leave tasks with outputs uncached until restoration works.

Propose REQ-CACHE-KEY and REQ-CACHE-PASS. Preserve REQ-TASK-ENV and REQ-NEEDS.

- [ ] Wait for dev-jkfgaf. Work in `dev/execute.blood`, `dev/parallel.blood`, new `dev/cache*.blood`.
- [ ] Report whether a task executed or reused a pass. Never write raw environment values into a reusable record.
- [ ] **Unit.** Add `test_cache` cases for changed arguments, focused versus full tests, environment, compiler, modes, and ignored inputs. Cover a file changing during execution, interrupted writes, and two concurrent writers. Unknown inputs, failures, and publishing never qualify.
- [ ] **Live.** Run `dev test test_cache` in two trusted linked worktrees. Reuse an identical pass across paths. Change one input and observe a fresh run. Confirm a separate clone or an external PR cannot supply a trusted pass.
- [ ] **Work count.** Count executions of the same check in both worktrees. Two ordinary runs on main become one execution and one hit. Each changed input causes exactly one new execution.
