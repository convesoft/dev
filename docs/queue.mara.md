# Machine queue

Each task has a weight:

| Weight | How it runs |
| --- | --- |
| `light` | At once |
| `shared` (default) | In one of the machine's slots |
| `exclusive` | Alone, after the other queued tasks finish |
| `long_running` | At once, for [servers and watchers](processes.mara.md) |

The file `~/.config/dev/config.toml` turns the queue on and holds the limits of the machine. It can be empty, because every key has a default:

```toml
slots = 4                  # shared tasks that run at once
wait_shared_secs = 300     # after this, a shared task runs without a slot
wait_exclusive_secs = 300  # after this, an exclusive task gives up with status 75

[env]                      # for every queued command, unless the task sets the variable
MAKEFLAGS = "-j8"
```

On Linux with systemd, these keys limit the queued commands:

| Key | Meaning |
| --- | --- |
| `memory_high`, `memory_max` | Soft and hard memory ceiling of all queued commands together, such as `"9G"` or `"50%"` |
| `nest_under` | Slices of systemd whose limits hold for queued commands too. The default is that of T3 Code |
| `[project.<name>]` | `paths`, `cpu_weight` and `memory_high` of one repository. `default` stands for the others |

A project has the name of the directory of its main checkout, or the one whose `paths` name that directory. Worktrees belong to the project of their main checkout. If the repository was made with `git init --separate-git-dir`, Git does not name that checkout to a worktree, so put the Git directory in `paths` too. The commands of a project run in `dev-<project>.slice` below `dev.slice`. For a call from a slice in `nest_under`, such as `app-example.slice`, that is `app-example-dev.slice`. `systemd-cgtop` shows what each slice uses. A changed value holds from the next queued command on.

`dev status` shows what runs and waits. On a machine without the settings file, `dev doctor` prints one with limits that fit the machine. With the file, it reports a mistake in it and warns about limits that are too high.

A repository can list direct commands that agents should replace with `dev`:

```toml
[guard]
refuse = ["cargo build", "cargo test", "cargo nextest"]
```

A `dev.toml` with `[guard]` needs a `dev` later than 0.4.0. Older versions refuse the file, so update `dev` first on every machine and in CI.

The list does nothing on its own. `dev hook install` adds a hook to Claude Code, Codex and Antigravity for all repositories of the user. Without it, or in a repository without `[guard]`, nothing is refused. Before each shell command, the hook looks for the `dev.toml` of the directory in which the command would run. It refuses a command that starts with the words of an entry in `refuse`. The agent then reads which task to call:

```text
This repository runs `cargo build` through dev. Run `dev build` instead. If no task fits (see `dev list`), put `dev exec` in front of the command: `dev exec cargo build ...`.
```

It names a task only if the task runs that command, no other, in the same directory. If the command has more words at its end and the task accepts arguments, the agent reads that those go after `--`. What the task adds around the command, such as variables, `timeout` or the tasks in `needs`, does not count. Variables and wrappers in front of the agent's command do not count either. Otherwise the agent reads that it should look in `dev list` or use `dev exec`.

An entry without `/` matches the file name of the program, so `cargo build` also matches `~/.cargo/bin/cargo build`. An entry with `/` matches the end of its path.

The hook reads lists, pipes, subshells, `$(...)`, loops and conditions, and follows `cd`. It sees through variable assignments, `sh -c` and these wrappers: `env`, `timeout`, `nice`, `ionice`, `taskset`, `stdbuf`, `time`, `exec`, `nohup`, `setsid` and `command`.

It guides agents that cooperate and is no security boundary. These commands run:

- A command in backquotes, in a here-document, or below `sudo`, `eval`, `xargs`, `find -exec` or another program.
- A command with other words in between, such as `cargo --locked build` for the entry `cargo build`.
- A command after a `cd` to a directory that only the shell knows, such as `cd "$DIR"`.
- A command after a `cd` that runs only in some cases, such as in one branch of `if`, or in `a && cd b; c`.
- What a script or a function runs.
- A line with an open quote or group.

