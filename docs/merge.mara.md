# Merging

`dev merge` checks one reviewed commit together with the newest shared branch, and publishes exactly the commit that passed. Use it where trusted people and agents may push to that branch. Contributions from others keep the pull request.

```toml
[verify]
checks = ["check", "test"]

[merge]
branch = "main"
```

```sh
dev merge --plan   # shows what would run
dev merge          # checks, then publishes
```

---

<a id="01MBBGPXPRY1QC9W9NE62ZQYKH"></a>

### Merge only where the repository asks for it

| Type | Requirement |
| --- | --- |
| ID | REQ-MERGE-OPT-IN |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

`dev merge` needs `[merge]` with a `branch` in the root `dev.toml`, and a `[verify]` section whose standard checks run at least one command. Otherwise it fails before it contacts the remote. `branch` is the name of one branch, without `refs/heads/`. The remote is `origin`, or the only one. It must have one address to push to.

If your repository already has a task named `merge`, rename it and update references to it. Older versions of `dev` refuse the section `[merge]`.

---

<a id="01MBBGPXPRRGCYEE51Q9VEEV23"></a>

### Preview a merge without changing anything shared

| Type | Requirement |
| --- | --- |
| ID | REQ-MERGE-PLAN |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |
| Derives from | [REQ-VERIFY-PLAN](command-line.mara.md#01MB9GH6CPQ97KF9517YQ99FF1) |

`dev merge --plan` fetches the newest commit of the branch and builds the same [merge candidate](setup.mara.md) as a merge. It names the commit, the branch and its newest commit, and shows the plan of `dev verify` for the candidate. It then removes the candidate. It runs no task, no setup and no check, and updates neither the remote nor a local branch. A conflict or an invalid `dev.toml` in the candidate fails the preview as it would fail the merge.

---

<a id="01MBBGPXPR5FMNGVMTDXZ1QT9V"></a>

### Publish exactly the commit that passed

| Type | Requirement |
| --- | --- |
| ID | REQ-MERGE-PUBLISH |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |
| Derives from | [REQ-MERGE-CANDIDATE](setup.mara.md#01MB9GK91BZG30F0F9D903VR84) |

`dev merge` submits `HEAD`. By calling it, you confirm that this commit was reviewed. The working tree must be clean, also of untracked files. The commit must have one parent, which is in the branch.

`dev` fetches the newest commit of the branch and builds the candidate in a worktree of its own. It runs `dev setup` there if the repository has one, and then `dev verify`. If a check fails, or changes a tracked file or the checked-out commit, nothing is published. The same holds if the combined `dev.toml` no longer names this branch in `[merge]`. The remote update succeeds only if the branch is still at the commit that the candidate was built on. So the published commit is the tested one, and history is never rewritten. Git hooks do not run.

If the branch has moved meanwhile, `dev` starts again from the new commit, five times at most. After each update, it asks the remote which commit the branch has. It prints the published commit only if the branch contains it. If the remote refuses the update, `dev` shows its reason and exits with 1. If nobody can tell whether the update arrived, it says so and exits with 1. Run the same command again: a commit that the branch already contains counts as merged, and nothing runs.

The update goes to the address that `dev` fetched from, whatever Git's `insteadOf` and `pushInsteadOf` say about it. Git never asks for a password.

A signal ends the merge and every program that it started. `dev` first runs `dev cleanup` in the candidate, unless the signal came before setup and the checks, and removes the candidate. After a signal during the update, the outcome is unknown, and `dev` says so. If it cannot remove the candidate, it names the folder.

## Decisions

---

<a id="01MBBGPXPRQSWDEHMRQ5J5DX64"></a>

### Leave the merge queue to dev and the rules to the remote

| Type | Decision |
| --- | --- |
| ID | ADR-MERGE-DIRECT |
| Status | Accepted |
| Justifies | [REQ-MERGE-PUBLISH](#01MBBGPXPR5FMNGVMTDXZ1QT9V) |

`dev merge` trusts its caller about the review, and the remote about who may push. Rejected: asking GitHub for a review, because `dev` works with every Git remote. Rejected: merging wherever `[verify]` exists, because one wrong word would then publish to a shared branch.
