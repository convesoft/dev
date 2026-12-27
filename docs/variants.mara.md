# Variants

A variant is a named version of a task: a build profile, a compile target, an environment or a test mode. Nx calls this a configuration.

```toml
[task.build]
run = "cargo build --locked"

[task.build.variant.release]
args = ["--release"]
```

`dev build` runs the plain task. `dev build --variant release` adds `--release`.

These calls replace the command names that repositories registered in `t3.json`:

| Old name | With `dev` |
| --- | --- |
| `test:files` | `dev test <paths>`, if the test tool takes paths |
| `test:affected` | `dev test --variant affected` |
| `test:regression` | `dev test --variant regression` |
| `check:assumptions` | `dev check --variant assumptions` |
| `verify:<name>` | `dev verify <name>` |
| `benchmark:<name>` | `dev benchmark <name>` |

## Requirements

---

<a id="01MAT5N01PVDMTS3N080WRT91Y"></a>

### Combine a variant with its task

| Type | Requirement |
| --- | --- |
| ID | REQ-VARIANT-KEYS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

A variant's `run` replaces the task's command together with the task's `args`. The variant's `args` come after those of the task, if any, and before those of the call. `env` is merged, and the variant wins. Every other key replaces the task's value.

---

<a id="01MAT5N01P9QHK8QJ9HN9Y1KQS"></a>

### Run each of the named variants

| Type | Requirement |
| --- | --- |
| ID | REQ-VARIANT-SELECT |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`--variant release,wasm32` runs those variants [side by side](task-order.mara.md#01MAT5N01PZQ1D5SDEXRZ1QV15) where their weight allows it. A failure does not stop the others. `dev` lists every result and exits with 1 if one failed. An unknown variant is an error that lists the known ones. Without `--variant`, the plain task runs.

---

<a id="01MAT5N01PDCVHXRTX51PHE6WS"></a>

### Require a variant when there is no plain task

| Type | Requirement |
| --- | --- |
| ID | REQ-VARIANT-ONLY |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

A task that has only variants must be run with one. Otherwise `dev` starts nothing and reports an error.

---

<a id="01MAVBG53BCXQXNRZBJ3QZJW73"></a>

### Name the variant without a flag when there is no plain task

| Type | Requirement |
| --- | --- |
| ID | REQ-VARIANT-WORD |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

For a task that has only variants, the first word before `--` names the variants, as `--variant` does. `dev verify cli` means `dev verify --variant cli`. The other words are arguments. An unknown name is an error.

For every other task, that word stays an argument, because a misspelled variant would otherwise reach the command without an error.

---

<a id="01MAT5N01PTTBKZZ6FBPSZAGHQ"></a>

### Keep a variant out of dependencies

| Type | Requirement |
| --- | --- |
| ID | REQ-VARIANT-LOCAL |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

`--variant` applies only to the task that was called. A dependency runs with the variant that its `needs` entry names.

---

<a id="01MAT5N01PZ133EV3H8QPPYWTH"></a>

### Start a variant from another one

| Type | Requirement |
| --- | --- |
| ID | REQ-VARIANT-EXTENDS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

`extends` starts a variant from another variant of the same task.
