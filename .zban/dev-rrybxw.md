---
title: Reuse task results and merge reviewed changes in local batches
status: draft
type: epic
related:
  - dev-bx7y99
created_at: 2027-01-01T20:43:26Z
---

Trusted workers submit one independently reviewed Conventional Commit with `dev merge`. Linked worktrees share successful task results. The queue checks the combined code and publishes exactly what passed. CI verifies the newest tip of `main` and keeps the last green revision visible.

This is a plan. The existing pull request, review, branch, and release rules stay in force. The pilot uses disposable repositories. Outside contributions keep the pull request path.

## Decisions for the pilot

- Build one local cache for checks, test reports, and binaries. Extensions describe inputs and outputs. Try Blood first. Run tasks whose inputs remain unknown.
- Use the built-in `dev verify` for the queue and external pull requests. `dev verify --full` includes the additional checks on `main`. `--fresh` ignores earlier results.
- Collect submissions until the first uncached check gets a machine slot. Use one merge commit per batch. A red tip can receive a fix that passes the merge checks.
- Keep CI results and release artifacts tied to the exact commit that produced them.

## How to work through the issues

Each child covers one independently reviewable change. Start unblocked children from current `main` after activation. Start each successor after its blockers merge. The graph lists direct blockers. Each change owns its named files, corresponding tests, and Mara entries.

The new Mara IDs in the children are proposals. Settle the relevant items before coding. Have the operator review command names, configuration, output, and workflow changes before merging them. Follow the repository's independent review rules for code.

For each check, record the command, revision, and result. Run the same bounded workload on the base first. For a new command, compare with the equivalent existing tasks or Git operations. Use the work counts in each issue to detect extra executions. Run `dev checks` on the final candidate.

## Landing order

| Issue | Change | Waits for |
| --- | --- | --- |
| dev-hyb8v7 | Define when dev may reuse a task result | None |
| dev-vxpwsn | Run standard and full checks with dev verify | None |
| dev-jkfgaf | Let extensions describe task inputs and outputs | dev-hyb8v7 |
| dev-36ykbq | Reuse matching successful checks across linked worktrees | dev-jkfgaf |
| dev-7rvfjb | Restore binaries and reports before dependent tasks start | dev-36ykbq |
| dev-hwapa1 | Bound the local task cache without interrupting readers | dev-7rvfjb |
| dev-71z2kc | Show which checks dev verify will reuse and allow a fresh run | dev-vxpwsn, dev-7rvfjb |
| dev-dp5cbn | Describe Blood builds, checks, and tests with dev-blood | dev-jkfgaf |
| dev-rf9n9q | Prove that a Blood change rebuilds only the affected programs | dev-dp5cbn, dev-7rvfjb |
| dev-rqc53s | Construct one isolated Git merge commit for a batch | None |
| dev-c96h2g | Verify and publish the exact merge candidate against its expected base | dev-rqc53s, dev-71z2kc |
| dev-wvcd08 | Queue reviewed commits across linked worktrees and show their status | dev-c96h2g |
| dev-ygk6b2 | Keep a merge batch open until the first heavy check gets a slot | dev-wvcd08 |
| dev-54farv | Isolate conflicts and failing submissions without blocking unrelated work | dev-ygk6b2 |
| dev-rfjyyn | Run standard checks on pull requests and full checks on main | dev-rf9n9q, dev-71z2kc |
| dev-xtqk8z | Check the latest main tip and report the last green revision | dev-rfjyyn |
| dev-q5vp2f | Prove the cache and merge queue together on a disposable remote | dev-54farv, dev-hwapa1, dev-xtqk8z |
| dev-vnjc7g | Adopt dev merge for trusted changes after owner approval | dev-q5vp2f |

The first independent changes are the cache decision, the verification command, and Git candidate construction. Cache storage and the Blood extension can proceed in parallel once the extension interface is settled. The CI and queue branches meet in dev-q5vp2f. Keep dev-vnjc7g in draft until the owner approves adoption.

## Optional investigations

dev-sngnz1 explores file tracing if the pilot finds repeated work that extensions cannot describe. dev-evkep4 measures contention across clones. Neither blocks the pilot or adoption.
