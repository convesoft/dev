# Adapters

Where a plain command is not enough, a repository can declare an adapter in `dev.toml` by its command. An adapter is a separate executable in any language. Likely requests are:

- list projects and their dependencies
- select affected tests
- read or write package versions

An extension is something else: a program that the operator calls through `dev`. `dev npm publish 1.2.3 dist/npm` runs the program `dev-npm` with the words `publish 1.2.3 dist/npm`. No repository declares it, and it needs no protocol.

## Requirements

---

<a id="01MAT5N01P3JQ6VR7DBS1SRDSR"></a>

### Exchange versioned JSON with an adapter

| Type | Requirement |
| --- | --- |
| ID | REQ-ADAPTER-PROTOCOL |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |

An adapter reads a JSON request on standard input and writes a JSON answer on standard output. The protocol has a version number from its first version.

---

<a id="01MAVT4AXP2V3KQ5YGHK22JHXT"></a>

### Run an extension as a subcommand

| Type | Requirement |
| --- | --- |
| ID | REQ-EXTENSION |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev NAME WORD...` runs the program `dev-NAME` from the caller's `PATH` if `NAME` is no command of `dev`, no reserved name and no declared task. `NAME` follows the rules for a task name and also contains no `/`.

- The program gets every word after `NAME` byte for byte, also `--help`, `--`, the flags of `dev` and words that are not valid UTF-8.
- It replaces `dev` in the same process. So the streams, the terminal, the signals and the exit status are its own. A standard stream that the caller closed is open on `/dev/null`, as for a task.
- It runs in the caller's directory with the caller's environment. It gets nothing from `[env]` and does not wait in the queue.
- It also runs where there is no `dev.toml`. If there is one that is not valid, `dev` reports that and starts nothing, because a task could have this name.

Without such a program, the call fails like that of any undeclared task. Only `dev npm` says how to install its program, and installs nothing itself. If the program cannot start, `dev` says why and exits with 126.

## Decisions

---

<a id="01MAT5N01PF606JB8EM6S95693"></a>

### Keep language knowledge in external programs

| Type | Decision |
| --- | --- |
| ID | ADR-ADAPTERS |
| Status | Accepted |
| Justifies | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |

An adapter supplies what a plain command cannot, and `dev` contains no knowledge of a language or tool. The protocol is designed with the first repository that needs an adapter. Rejected: built-in integrations. Non-goal: a registry.

---

<a id="01MAVT4AXPN717HG647R1GC74C"></a>

### Let a program on the machine add a subcommand

| Type | Decision |
| --- | --- |
| ID | ADR-EXTENSION |
| Status | Accepted |
| Justifies | [REQ-EXTENSION](#01MAVT4AXP2V3KQ5YGHK22JHXT) |

Programs such as `dev-npm` can be called as `dev npm`, as with Git and Cargo. `dev` knows only the pattern of the name, and nothing about npm. The one name it knows is `dev-npm`, which this repository ships, to say how to install it.

[GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) is about repositories, and it still holds for them: `dev.toml` shows everything that a repository can do. An extension belongs to the machine or its package manager. What `dev NAME` does can therefore differ between two machines if no task has that name. Three rules keep this apart from the repository:

- A command of `dev` and a declared task always win, so no installed program changes what a task does.
- `dev list` and its JSON show only what the repository declares.
- `needs` can name only declared tasks. A repository that relies on an extension names the program in a command, such as `publish` of `[release]`.

`dev` cannot show the plan of an extension. `--plan` after its name is a word for the program, which decides what it means.

Rejected:

- npm support inside `dev`: it would bring in knowledge of one package manager.
- Extensions declared in `dev.toml`: a declared command is already a task, and an extension must also work outside a repository.
