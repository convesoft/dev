# Setup

`dev setup` prepares a checkout or worktree. `dev cleanup` undoes what setup created outside the checkout.

```toml
[setup]
run = "pnpm install --frozen-lockfile"
cleanup = "scripts/cleanup.sh"
```

`env` in `[setup]` sets [variables](configuration.mara.md#01MAV7N4APG74GGX5KRX6Z1ZKV) for these commands. Setup commands must be safe to repeat. They can copy build outputs from the main checkout.

In a project that uses T3 Code, `t3.json` keeps only the worktree hooks. Add the second one if the project has a cleanup command:

```json
{
	"scripts": [
		{ "name": "Set up worktree", "command": "dev setup", "icon": "configure", "runOnWorktreeCreate": true, "async": false },
		{ "name": "Clean up worktree", "command": "dev cleanup", "icon": "configure", "runOnSettle": true }
	]
}
```

## Requirements

---

<a id="01MAT5N01PH6XKQECHYM0AHBB5"></a>

### Run the declared setup commands

| Type | Requirement |
| --- | --- |
| ID | REQ-SETUP |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev setup` runs the commands in `[setup] run`, in order, and stops at the first failure with the status of that command. They start in the directory of `dev.toml` and never wait in the queue.

Without `[setup] run`, `dev setup` says that there is nothing to do and succeeds, so one worktree hook works in every repository. It takes no arguments and no variants.

---

<a id="01MAT5N01P31F7JKZTVAWJ47T7"></a>

### Tell setup where the main checkout is

| Type | Requirement |
| --- | --- |
| ID | REQ-SETUP-MAIN-CHECKOUT |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

Setup commands get the path of the repository's main checkout in `DEV_MAIN_CHECKOUT`. The path is absolute. In the main checkout, it is the path of that checkout itself.

`dev` asks `git` for the path, and passes it only if that checkout leads back to the same repository. Variables of a surrounding Git hook, such as `GIT_DIR`, do not change the answer.

The variable is empty outside a Git repository, and if the repository has no main checkout or does not name it. Examples are a bare repository with worktrees, and a worktree of a repository made with `--separate-git-dir` without `core.worktree`.

`dev setup` stops with status 2 before it starts a command if:

- there is a `.git`, but `git` is missing or refuses to read the repository. The message of Git is shown.
- the repository that a linked worktree points to does not list that worktree. This happens if another repository took the place of the main checkout, or if the worktree was moved without `git worktree move`.

---

<a id="01MAT5N01P254BB33MRZKAZW4R"></a>

### Run the declared cleanup command

| Type | Requirement |
| --- | --- |
| ID | REQ-CLEANUP |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev cleanup` runs the commands in `[setup] cleanup` under the rules of `dev setup`: in order, up to the first failure, in the directory of `dev.toml`, without waiting in the queue, and with `DEV_MAIN_CHECKOUT`.

Without `[setup] cleanup`, it says that there is nothing to do and succeeds. A `[setup]` section can have `cleanup` without `run`.

---

<a id="01MB9GK91BZG30F0F9D903VR84"></a>

### Assemble a merge candidate in a detached worktree

| Type | Requirement |
| --- | --- |
| ID | REQ-MERGE-CANDIDATE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

Given a base commit ID and reviewed commit IDs in queue order, build one merge commit. Its first parent is the base. Each remaining parent is an original reviewed commit, in order, even if its branch has since moved. Ignore repeated IDs and ancestors of the base. If none remain, there is nothing to merge. Each new submission must have exactly one parent already reachable from the base.

Check out the result and its recorded submodule revisions in a detached worktree. Leave the local branches, other worktrees, their indexes and the remote unchanged. Report conflicting paths on failure. Remove the candidate worktree after use or if construction fails.

## Decisions

---

<a id="01MAT5N01PBQ3ZWNVHS0MJ9S0V"></a>

### Keep only worktree hooks in t3.json

| Type | Decision |
| --- | --- |
| ID | ADR-HOOKS-ONLY |
| Status | Accepted |
| Justifies | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

Agents and workflows read a repository's commands from `dev list --json`. `t3.json` keeps the worktree hooks. `AGENTS.md` keeps only what `dev` cannot know. Non-goal: review policy, delegation and hand-in rules, which stay in the agents' own instructions.
