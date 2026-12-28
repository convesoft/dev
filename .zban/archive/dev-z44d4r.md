---
title: Run tasks across projects with --project, --root, cross-project needs and variant fallback
status: done
type: feature
parent: dev-bx7y99
blocked_by:
  - dev-n0dnx5
  - dev-az0j4k
created_at: 2026-12-27T22:57:03Z
closed_at: 2026-12-28T00:21:09Z
---

Goal: run tasks across all or selected projects of a monorepo side by side on top of PR #67, with cross-project needs and variant fallback.

Items: REQ-PROJECT-RUN, REQ-PROJECT-VARIANT, REQ-PROJECT-ARGUMENTS, REQ-PROJECT-CWD, REQ-PROJECT-NEEDS (accepted with --changed in dev-sxh41p), ADR-PROJECT-ROOT.

- [x] --project <name> (repeatable) and --root flags on task calls and --plan
- [x] At root, run task in root (if declared) and every project that declares it; inside a project folder, run only that project
- [x] Cross-project needs with { project = "name", task = "..." } and { root = true, task = "..." }, validated for missing projects, tasks, variants, cycles, chains and long_running
- [x] Variant fallback across several projects: projects lacking the variant run the plain task; error if no project in the repository has the variant
- [x] Task arguments refused when steps span several projects, listing the projects to choose from
- [x] dev <task> --help works across projects (including explicit --project/--root and variant-only tasks)
- [x] Parallel execution and output labeling of project steps on top of PR #67

Proof:
- `dev check`: ok (0 lint findings)
- `dev check --variant assumptions`: valid (0 errors, 0 warnings)
- `blood test`: 181 passed, 0 failed
- `dev test test_project_run test_projects test_extensions test_list test_setup test_release`: 106/106 passed (after fixing test fixture in test_project_run; 7/7 in test_project_run)
- `dev test test_parallel`: 59/59 passed

Tried/ruled-out:
- Kept `REQ-PROJECT-NEEDS` as Draft in this PR and accept it in `dev-sxh41p` because its third sentence ("If that other project is affected, so is this one") requires `--changed`.
- Shared `load_reachable` helper across `load_scope`, `load_for_call`, and `load_root` so every command validates reachable cross-project `needs` (including root `needs`) while still ignoring unrelated broken siblings.
