---
title: Show which checks dev verify will reuse and allow a fresh run
status: done
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-vxpwsn
  - dev-7rvfjb
created_at: 2027-01-01T20:45:37Z
closed_at: 2027-01-02T13:14:19Z
---

Explain each hit or miss in the plan and the actual run. Show the original run for reused reports. `--fresh` bypasses reuse for all selected tasks and prerequisites. `--full` controls selection independently.

Propose REQ-VERIFY-FRESH and extend REQ-VERIFY-PLAN under ADR-ONE-PLANNER.

- [x] Wait for dev-vxpwsn, dev-7rvfjb. Work in `dev/call.blood`, `dev/preview.blood`, `dev/help.blood`, `dev/main.blood`.
- [x] Show a reason for each rerun, including changed input, missing output, unsupported task, and `--fresh`.
- [x] **Unit.** Extend `test_verify` for all flag combinations, missing outputs, unknown inputs, stale entries, and a cache change between preview and execution. Keep environment values out of diagnostics.
- [x] **Live.** Run `dev test test_verify test_cache_outputs`. Compare warm `dev verify --plan` with execution, then run `dev verify --full --fresh` and confirm all selected tasks execute.
- [x] **Work count.** Use task counters. Preview writes zero outputs, a fully warm run starts zero eligible commands, and a fresh run starts each selected command once.

## Summary of Changes

`dev verify --plan` shows for each step whether a run would reuse a pass, run the task and why, or decide after a prerequisite that runs or restores files first. The plan and the run find a pass with the same function. The plan asks the input helper, which earlier plans did not, and writes nothing. `--fresh` runs every selected step and replaces its stored pass. A run gives the same reasons as the plan.

`dev checks` passed. `test_verify_cache` compares plans with runs for all flag combinations, counts the started tasks, compares all files before and after a plan, and looks for a secret value in all output. The live part ran on that fixture with the real program, because this repository has no [verify] section and no extension tasks.

Changed and never seen inputs share the reason "no stored pass has these inputs": a record holds one fingerprint, so it cannot tell which input changed. A `dev` that a task calls itself does not inherit `--fresh`.

From the review of #133: a Blood test covers the overflow of sizes without real files, because ext4 refuses them.

At dc5cdd5, a reviewer found that Ctrl-C during a plan ended `dev` with a plain status 130, so a calling script went on, and that a plan promised reuse where a run could not restore: in a folder without write permission, and without the directory of copies. Both are fixed with tests, as is a Git directory that refuses changes. The check of the plan now stands beside `restore`.
