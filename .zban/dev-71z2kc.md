---
title: Show which checks dev verify will reuse and allow a fresh run
status: todo
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-vxpwsn
  - dev-7rvfjb
created_at: 2027-01-01T20:45:37Z
---

Explain each hit or miss in the plan and the actual run. Show the original run for reused reports. `--fresh` bypasses reuse for all selected tasks and prerequisites. `--full` controls selection independently.

Propose REQ-VERIFY-FRESH and extend REQ-VERIFY-PLAN under ADR-ONE-PLANNER.

- [ ] Wait for dev-vxpwsn, dev-7rvfjb. Work in `dev/call.blood`, `dev/preview.blood`, `dev/help.blood`, `dev/main.blood`.
- [ ] Show a reason for each rerun, including changed input, missing output, unsupported task, and `--fresh`.
- [ ] **Unit.** Extend `test_verify` for all flag combinations, missing outputs, unknown inputs, stale entries, and a cache change between preview and execution. Keep environment values out of diagnostics.
- [ ] **Live.** Run `dev test test_verify test_cache_outputs`. Compare warm `dev verify --plan` with execution, then run `dev verify --full --fresh` and confirm all selected tasks execute.
- [ ] **Work count.** Use task counters. Preview writes zero outputs, a fully warm run starts zero eligible commands, and a fresh run starts each selected command once.
