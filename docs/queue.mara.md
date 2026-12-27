# Machine queue

Each task has a weight:

| Weight | How it runs |
| --- | --- |
| `light` | At once |
| `shared` (default) | In one of the machine's slots |
| `exclusive` | Alone, after the other queued tasks finish |
| `long_running` | At once, for [servers and watchers](processes.mara.md) |

Machine limits stay in one file per machine, outside repositories. A repository can list direct commands that agents should replace with `dev`:

```toml
[guard]
refuse = ["cargo build", "cargo test", "cargo nextest"]
```

`dev hook install` adds a hook to Claude Code, Codex and Antigravity. Before each shell command, the hook looks for the `dev.toml` of the directory in which the command would run. It refuses a command that starts with the words of an entry in `refuse`. The agent then reads which task to call:

```text
This repository runs `cargo build` through dev. Run `dev build` instead. Arguments for the command go after `--`. `dev list` shows every task.
```

An entry without `/` matches the file name of the program, so `cargo build` also matches `~/.cargo/bin/cargo build`. An entry with `/` matches the end of its path.

The hook reads lists, pipes, subshells, `$(...)`, loops and conditions, and follows `cd`. It sees through variable assignments, `sh -c` and these wrappers: `env`, `timeout`, `nice`, `ionice`, `taskset`, `stdbuf`, `time`, `exec`, `sudo`, `nohup`, `setsid`, `command` and `berth`.

It guides agents that cooperate and is no security boundary. These commands run:

- A command in backquotes, in a here-document, or below `eval`, `xargs`, `find -exec` or another program.
- A command with other words in between, such as `cargo --locked build` for the entry `cargo build`.
- A command after a `cd` to a directory that only the shell knows, such as `cd "$DIR"`.
- What a script or a function runs.
- A line with an open quote or group.

`dev hook install` writes to these files, if the directory of the agent exists:

| Agent | File |
| --- | --- |
| Claude Code | `settings.json` in `$CLAUDE_CONFIG_DIR` or `~/.claude` |
| Codex | `hooks.json` in `$CODEX_HOME` or `~/.codex` |
| Antigravity | `config/hooks.json` in `$GEMINI_HOME` or `~/.gemini`, and in each Antigravity profile of T3 Code below `$T3CODE_HOME` or `~/.t3` |

Codex runs a new or changed hook only after you trust it: run `/hooks` in Codex once. Codex stores that trust by the position of a hook. If `dev hook uninstall` moves other hooks, it says so, and you trust those again.

Run `dev hook install` again after you add an agent or a T3 Code profile, or install `dev` in another place.

## Requirements

---

<a id="01MAT5N01P3SAQ9GNB3JBNE705"></a>

### Queue a task by its weight

| Type | Requirement |
| --- | --- |
| ID | REQ-WEIGHT |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

A `light` task runs without waiting. A `shared` task takes one slot. An `exclusive` task waits to run alone. A task without `weight` is `shared`.

---

<a id="01MAT5N01P2N32ZXQRYSREFC7G"></a>

### Run directly without a queue

| Type | Requirement |
| --- | --- |
| ID | REQ-NO-QUEUE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

On a machine without a queue, such as a CI runner, `dev` runs tasks directly.

---

<a id="01MAT5N01PGH4Z3BRPGDBFJ9BF"></a>

### Hold a slot only for a running task

| Type | Requirement |
| --- | --- |
| ID | REQ-TASK-SLOTS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

Each task takes its own slot. `dev` holds no slot while it schedules, and a group takes none.

---

<a id="01MAT5N01P8QHD33ZKPVDNANGQ"></a>

### Give measurements priority over shared waiters

| Type | Requirement |
| --- | --- |
| ID | REQ-QUEUE-ORDER |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

At most the configured number of shared slots is in use. A waiting exclusive task blocks new shared grants and starts only after every running queued task finishes. Within each weight, `dev` grants slots in arrival order.

---

<a id="01MAT5N01P5QZPE8S6NS1HDHTV"></a>

### Protect measurements when the queue is unavailable

