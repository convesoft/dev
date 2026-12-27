# Processes

A task behaves like its direct command. Its input and output are unchanged, and a script can use its exit status.

Servers and watchers have the weight `long_running`:

```toml
[task.serve]
run = "pnpm nx run app:serve"
weight = "long_running"
```

## Requirements

---

<a id="01MAT5N01PBTW3QTXJVVQ1EA32"></a>

### Pass input and output through

| Type | Requirement |
| --- | --- |
| ID | REQ-STREAMS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

A task's commands use the standard input, output and error of `dev`. `dev` changes none of the bytes. If a call has [several steps](task-order.mara.md#01MAT5N01PZQ1D5SDEXRZ1QV15), `dev` prints their output later, and their input is empty.

---

<a id="01MAT5N01PAFFR0VY9DGMAVXMV"></a>

### Return the command's exit status

| Type | Requirement |
| --- | --- |
| ID | REQ-EXIT-STATUS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

A call that runs one step exits with the status of its command, or with 128 plus the signal number if a signal ended the command. The status is 127 if the program or its directory does not exist, and 126 if the program cannot run. A wrong call or an invalid `dev.toml` gives 2.

---

<a id="01MAT5N01P33MPA9ZKNKH2B76N"></a>

### Forward signals to the command

| Type | Requirement |
| --- | --- |
| ID | REQ-SIGNALS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

SIGINT, SIGTERM, SIGHUP and SIGQUIT sent to `dev` reach every running command. After such a signal, `dev` starts no further step. If the signal reaches no command, because `dev` only waits or prints the last output, or because the command had just ended, the call still counts as cancelled: `dev` exits with 128 plus the number of the signal, and Ctrl-C also stops the script that called `dev`. If several steps run, each has a process of its own, which `dev status` shows. A signal to that process stops only this step, which then counts as failed, even if its command handles the signal and succeeds. SIGKILL to it leaves the command running, and `dev` goes on without the rest of its output. When the command suspends itself and the shell that started `dev` manages jobs, `dev` suspends too.

---

<a id="01MAT5N01P1R2G3DPT33G43AQ3"></a>

### Stop what a command left running

| Type | Requirement |
| --- | --- |
| ID | REQ-STOP-GROUP |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

After SIGINT, SIGTERM, SIGHUP or SIGQUIT, `dev` waits for the command to end. It then sends SIGTERM to every process that the command left in the process group, and SIGKILL to what remains 10 seconds later. A command that is still running 10 seconds after SIGTERM to `dev` gets SIGKILL too. If that command is another `dev`, it does this for its own command, whose slot it can hold, and ends by itself. After a normal finish, `dev` leaves these processes alone, also when a signal ends a later command, so a build daemon can keep running.

---

<a id="01MAT5N01PM411PVVXAEFGKH47"></a>

### Run servers and watchers without limits

| Type | Requirement |
| --- | --- |
| ID | REQ-LONG-RUNNING |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

A `long_running` task takes no queue slot and has no time limit. When one of its commands ends for any reason, `dev` stops what that command left running, as after a signal, and then returns the status of the command.

A `needs` entry that names a `long_running` task is an error in `dev.toml`, because nothing could start after it. The task itself can have `needs`.

## Decisions

---

<a id="01MAT5N01PXDQ83391VJG1JQJ0"></a>

### Make long-running a weight

| Type | Decision |
| --- | --- |
| ID | ADR-LONG-RUNNING-WEIGHT |
| Status | Accepted |
| Justifies | [REQ-LONG-RUNNING](#01MAT5N01PM411PVVXAEFGKH47) |

`long_running` is a value of `weight`, so a server cannot also ask for a slot. Rejected: a separate key. Non-goal in v1: a task that needs a running server.

---

<a id="01MAT964ZBVQZX78R7YZAR99D0"></a>

### Keep a command in the process group of the caller

| Type | Decision |
| --- | --- |
| ID | ADR-CALLER-GROUP |
| Status | Accepted |
| Justifies | [REQ-STOP-GROUP](#01MAT5N01P1R2G3DPT33G43AQ3) |

A command stays in the process group that `dev` was started in. It can then read the terminal, and a caller that signals the group reaches it. `dev` does not forward a signal that the terminal sent, because the command has it already.

Rejected: a process group for each command. A command that reads the terminal then hangs, and SIGKILL to the caller's group misses it.

Limits:

- A process that moved to another group or session keeps running.
- A daemon of an earlier command that replaces itself while a later command runs counts as part of that later command. So does a process that it starts through another one that has ended. Linux no longer says who started it.
- SIGKILL to `dev` alone leaves the command running. With several steps, it loses the [output that is not printed yet](task-order.mara.md#ADR-ONE-PRINTER).
- A caller that sends SIGTERM to the whole group reaches the command more than once: directly, and through each `dev` above it.