`dev hook install` writes to these files, if the directory of the agent exists:

| Agent | File |
| --- | --- |
| Claude Code | `settings.json` in `$CLAUDE_CONFIG_DIR` or `~/.claude` |
| Codex | `hooks.json` in `$CODEX_HOME` or `~/.codex` |
| Antigravity | `~/.gemini/config/hooks.json`, and `config/hooks.json` in each Antigravity profile of T3 Code below `$T3CODE_HOME` or `~/.t3` |

Codex runs a new or changed hook only after you trust it: run `/hooks` in Codex once. Codex stores that trust by the position of a hook. If `dev hook uninstall` moves other hooks, it says so, and you trust those again.

Run `dev hook install` again after you add an agent or a T3 Code profile, or install `dev` in another place. If the hook does not find `dev`, it refuses nothing.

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

On a machine without a [settings file](#01MAVSCXQ8695D2ZRTWWJJBPD7), such as a CI runner, `dev` runs tasks directly.

---

<a id="01MAT5N01PGH4Z3BRPGDBFJ9BF"></a>

### Hold a slot only for a running task

| Type | Requirement |
| --- | --- |
| ID | REQ-TASK-SLOTS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

Each command of a queued task takes its own slot. `dev` holds no slot between two commands, and a group takes none.

---

<a id="01MAT5N01P8QHD33ZKPVDNANGQ"></a>

### Give measurements priority over shared waiters

| Type | Requirement |
| --- | --- |
| ID | REQ-QUEUE-ORDER |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

At most the configured number of shared slots is in use. A waiting exclusive task blocks new shared grants and starts only after every running queued task finishes. Within each weight, `dev` grants slots in arrival order. A merge that [builds again with more commits](merge.mara.md) keeps its place. When several slots become free at once, shared tasks that may all start can do so up to 100 ms apart in any order, and an exclusive task that arrives in between goes before those that have not started. An exclusive task does not start while `dev` cannot read an entry of the queue that may belong to a running command.

---

<a id="01MAT5N01P5QZPE8S6NS1HDHTV"></a>

### Protect measurements when the queue is unavailable

| Type | Requirement |
| --- | --- |
| ID | REQ-QUEUE-FAILURE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

If the machine configuration or the queue is unavailable, or the wait limit expires, `dev` warns and runs a shared task without a slot. The limit pauses while [another step of the same call](task-order.mara.md#01MAT5N01PZQ1D5SDEXRZ1QV15) runs in the queue. Under the same conditions, it does not run a top-level exclusive task and exits with status 75. A settings file with an unknown key or a wrong value counts as unavailable. A shared task that runs after its wait limit still delays exclusive ones.

---

<a id="01MAT5N01PR6W5C20YGHKWJ0XQ"></a>

### Reuse the slot of the parent

| Type | Requirement |
| --- | --- |
| ID | REQ-NESTED-SLOT |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

A nested `dev` call uses the slot of its live parent and does not wait. A stale or waiting parent gives no access, nor does one that has gone on to its next command. An exclusive task inside a shared slot runs with a warning that it is not alone.

---

<a id="01MAT5N01PMJ5MX28BC25KB1ZQ"></a>

### Free the slot when dev is killed

| Type | Requirement |
| --- | --- |
| ID | REQ-SLOT-RELEASE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

If `dev` is killed, its slot or its place in the queue is free at once. Its command can keep running without a slot. A process that a finished task leaves behind holds no slot.

---

<a id="01MAT5N01PNCE04YT7HK3MY52C"></a>

### End the wait on a signal

| Type | Requirement |
| --- | --- |
| ID | REQ-WAIT-SIGNALS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

A signal that arrives while `dev` waits for a slot ends the wait and removes its place in the queue. The command does not start. If the wait just ended and the command has started, `dev` forwards the signal to it. A signal that the caller of `dev` ignores or blocks does not end the wait.

---

<a id="01MAT5N01PWZTC1XP5R9E6CY4F"></a>

### Run once if systemd cannot create a scope

| Type | Requirement |
| --- | --- |
| ID | REQ-SCOPE-FAILURE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

`dev` runs a queued command in a systemd scope. If it cannot create the scope, it reports the failure once on standard error, runs the command once outside a scope and returns the command's status. In its scope, the command starts and fails as it does without one: the same file on the PATH, the same `$0`, status and message. For the later commands of the same call, it neither tries nor reports again. A command that does not queue gets no scope, and a nested call stays in the scope of its parent.

---

<a id="01MAT5N01PZAKHC76FPFSQB7B3"></a>

### Limit only dev's own slices

| Type | Requirement |
| --- | --- |
| ID | REQ-SLICE-LIMITS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

Before a command starts in its scope, `dev` sets the configured CPU weight and soft memory ceiling on the project's slice, and the ceilings for all heavy work on the parent slice. It sets only values that differ, and a value that is gone from the settings returns to the default of systemd. If systemd refuses a value, `dev` reports it once and runs the command in its scope.

The names `dev.slice`, `dev-*.slice` and `<host>-dev.slice` belong to `dev`, where `<host>.slice` is a slice of `nest_under`. `dev` sets its limits on a slice with such a name even if something else created it, and never changes any other slice.

A command uses the settings from the time of its call. After a change of the file, a call that has waited since before it can set the older values again. They hold until the next queued call.

---

<a id="01MAT5N01PR8XYJY2P2W2BAD3H"></a>

### Keep machine limits out of repositories

| Type | Requirement |
| --- | --- |
| ID | REQ-MACHINE-LIMITS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

`dev` reads slot, wait and memory limits from one file per machine. A repository cannot set them. An unknown key or a wrong value makes the file invalid, and `dev` names the key.

---

<a id="01MAW656ENM45G3XPF8TJJNXDN"></a>

### Suggest limits for a new machine

| Type | Requirement |
| --- | --- |
| ID | REQ-LIMITS-SUGGESTED |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

On a machine without a settings file, `dev doctor` prints a complete one that fits the machine and that `dev` accepts as it is. It names the path of the file and says that creating it turns the queue on. It does not write the file, and its exit status does not depend on the suggestion. If neither `XDG_CONFIG_HOME` nor `HOME` says where the file belongs, it suggests nothing.

---

<a id="01MAW656EN3S1495ES42SBWEAN"></a>

### Warn about limits that are too high

| Type | Requirement |
| --- | --- |
| ID | REQ-LIMITS-CHECKED |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

`dev doctor` warns if a `memory_high` or `memory_max` in the settings file is above what the machine has or a control group around `dev` allows, also if it is a percentage, if a `memory_high` is above `memory_max`, and if there are more slots than CPU threads. Each warning names the key and a value that fits. A warning does not change the exit status. A missing ceiling and `infinity` give no warning.

---

<a id="01MAW656EN1ADXFCFMGXE1YHBN"></a>

### Measure what the machine allows

| Type | Requirement |
| --- | --- |
| ID | REQ-LIMITS-MEASURED |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

For its suggestion and its warnings, `dev doctor` uses the memory of the machine, the CPU threads that `dev` may use, and the lowest `memory.max` and `memory.high` of the control groups in which it runs. The limits of the [slices of `dev`](#01MAT5N01PZAKHC76FPFSQB7B3) do not count, because they come from the settings file. A limit that `dev` cannot read does not count either.

---

<a id="01MAT5N01PQ0FX621K6Y7FEVPY"></a>

### Show running and queued tasks

| Type | Requirement |
| --- | --- |
| ID | REQ-STATUS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

`dev status` shows the running and queued tasks of every checkout on the machine. Each has its checkout, task, command and weight, how long it runs or waits, and its process. It also shows each commit in a [merge queue](merge.mara.md) of the machine, with its branch, whether it waits or is being checked, for how long, and the processes that submitted and check it. `dev status --json` prints the same facts as JSON.

---

<a id="01MAT5N01PAYCW81QXGHGYHJY0"></a>

### Refuse listed direct commands

| Type | Requirement |
| --- | --- |
| ID | REQ-GUARD-REFUSE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

The agent hook refuses a direct command that the repository lists in `[guard] refuse`, and names a task only if it surely runs the same command, and `dev exec` for a command that no task fits. It never rewrites a command, and it lets calls of `dev` run.

---

<a id="01MAT5N01PBY4PCBTDYW1QVTZ6"></a>

### Let the command run if the hook fails

| Type | Requirement |
| --- | --- |
| ID | REQ-GUARD-OPEN |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |

If the agent hook fails, the agent's command runs unchanged. The hook then exits with status 0 and prints nothing. Examples are an event that it cannot read, a missing or invalid `dev.toml`, and an unknown agent. The installed command also succeeds if `dev` is gone or is a version without the hook.

---

<a id="01MAVSKZRR1FBTYF94DMXAB6XD"></a>

### Install the hook without touching other settings

| Type | Requirement |
| --- | --- |
| ID | REQ-GUARD-INSTALL |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |

`dev hook install` adds the hook to the user settings of Claude Code, Codex and Antigravity, for each of them that has a settings directory on the machine. `dev hook uninstall` removes it. Nothing else in `dev` installs it. Both change only the entry of `dev`, and every other byte of a file stays. Removing it also removes the lists and objects that hold nothing else. A repeated call changes nothing. Each file is replaced as a whole, and a link to it stays a link. With `--dry-run`, both only say what they would change.

A file that `dev` cannot read as JSON settings stays as it is. `dev` names it, continues with the others and exits with status 1.

## Decisions

---

<a id="01MAT5N01PDDX3YC3N2871DP14"></a>

### Queue through Berth until dev has its own queue

| Type | Decision |
| --- | --- |
| ID | ADR-BERTH-FIRST |
| Status | Retired |
| Justifies | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

Up to version 0.3, `dev` sent queued tasks through Berth if it was installed. [ADR-OWN-QUEUE](#01MAVT5DGSB42JGERXFCX9HQPH) replaced this in version 0.4. Rejected then: building the queue before repositories used `dev`.

---

<a id="01MAT5N01PGPTY3VB7GY8J7QX2"></a>

### Refuse commands instead of rewriting them

| Type | Decision |
| --- | --- |
| ID | ADR-GUARD-REFUSES |
| Status | Accepted |
| Justifies | [REQ-GUARD-REFUSE](#01MAT5N01PAYCW81QXGHGYHJY0) |

One small hook refuses listed commands. Rejected: rewriting them.

---

<a id="01MAVT5DGSB42JGERXFCX9HQPH"></a>

### Give dev a queue of its own

| Type | Decision |
| --- | --- |
| ID | ADR-OWN-QUEUE |
| Status | Accepted |
| Justifies | [GOAL-SHARED-MACHINE](product.mara.md#01MAT5N01P406HQ8W6GKS5ZZZX) |

The queue belongs to `dev` alone. Its files are in `$DEV_RUNTIME_DIR/queue`, or in `$XDG_RUNTIME_DIR/dev/queue` without that variable, and `DEV_SLOT` tells a nested call which slot it is in. There is no background service. `dev` reads nothing of Berth and does not know its slots, nor Berth those of `dev`. So a machine changes from Berth to `dev` as a whole.

Rejected: sharing the queue files of Berth, so that repositories can change over one at a time. `dev` would then depend on the format of a program that it replaces. The cost is that a machine which runs both can get up to twice the intended load, and a measurement in one queue does not wait for the other.

---

<a id="01MAVSCXQ8695D2ZRTWWJJBPD7"></a>

### Switch a machine with its settings file

| Type | Decision |
| --- | --- |
| ID | ADR-QUEUE-SWITCH |
| Status | Accepted |
| Justifies | [REQ-NO-QUEUE](#01MAT5N01P2N32ZXQRYSREFC7G) |

`~/.config/dev/config.toml`, or the same path below `XDG_CONFIG_HOME`, turns the queue on. Without that file, `dev` runs every task directly, so a CI runner or a container needs no setting.

---

<a id="01MAVSCXQ8VWXSR1CYFS0TWBJJ"></a>

### Keep only general machine settings

| Type | Decision |
| --- | --- |
| ID | ADR-MACHINE-SETTINGS |
| Status | Accepted |
| Justifies | [REQ-MACHINE-LIMITS](#01MAT5N01PR8XYJY2P2W2BAD3H) |

The settings file holds the slots, both wait limits, the memory ceilings, the slices to nest under, the CPU weight and memory ceiling of each project, and `[env]`. The variables in `[env]` reach every queued command, for example to limit the jobs of a compiler. The `env` of a task wins over them. A nested call adds none of its own, because its command inherits them from the call above. `[env]` has no default, because `dev` knows no build tool.

Rejected: a wrapper for a compiler cache such as sccache, which gained about 3%, and a flag that turns caches off, because a variant of a task can set the variables for that. Both need knowledge of a build tool.

---

<a id="01MAVTTT57E40HMSNKW2K3XNST"></a>

### Move only the command into a scope

| Type | Decision |
| --- | --- |
| ID | ADR-SCOPE-COMMAND |
| Status | Accepted |
| Justifies | [REQ-SCOPE-FAILURE](#01MAT5N01PWZTC1XP5R9E6CY4F) |

`dev` stays in the control group of its caller, and each queued command gets a scope of its own. systemd can move only a process that exists, and the command must not start before its limits hold. So `dev` starts itself again in the place of the command. That process waits until it is in the scope and then becomes the command, with the same process ID. It finds the program by the rules of `posix_spawnp`, which starts commands without a scope. If anything fails, `dev` kills it before it became the command and starts the command as usual. A late answer of systemd then moves nothing. If `dev` is killed, the waiting process ends, and the system ends the request to systemd.

Rejected: moving `dev` itself, as Berth does. `dev` runs several commands in one call, so a `light` one after a queued one would stay in the scope. If a command runs out of memory, systemd can end its whole scope, and `dev` with it. And the scope of the caller would end if `dev` was its last process.

Limit: a process that a command leaves behind stays in its scope, and so does every `dev` call that it starts later.

---

<a id="01MAW656ENJYA8DK44AYRJ1EJG"></a>

### Derive the suggested limits from memory and CPU threads

| Type | Decision |
| --- | --- |
| ID | ADR-LIMIT-FORMULAS |
| Status | Accepted |
| Justifies | [REQ-LIMITS-SUGGESTED](#01MAW656ENM45G3XPF8TJJNXDN) |

The formulas are those of Berth, which gave sensible values on three machines:

| Key | Value |
| --- | --- |
| `memory_max` | 75% of the memory, or the `memory.max` around `dev` if that is lower |
| `memory_high` | The lowest of 60% of the memory, 80% of `memory_max` and the `memory.high` around `dev` |
| `slots` | One for every 4 CPU threads and 2 GiB of `memory_high`, from 1 to 4 |
| `memory_high` of `[project.default]` | 80% of the one above, or all of it with one slot |

`dev doctor` prints the file and leaves it to the operator to create it, because [the file turns the queue on](#01MAVSCXQ8695D2ZRTWWJJBPD7). Rejected: a suggested number of jobs for a compiler, because `dev` knows no build tool.
