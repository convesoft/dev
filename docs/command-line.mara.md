# Command line

| Command | What it does |
| --- | --- |
| `dev <task>` | Run a declared task |
| `dev <task> --project <name>` | Run a task in one [project](projects.mara.md) of a repository. Can be given several times |
| `dev <task> --root` | Run only the task of the repository itself, without those of its projects |
| `dev <task> --changed` | Run a task only in the projects that a change affects. `--base <revision>` compares with another branch than the default one |
| `dev exec <command>` | Run any command in the [queue](queue.mara.md) of this machine |
| `dev <name>` | Run the [extension](adapters.mara.md) `dev-<name>`, if no task has that name |
| `dev list` | Show tasks and variants |
| `dev status` | Show the [running and queued tasks](queue.mara.md) of this machine |
| `dev setup` | Prepare a checkout or worktree |
| `dev cleanup` | Undo what setup created outside the checkout |
| `dev doctor` | Validate `dev.toml` and the settings of the machine, and check the programs that `dev.toml` lists |
| `dev release plan` | Show the [next release](releases.mara.md) and every command that makes it. `--project` and `--root` select releases |
| `dev release apply` | Write the version that `dev release plan` shows. `--project` and `--root` select releases |
| `dev release publish` | Publish the version in the manifest, or finish a release that stopped. `--project` and `--root` select releases |
| `dev merge` | Check `HEAD` with the newest shared branch and [publish](merge.mara.md) the result. `--plan` shows what would run |
| `dev hook install` | Make agents call `dev` instead of the [commands that a repository refuses](queue.mara.md) |
| `dev hook uninstall` | Remove that hook |

This command does not exist yet. Its requirement is a draft:

| Planned command | What it will do |
| --- | --- |
| `dev init` | Write a starting `dev.toml` and the `t3.json` hooks |

Flags of `dev` come before `--`. Everything else belongs to the task.

```sh
dev test slots
dev test -- --nocapture
dev build --variant release
dev checks --plan --json
```

`dev` passes arguments on unchanged, and the task's own command decides what they mean. `cargo nextest run`, for example, takes a part of a test's name and not the path of a file.

A root task runs in the repository root, and a project task runs in its project folder (unless `cwd` names another directory), even if you call `dev` from another directory. So write a relative path from that directory, or an absolute one.

## Requirements

---

<a id="01MAT5N01PHAXGHB8HMZHZTC7Y"></a>

### Run a declared task by name

| Type | Requirement |
| --- | --- |
| ID | REQ-RUN-TASK |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev <task>` runs the task that `dev.toml` declares under that name. An undeclared name starts nothing in the repository. It runs an [extension](adapters.mara.md) if one has that name, and is an error otherwise.

---

<a id="01MAT5N01PDRBT7WQMN448MSHR"></a>

### Refuse tasks named like dev's own commands

| Type | Requirement |
| --- | --- |
| ID | REQ-RESERVED-NAMES |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

A task named `init`, `setup`, `cleanup`, `doctor`, `exec`, `list`, `status`, `release`, `verify`, `merge` or `hook` is an error in `dev.toml`, even if this version of `dev` lacks that command.

---

<a id="01MAT5N01P5P4V7WB94H6RQWBN"></a>

### Pass arguments to the task

| Type | Requirement |
| --- | --- |
| ID | REQ-TASK-ARGUMENTS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

Before `--`, `dev` reads its own flags and passes every other argument to the task's command. It passes everything after `--` unchanged. An argument that is not valid UTF-8 is an error. An unknown flag before `--` is an error that shows the same call with `--`.

---

<a id="01MAT5N01P3APNKPJTMY0W42DK"></a>

### Put arguments at the end or at the placeholder

| Type | Requirement |
| --- | --- |
| ID | REQ-ARGUMENT-PLACE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

Arguments from the command line go at the end of the command, or at every `{args}` that is a word of its own. A task with several commands accepts arguments only if one contains `{args}`.

---

<a id="01MAT5N01PWABWT7A80KW80BB4"></a>

### Require one selected step for arguments

| Type | Requirement |
| --- | --- |
| ID | REQ-ARGUMENTS-ONE-STEP |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

Task arguments need exactly one selected step. Otherwise, `dev` starts nothing and lists the choices.

---

<a id="01MAT5N01PEGTWGKYX00WBZY0M"></a>

### Never ask a question

| Type | Requirement |
| --- | --- |
| ID | REQ-NO-PROMPTS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

No `dev` command asks for input. A missing or ambiguous choice is an error.

---

<a id="01MAT5N01P1J9GHNDP76B9A2TT"></a>

### Give every command help with examples

| Type | Requirement |
| --- | --- |
| ID | REQ-HELP |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

Every `dev` command and every task accepts `--help`, which prints its usage and at least one example. `dev` without arguments prints the help too.

---

<a id="01MAW63AC3JCC6FM41Y83N00AM"></a>

### Name the documentation of this version

| Type | Requirement |
| --- | --- |
| ID | REQ-HELP-DOCS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev --help` names the folder with the documentation that was installed with the running program. That folder exists, and its file `VERSION` holds what `dev --version` prints. Without such a folder, the help names the web page of the tag of this version. This needs no variable, so the commands that `dev` runs see none, and a `dev` that another one started names its own documentation.

