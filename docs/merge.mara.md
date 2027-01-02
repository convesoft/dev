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

---

<a id="01MBBMDENANEXPK0VAQH4YDNCB"></a>

### Merge the waiting commits of one clone together

| Type | Requirement |
| --- | --- |
| ID | REQ-MERGE-QUEUE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |
| Derives from | [REQ-MERGE-PUBLISH](#01MBBGPXPR5FMNGVMTDXZ1QT9V) |

All worktrees of one clone share one merge queue. Separate clones have separate queues. `dev merge` enters the commit that `HEAD` names at that moment, so the worktree can go on to other work.

The call that came first publishes. It takes all commits that wait for the same branch at the same address, in the order of arrival, and checks and publishes them as one candidate. Each call in a batch prints the same published commit, and the messages of the checks appear only in the call that publishes. If the remote refuses the update or its outcome is unknown, each call says so and exits with 1.

One bad commit stops no other, as [REQ-MERGE-FAILURE](#01MBBQHPJAMFEQNQPT1T7M09FK) says. No branch or file of a caller changes.

A waiting call holds no slot of the machine. `dev merge` therefore refuses to start inside a command that holds one, such as `dev exec dev merge`, or inside a check of its own queue. The queue is in `$DEV_RUNTIME_DIR/merge`, or in `$XDG_RUNTIME_DIR/dev/merge` without that variable. Without either, `dev merge` fails. It also fails, and publishes nothing for its caller, if a file of the queue is lost before the batch is made or cannot be read.

---

<a id="01MBBP193GT21HQKNEH62GZVP8"></a>

### Let commits join until the first heavy check starts

| Type | Requirement |
| --- | --- |
| ID | REQ-MERGE-BATCH |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |
| Derives from | [REQ-MERGE-QUEUE](#01MBBMDENANEXPK0VAQH4YDNCB) |

A batch is open until the first command of a `shared` or `exclusive` task in `dev verify` starts. A task whose pass is reused does not start one, and a `dev` that a task calls itself does not count. If a commit arrives while such a command waits for a slot or is about to start, `dev` builds the candidate again with that commit and repeats `dev setup` and `dev verify`. Results that still fit come from the cache. If a call in the batch ends before then, its commit leaves the batch in the same way. No command that runs is stopped for this.

The new candidate keeps the place in the queue for slots, and holds no slot meanwhile. Once such a command starts, the batch is closed: later commits wait for the next batch, also when the branch moves or another command waits. If no task needs a slot, commits that arrive after the candidate was built wait too. `dev` never waits for more commits.

---

<a id="01MBBQHPJAMFEQNQPT1T7M09FK"></a>

### Find the commit that fails and publish the others

| Type | Requirement |
| --- | --- |
| ID | REQ-MERGE-FAILURE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |
| Derives from | [REQ-MERGE-QUEUE](#01MBBMDENANEXPK0VAQH4YDNCB) |

If a batch of several commits does not pass, `dev` splits it in two halves, in the order of arrival, and checks each half in the same way. A half that passes is published, and the next one is checked on top of it. A commit that fails alone is not published, and its own call shows the output of the checks. Commits that arrive later stay out of these halves.

A commit that conflicts with an earlier one of its batch, or needs one that is not published yet, waits until the earlier ones have a result. The batch goes on without it. If it conflicts with the branch itself, its own call says so and names the files.

If `dev setup` fails or the candidate cannot be made for another reason than a commit, nothing is split or repeated. Every call of the batch says so and fails, and nothing is published.

---

<a id="01MBBMDENBNC4QM1TGWCW3CC2S"></a>

### Lose no commit when a merge call ends early

| Type | Requirement |
| --- | --- |
| ID | REQ-MERGE-RECOVERY |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |
| Derives from | [REQ-MERGE-QUEUE](#01MBBMDENANEXPK0VAQH4YDNCB) |

However a waiting call ends, its commit leaves the queue. A commit that is already in a closed batch stays in it, so the batch goes on. The call then says that the commit may still be published.

If the publishing call ends early, the next call takes over. It first asks the remote. If the branch contains its commit, nothing runs again, and it prints the commit that the earlier call published. Otherwise it starts a new batch. It also removes the candidates that killed calls left behind. After the last call, no process of `dev` remains. Only a call that was killed cannot stop its programs: its checks may run to their end, and an update that it already sent may still arrive. The remote takes that update only if the branch has not moved, so it never undoes another one.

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

---

<a id="01MBBMDENBHFJ7MHDYFW6AQ6NG"></a>

### Let the first waiting call publish

| Type | Decision |
| --- | --- |
| ID | ADR-MERGE-FIRST-PUBLISHES |
| Status | Accepted |
| Justifies | [REQ-MERGE-QUEUE](#01MBBMDENANEXPK0VAQH4YDNCB) |

The first call in the queue does the work for all, and the kernel removes its place however it ends. So there is always one publisher, and nobody has to choose a new one. Rejected: a service that publishes, because of [ADR-NO-DAEMON](decisions.mara.md#01MAT5N01P50WRY7Z6RS67ECQZ). Rejected: a queue in the Git directory, because `dev status` could not find those of other clones.

---

<a id="01MBBP193G2ZKC7G74JAZ9CCE4"></a>

### Build again instead of waiting for more commits

| Type | Decision |
| --- | --- |
| ID | ADR-MERGE-REBUILDS |
| Status | Accepted |
| Justifies | [REQ-MERGE-BATCH](#01MBBP193GT21HQKNEH62GZVP8) |

The time in the queue for slots is free, so that is when a batch grows. A check that finds a new commit ends, and `dev` builds the candidate again. Each caller has one commit in the queue, so this ends. Rejected: a timer, because it delays every merge. Rejected: keeping the slot while building again, because others could use it.
