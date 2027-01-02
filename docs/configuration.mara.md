# Configuration

`dev.toml` usually sits in the root of the repository, and each [project](projects.mara.md) of a monorepo can have its own `dev.toml` (a repository can also have only project `dev.toml` files). This example is for a Rust repository:

```toml
format = 1

[task]
build = "cargo build --locked"

[task.test]
run = "cargo nextest run --locked"

[task.check]
run = ["cargo fmt --all -- --check", "cargo clippy --locked --all-targets -- -D warnings"]
```

A tool with its own task graph stays one command. Variables in `[env]` reach every command:

```toml
[env]
NX_DAEMON = "false"

[task.test]
run = "pnpm nx run-many -t test"

[task.test.variant.affected]
run = "pnpm nx affected -t test --base=origin/main"

[task.check]
run = "pnpm nx run-many -t lint"

[task.check.variant.affected]
run = "pnpm nx affected -t lint --base=origin/main"
```

| Key | Meaning |
| --- | --- |
| `run` | One command, or a list that runs in order and stops at the first failure |
| `extension` | Call the [extension](adapters.mara.md) `dev-NAME` with the task name in place of `run` |
| `args` | Arguments added to `run`, mostly for [variants](variants.mara.md) |
| `env` | Environment variables, added to those of the top-level `[env]` |
| `cwd` | Working directory |
| `needs` | [Tasks that must succeed first](task-order.mara.md) |
| `weight` | [How the task shares the machine](queue.mara.md) |

`[extension.NAME]` holds the settings of the [extension](adapters.mara.md) `dev NAME`. `exclude` at the top level of the root file ignores folders when [finding projects](projects.mara.md), and `affected_by` at the top level of a project file lists outside files that affect that project under `--changed`. `[setup]` is described in [Setup](setup.mara.md), `[release]` in [Releases](releases.mara.md), `[merge]` in [Merging](merge.mara.md), `[guard]`, which `dev` 0.4.0 and older refuse, in [Machine queue](queue.mara.md) and `[doctor]` under [`dev doctor`](command-line.mara.md#01MAT5N01PFHPQD81XMCD9245Y).

A string is one command. A list holds several commands, never the words of one. Put pipelines and other shell logic in a script.

## Requirements

---

<a id="01MAT5N01P5HN17JTHDYHPQMP7"></a>

### Read known formats and refuse newer ones

| Type | Requirement |
| --- | --- |
| ID | REQ-CONFIG-FORMAT |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

`format` in `dev.toml` names the version of the file format. `dev` reads every format it knows and refuses a newer one.

---

<a id="01MAT5N01P6VPSEQHRKYBGHJAN"></a>

### Validate the whole file before running anything

| Type | Requirement |
| --- | --- |
| ID | REQ-CONFIG-VALID |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

`dev` validates all of `dev.toml` before it starts a process. If the file is invalid, it starts none. An unknown key makes the file invalid, and the error names the key. So does a `needs` entry for an unknown task or variant, and a cycle.

---

<a id="01MAT5N01P2884Q1ZN4NGPSZCY"></a>

### Accept a task that is only a command

| Type | Requirement |
| --- | --- |
| ID | REQ-SHORT-FORM |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

`build = "<command>"` under `[task]` means the same as `run = "<command>"` under `[task.build]`. One file can use both forms.

---

<a id="01MAT5N01P5FNRD867ZS3RH927"></a>

### Run commands without a shell

| Type | Requirement |
| --- | --- |
| ID | REQ-COMMAND-WORDS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |

`dev` splits a command string into words with shell quoting rules and starts the program directly. It expands no variables or globs and interprets no shell operators.

---

<a id="01MAT5N01PZA1WBYRRA6D9Y98C"></a>

### Stop a list of commands at the first failure

| Type | Requirement |
| --- | --- |
| ID | REQ-COMMAND-LIST |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

If `run` is a list, `dev` runs its commands in order. After the first failure, it starts no more of them, and the task fails.

---

<a id="01MAT5N01PFMJ4SXMN26DBS39N"></a>

### Set declared environment variables

| Type | Requirement |
| --- | --- |
| ID | REQ-TASK-ENV |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

A task's commands get the environment of `dev` with the variables in `env` added or replaced. `PWD` names the directory in which they run, so declaring it in `env` is an error.

---

<a id="01MAV7N4APG74GGX5KRX6Z1ZKV"></a>

### Share variables between all commands

| Type | Requirement |
| --- | --- |
| ID | REQ-SHARED-ENV |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

The variables in the top-level `[env]` reach the commands of every task, of `dev setup` and of `dev cleanup`, and those that `[release]` declares. `env` of a task, of a variant or of `[setup]` adds to them or replaces a value. `DEV_MAIN_CHECKOUT` always comes from `dev`, so declaring it in `[env]` or `[setup]` is an error.

---

<a id="01MAT5N01PSGWGSBA2SXASZMV0"></a>

### Run commands in the declared directory

| Type | Requirement |
| --- | --- |
| ID | REQ-TASK-CWD |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

A task's commands run in its `cwd`, which starts from the directory of its `dev.toml` (the repository root for a root task, or the project folder for a project task). Without `cwd`, a task runs in that directory.

## Decisions

---

<a id="01MAT5N01PCGW265CMQNV80ASK"></a>

### Leave shell logic to scripts

| Type | Decision |
| --- | --- |
| ID | ADR-NO-SHELL |
| Status | Accepted |
| Justifies | [REQ-COMMAND-WORDS](#01MAT5N01P5FNRD867ZS3RH927) |

Commands run without a shell. Pipelines and other shell logic belong in a script. Rejected: running command strings through a shell.

---

<a id="01MAT5N01P5T42YA6BD9SYHJ7K"></a>

### Change the format number only to prevent misreading

| Type | Decision |
| --- | --- |
| ID | ADR-FORMAT-NUMBER |
| Status | Accepted |
| Justifies | [REQ-CONFIG-FORMAT](#01MAT5N01P5HN17JTHDYHPQMP7) |

`format` changes only when a new `dev` would misread old files. A new key alone does not change it.