| Type | Requirement |
| --- | --- |
| ID | REQ-QUEUE-FAILURE |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

If the machine configuration or the queue is unavailable, or the wait limit expires, `dev` warns and runs a shared task without a slot. Under the same conditions, it does not run a top-level exclusive task and exits with status 75.

---

<a id="01MAT5N01PR6W5C20YGHKWJ0XQ"></a>

### Reuse the slot of the parent

| Type | Requirement |
| --- | --- |
| ID | REQ-NESTED-SLOT |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

A nested `dev` call uses the slot of its live parent and does not wait. A stale or waiting parent gives no access. An exclusive task inside a shared slot runs with a warning that it is not alone.

---

<a id="01MAT5N01PMJ5MX28BC25KB1ZQ"></a>

### Free the slot when dev is killed

| Type | Requirement |
| --- | --- |
| ID | REQ-SLOT-RELEASE |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

If `dev` is killed, its slot or its place in the queue is free at once. A process that a finished task leaves behind holds no slot.

---

<a id="01MAT5N01PNCE04YT7HK3MY52C"></a>

### End the wait on a signal

| Type | Requirement |
| --- | --- |
| ID | REQ-WAIT-SIGNALS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

A signal that arrives while `dev` waits for a slot ends the wait and removes its place in the queue. The command does not start, unless the wait was already ending for another reason. In that case, `dev` forwards the signal to the command.

---

<a id="01MAT5N01PWZTC1XP5R9E6CY4F"></a>

### Run once if systemd cannot create a scope

| Type | Requirement |
| --- | --- |
| ID | REQ-SCOPE-FAILURE |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

`dev` runs a queued command in a systemd scope. If it cannot create the scope, it reports the failure once on standard error, runs the command once outside a scope and returns the command's status.

---

<a id="01MAT5N01PZAKHC76FPFSQB7B3"></a>

### Limit only dev's own slices

| Type | Requirement |
| --- | --- |
| ID | REQ-SLICE-LIMITS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

Before a command starts in its scope, `dev` sets the configured CPU weight and soft memory ceiling on the project's slice, and the ceilings for all heavy work on the parent slice. If systemd refuses a value, `dev` reports it once and runs the command in its scope. `dev` never changes a slice that it did not create.

---

<a id="01MAT5N01PR8XYJY2P2W2BAD3H"></a>

### Keep machine limits out of repositories

| Type | Requirement |
| --- | --- |
| ID | REQ-MACHINE-LIMITS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

`dev` reads slot, wait and memory limits from one file per machine. A repository cannot set them.

---

<a id="01MAT5N01PQ0FX621K6Y7FEVPY"></a>

### Show running and queued tasks

| Type | Requirement |
| --- | --- |
| ID | REQ-STATUS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

`dev status` shows the running and queued tasks of every checkout on the machine.

---

<a id="01MAT5N01PAYCW81QXGHGYHJY0"></a>

### Refuse listed direct commands

| Type | Requirement |
| --- | --- |
| ID | REQ-GUARD-REFUSE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

The agent hook refuses a direct command that the repository lists in `[guard] refuse`, and names the call of `dev` that runs it, or `dev list` if no task does. It never rewrites a command, and it lets calls of `dev` run.

---

<a id="01MAT5N01PBY4PCBTDYW1QVTZ6"></a>

### Let the command run if the hook fails

| Type | Requirement |
| --- | --- |
| ID | REQ-GUARD-OPEN |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |

If the agent hook fails, the agent's command runs unchanged. The hook then exits with status 0 and prints nothing. Examples are an event that it cannot read, a missing or invalid `dev.toml`, and an unknown agent.

---

<a id="01MAVSKZRR1FBTYF94DMXAB6XD"></a>

### Install the hook without touching other settings

| Type | Requirement |
| --- | --- |
| ID | REQ-GUARD-INSTALL |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |

`dev hook install` adds the hook to the user settings of Claude Code, Codex and Antigravity, for each of them that has a settings directory on the machine. `dev hook uninstall` removes it. Both change only the entry of `dev`, and every other byte of a file stays. A repeated call changes nothing. Each file is replaced as a whole, and a link to it stays a link. With `--dry-run`, both only say what they would change.

