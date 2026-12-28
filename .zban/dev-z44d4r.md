---
title: Run tasks across projects with --project, --root, cross-project needs and variant fallback
status: in-progress
type: feature
parent: dev-bx7y99
blocked_by:
  - dev-n0dnx5
  - dev-az0j4k
created_at: 2026-12-27T22:57:03Z
---

Goal: run tasks across all or selected projects of a monorepo side by side on top of PR #67, with cross-project needs and variant fallback.

Items: REQ-PROJECT-RUN, REQ-PROJECT-VARIANT, REQ-PROJECT-ARGUMENTS, REQ-PROJECT-CWD, REQ-PROJECT-NEEDS, ADR-PROJECT-ROOT.

- [ ] --project <name> (repeatable) and --root flags on task calls and --plan
- [ ] At root, run task in root (if declared) and every project that declares it; inside a project folder, run only that project
- [ ] Cross-project needs with { project = "name", task = "..." } and { root = true, task = "..." }, validated for missing projects, tasks, variants, cycles, chains and long_running
- [ ] Variant fallback across several projects: projects lacking the variant run the plain task; error if no project in the repository has the variant
- [ ] Task arguments refused when steps span several projects, listing the projects to choose from
- [ ] dev <task> --help works across projects
- [ ] Parallel execution and output labeling of project steps on top of PR #67