---

<a id="01MAT5N01PJ3XB6MAYKSKRA05N"></a>

### List tasks and variants

| Type | Requirement |
| --- | --- |
| ID | REQ-LIST |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

`dev list` prints every declared task and its variants, each with its commands, needs, weight, variables and directory. It shows a variant combined with its task, and shows variables and a directory only where there are commands. `dev list --json` prints the same facts as JSON.

---

<a id="01MAT5N01P95XD2WYQD1QVH2GH"></a>

### Print the exact commands without running them

| Type | Requirement |
| --- | --- |
| ID | REQ-PLAN |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

With `--plan`, `dev <task>` prints the steps that the same call would run, in their order, and starts none of them. Each step has its exact commands, its declared variables, its directory and its weight. A call that would be refused is refused in the same way.

With `--plan --json`, it prints the same steps as JSON, with the steps that must succeed before each one. A group is a step without commands. `--json` without `--plan` is an unknown flag.

---

<a id="01MAT5N01PFHPQD81XMCD9245Y"></a>

### Check the configuration and its programs

| Type | Requirement |
| --- | --- |
| ID | REQ-DOCTOR |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

`dev doctor` validates `dev.toml` and reports each program in `[doctor] programs` that a queued task of this repository would not find, with the `PATH` of `dev.toml` or else of the [settings file](queue.mara.md) of the machine. It also checks `dev-NAME` for each task or variant that declares `extension = "NAME"`, using the `PATH` and directory of that step. It also reports an invalid settings file. It exits with 1 if a program is missing or that file is invalid, and starts none of the programs. Without a `[doctor]` section and without any extension task, it checks no programs.

```toml
[doctor]
programs = ["cargo", "cargo-nextest", "zban", "mara"]
```

---

<a id="01MAT5N01PT2AE45BXNX877CAY"></a>

### Write a starting configuration

| Type | Requirement |
| --- | --- |
| ID | REQ-INIT |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev init` writes a starting `dev.toml` and the worktree hooks in `t3.json`.

---

<a id="01MAVT8F4CXB4099FRP3EHR2A0"></a>

### Queue a command that no task declares

| Type | Requirement |
| --- | --- |
| ID | REQ-EXEC |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

`dev exec cargo test slots` runs `cargo test slots` in one shared slot, and `dev exec --exclusive cargo bench` runs it alone. The flags of `dev` stand before the command, and every word from the command on is passed unchanged. A `--` before the command is accepted.

The command runs in the caller's directory with the caller's environment and the `[env]` of the machine's settings. It gets nothing from `dev.toml`, and needs none. Everything else is as for a queued task: order, wait limits, nested calls, signals, scopes and the exit status. It appears in `dev status` with that directory.

---

<a id="01MB9GH6CPMTFGDWR4BT4GNDPS"></a>

### Run the repository's verification tasks

| Type | Requirement |
| --- | --- |
| ID | REQ-VERIFY |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev verify` runs the tasks in `[verify].checks` from the root configuration. `dev verify --full` also runs those in `additional`. Both lists take the same entries as a root task's `needs`. Without `additional` the two calls are equivalent. Only the flag selects the full set, even in CI.