A file that `dev` cannot read as JSON settings stays as it is. `dev` names it, continues with the others and exits with status 1.

## Decisions

---

<a id="01MAT5N01PDDX3YC3N2871DP14"></a>

### Queue through Berth until dev has its own queue

| Type | Decision |
| --- | --- |
| ID | ADR-BERTH-FIRST |
| Status | Accepted |
| Justifies | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

The queue has two implementations. `dev` sends queued tasks through Berth until its own queue replaces it. Until then, each command of a task takes a slot of its own. The queue requirements on this page describe the built-in queue and follow Berth's contracts for order, wait limits, scopes and memory. Rejected: building the queue before repositories use `dev`.

Limits until then, for a command that runs through Berth:

- When the command suspends itself, neither Berth nor `dev` suspends, so the terminal hangs until something continues the command. Ctrl-Z works.
- A script gives status 127, not 126, if the interpreter in its first line does not exist or if it has no such line.
- After a signal, a command that exits with 128 plus the number of that signal counts as ended by it. Berth reports both in the same way.
- `dev` recognises Berth in a task that calls it itself by the file name `berth` alone. Under another name, for example through a link to `berth-1.2.3`, a command that ignores SIGTERM can outlive its slot. A different program named `berth` counts as Berth too: ten seconds after SIGTERM its children are killed first, and its own status counts if it then ends. Without this, a command that a task runs through Berth and that ignores SIGTERM would always outlive its slot.

---

<a id="01MAT5N01PGPTY3VB7GY8J7QX2"></a>

### Refuse commands instead of rewriting them

| Type | Decision |
| --- | --- |
| ID | ADR-GUARD-REFUSES |
| Status | Accepted |
| Justifies | [REQ-GUARD-REFUSE](#01MAT5N01PAYCW81QXGHGYHJY0) |

One small hook refuses listed commands. Rejected: rewriting them, as Berth's hooks do.

---

<a id="01MAVSCXQ8FXJ8M774VBWKYQFM"></a>

### Share the queue files of Berth

| Type | Decision |
| --- | --- |
| ID | ADR-SHARED-TICKETS |
| Status | Accepted |
| Justifies | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

The built-in queue uses the directory, the ticket files, the lock and the variable `BERTH_SLOT` of Berth 1.x. A machine that runs both then has one queue with one limit, so repositories and machines can change over one at a time. There is no background service. Rejected: a queue of its own, because the machine would run up to twice the intended load during the change.

---

<a id="01MAVSCXQ8695D2ZRTWWJJBPD7"></a>

### Switch a machine with its settings file

| Type | Decision |
| --- | --- |
| ID | ADR-QUEUE-SWITCH |
| Status | Accepted |
| Justifies | [REQ-NO-QUEUE](#01MAT5N01P2N32ZXQRYSREFC7G) |

`~/.config/dev/config.toml`, or the same path below `XDG_CONFIG_HOME`, turns the built-in queue on. Without that file, `dev` queues through Berth if it is installed, and otherwise runs the command directly. The way through Berth is removed when no machine needs it.

---

<a id="01MAVSCXQ8VWXSR1CYFS0TWBJJ"></a>

### Keep only general machine settings

| Type | Decision |
| --- | --- |
| ID | ADR-MACHINE-SETTINGS |
| Status | Accepted |
| Justifies | [REQ-MACHINE-LIMITS](#01MAT5N01PR8XYJY2P2W2BAD3H) |

The settings file keeps from Berth the slots, both wait limits, the memory ceilings, the slices to nest under, the CPU weight and memory ceiling of each project, and `[env]`. The variables in `[env]` reach every queued command, for example to limit the jobs of a compiler. The `[env]` of a task wins over them.

Rejected: the sccache wrapper, which Berth leaves off because it gained about 3%, and `--no-cache`, because a variant of a task can set the variables that turn a cache off. Both need knowledge of a build tool.