```toml
[verify]
checks = ["check", "test"]
additional = [{ task = "test", variant = "e2e" }]
```

If your repository already has a task named `verify`, rename it, update references to it and list its new name in `checks`.

---

<a id="01MB9GH6CPQ97KF9517YQ99FF1"></a>

### Plan verification before starting any command

| Type | Requirement |
| --- | --- |
| ID | REQ-VERIFY-PLAN |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

Verification requires a nonempty `checks` list. Reject invalid references in either list before starting a command. Resolve the selected tasks together so that each shared prerequisite runs once. A failed task fails verification and prevents its dependents from starting.

`dev verify --plan` and `dev verify --full --plan` show the same steps as execution and run none. Add `--json` to either plan to see the dependency graph.

The plan also shows what the cache would do with each step now. A plan and a run find a pass in the same way. A plan asks the input helper of an extension task, which changes nothing, and writes nothing itself.

| `cache` | Meaning |
| --- | --- |
| `reuse` | A stored pass matches. Show the commit of the original run. |
| `run` | The task runs. Give the reason: unknown inputs, a missing input, no pass for these inputs, a promised file that cannot be restored, reuse turned off, or `--fresh`. |
| `later` | A prerequisite runs or restores files first, which can change the inputs. Name that step. |

The state can change after the plan, so a run decides again and gives its own reason. Reasons never contain arguments, file contents or values of variables.

---

<a id="01MBB8FY2RC24BP19M6GQ3VT9N"></a>

### Run all selected checks again on request

| Type | Requirement |
| --- | --- |
| ID | REQ-VERIFY-FRESH |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |
| Derives from | [REQ-VERIFY-PLAN](#01MB9GH6CPQ97KF9517YQ99FF1) |

With `--fresh`, `dev verify` runs every selected task and prerequisite, even if a stored pass matches. A success replaces the stored pass, so a later call without the flag can reuse it. `--fresh` does not change which tasks run, and `--full` does not change whether they are reused. A `dev` that a task calls itself decides on its own.

## Decisions

---

<a id="01MAT5N01PGEJREV9NFS1H70EZ"></a>

### Name tasks directly

| Type | Decision |
| --- | --- |
| ID | ADR-NO-RUN-COMMAND |
| Status | Accepted |
| Justifies | [REQ-RUN-TASK](#01MAT5N01PHAXGHB8HMZHZTC7Y) |

A task is called as `dev <task>`. Rejected: a `dev run <task>` command.

---

<a id="01MAVT8F4C5P2EXYND4E1NAMGJ"></a>

### Offer the queue to any command

| Type | Decision |
| --- | --- |
| ID | ADR-EXEC |
| Status | Accepted |
| Justifies | [REQ-EXEC](#01MAVT8F4CXB4099FRP3EHR2A0) |

Without Berth, a command that no task declares, or a repository without `dev.toml`, would have no way into the queue. `dev exec` runs what the caller names, so `dev.toml` still shows everything that the repository itself declares. A task is the better call where one exists, because it carries the weight and the environment of the project. The help says so.

The separate word also keeps two things apart: `dev exec npm test` runs npm in the queue, and `dev npm` is an extension. Rejected: queuing `dev cargo test` directly, because an unknown name could then be a typing error, a command or an extension.
