# Adapters

Where a plain command is not enough, a repository can declare an adapter in `dev.toml` by its command. An adapter is a separate executable in any language. Likely requests are:

- list projects and their dependencies
- select affected tests
- read or write package versions

An extension is something else: a program that the operator calls through `dev`. `dev npm publish 1.2.3 dist/npm` runs the program `dev-npm` with the words `publish 1.2.3 dist/npm`. No repository declares it, and it needs no protocol. A repository can keep settings for it in `dev.toml`:

```toml
[extension.npm]
client = "pnpm"
```

A task can call an extension in place of a command:

```toml
[task.pack]
extension = "npm"

[task.publish]
extension = "npm"
needs = ["pack"]
```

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

---

<a id="01MAW60REJNHJ5C1KPS2WQJKM7"></a>

### Keep the settings of an extension in dev.toml

| Type | Requirement |
| --- | --- |
| ID | REQ-EXTENSION-SETTINGS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

`dev.toml` can hold a table `[extension.NAME]` for each extension. `dev` checks only that `NAME` can be the name of an extension and that the value is a table. The program `dev-NAME` reads the table itself, and decides which keys exist and what they mean. In a repository with projects, `dev` hands an extension no settings of the projects. Each extension reads the `dev.toml` files that it needs. `dev-npm` knows the keys in [REQ-NPM-CLIENT](npm.mara.md#01MAW6EWG88VDQYRBEVFAAMTP1), [REQ-NPM-SETTINGS](npm.mara.md#01MAW7TN401KXABD6BEKPTWPAT) and [REQ-NPM-PROJECTS](npm.mara.md#01MAWEF9ZCWMJ04CFDJKQM95BE). No such table changes what `dev` does, and the table alone needs no installed program.

---

<a id="01MAWH1DHDDYXGGK5QWWBW564W"></a>

### Call an extension from a task

| Type | Requirement |
| --- | --- |
| ID | REQ-EXTENSION-TASK |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

A task can have `extension = "NAME"` in place of `run`. It runs the program `dev-NAME` with the name of the task as the first word, so `[task.pack]` with `extension = "npm"` runs `dev-npm pack`. `dev` sets `DEV_PROJECT` to the project's name, or to the empty string at the root, so an extension that reads the whole repository knows which `dev.toml` declared the task. In all else it is a task like any other: it can have `needs`, other tasks can need it, it waits in the queue, and `dev list` shows it.

An installed program alone adds no task. If the program is missing, `dev doctor` names it, and the task fails before any step starts.

---

<a id="01MB9JHZTAZFHTCDWMVP6HBS46"></a>

### Describe an extension task before it runs

| Type | Requirement |
| --- | --- |
| ID | REQ-EXTENSION-INPUTS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |
| Derives from | [REQ-EXTENSION-TASK](#01MAWH1DHDDYXGGK5QWWBW564W) |

To opt in, install an executable called `dev-NAME.inputs-v1` beside `dev-NAME`. For an ordinary extension task, `dev` checks for the helper beside the extension on the task's `PATH`. Entries that lead to the same executable and the same helper count as one installation. With multiple installations, a missing interpreter in the first can cause the system to run a later one, so `dev` skips the helper. Directory names on `PATH` need not be UTF-8.

`dev` never sends a probe to `dev-NAME` itself. Direct extension calls, long-running tasks, release operations and previews skip this protocol, except for the plan of `dev verify`, which shows what would be reused.

After prerequisites succeed, `dev` runs the helper at most once with the task's directory and environment. The helper reads one JSON request from standard input. It must describe the invocation without executing the task or changing the checkout. The request keeps argument boundaries. At the root, `project` is null. A task without a variant has a null `variant`.

```json
{"version":1,"root":"/repo","cwd":"/repo/app","project":"app","task":"build","variant":"debug","argv":["dev-example","build","--label","two words"],"passed":[{"cwd":"/repo/app","argv":["dev-example","check"]}]}
```

`passed` lists each command of the tasks that this one names in `needs`, with its directory. They succeeded or were reused. A group there adds nothing. An older `dev` leaves the field out. Ignore fields that you do not know.

Return one JSON object on standard output. To decline, return `{"version":1,"inputs":null}`. Otherwise include all six lists, even when empty.

```json
{"version":1,"inputs":{"files":["app/manifest"],"trees":["app/src"],"tools":["compiler 1.2 linux-x64"],"env":["MODE"],"consumes":["lib/out/api"],"outputs":["app/out/program"]}}
```

- `files` names individual inputs. `trees` covers whole directory trees, including additions, removals and ignored files. Use `.` for the whole checkout.
- `tools` gives the identities of tools and targets that affect the result. `env` lists variable names. Never return secrets or raw environment values.
- `consumes` names files produced by prerequisites that affect this task. `needs` alone only sets the order.
- `outputs` names the regular files a successful run promises. Paths in all lists are relative to the repository root. Omit empty components, `.`, `..` and `.git`. Only `trees` accepts `.` as a path. Outputs cannot cross a symbolic link or overlap one another.

A missing helper or a decline leaves the task unchanged. If the task directory is missing, `dev` reports only the directory error. If a helper fails, exceeds five seconds, or returns an invalid, unsupported or oversized response (over 1 MiB), `dev` ignores the description and reports the problem without printing the response. A cancellation stops the call. A description alone never skips the task.

---

<a id="01MBAZZB6C76MC0D3A3D3PG1MQ"></a>

### Run Blood once for a declared task

| Type | Requirement |
| --- | --- |
| ID | REQ-BLOOD-TASK |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |
| Derives from | [REQ-EXTENSION-TASK](#01MAWH1DHDDYXGGK5QWWBW564W) |

Build the extension from this repository with `blood build blood.main -o dev-blood`. Put `dev-blood` on `PATH` and set `extension = "blood"` in a `build`, `check` or `test` task. For example, this task runs `blood build app.main --release -o dist/app` once.

```toml
[task.build]
extension = "blood"
args = ["app.main", "--release", "-o", "dist/app"]
```

The extension passes the task name and remaining arguments to `blood` on the task's `PATH`. It preserves the working directory, environment, streams and exit status. Other task names fail before Blood starts.

---

<a id="01MBAZZB6CV1K5TS6ECQPKZH5M"></a>

### Describe Blood inputs without building

| Type | Requirement |
| --- | --- |
| ID | REQ-BLOOD-INPUTS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |
| Derives from | [REQ-EXTENSION-INPUTS](#01MB9JHZTAZFHTCDWMVP6HBS46) |

In the installation directory, run `ln -s dev-blood dev-blood.inputs-v1`. The helper can query versions and package metadata. It never runs a build, check or test.

A build description covers the entry package and its transitive dependencies, including test dependencies, new source files, manifests, the workspace and the lockfile. It names the executable requested with `-o`. A check covers the same sources. Both commands cover every workspace member because Blood 0.0.28 can reject a build for a syntax error in an unrelated member. Only a check that passed first narrows that for a build, as [REQ-BLOOD-REUSE](#01MBBDX9VWQXN9G75SD1SVZC7G) says. The helper declines every `test`. A test can read any file or variable of the machine, and Blood does not list them, so each call runs `blood test`.

The helper describes tasks run from the repository root. It needs literal workspace members whose directory names match the package names. The description identifies the compiler and target and names relevant environment variables, including `BLOOD_CPU` and `BLOOD_CC`. The invocation already carries the flags. The helper tracks `BLOOD_KEEP_SYMS`. For a musl target, it asks Clang for its link command without linking. It names the contents of every object and archive in that command, which are those of musl and of the runtime of GCC or Clang, and the version of each `ld.lld` that Blood can choose. Musl must be in `usr/lib/CPU-linux-musl`, below `BLOOD_MUSL_SYSROOT` if that is set, and the C compiler must have a name that starts with `clang`. Otherwise, or if a file is missing, the helper declines. It declines unknown `BLOOD_*` settings, including native target, profile and standard library overrides. A local `std/package.blood` also prevents reuse because Blood loads it even outside the workspace members. When inputs or outputs are uncertain, including unsupported flags or missing package metadata, the helper declines. The original task can still run.

---

<a id="01MBBDX9VWQXN9G75SD1SVZC7G"></a>

### Build again only what a change affects

| Type | Requirement |
| --- | --- |
| ID | REQ-BLOOD-REUSE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |
| Derives from | [REQ-BLOOD-INPUTS](#01MBAZZB6CV1K5TS6ECQPKZH5M) |

If a build task needs a check of the whole workspace, its description covers only the entry package and its dependencies, with the workspace manifest and the lockfile. A broken unrelated package still stops the call, because it fails the check.

```toml
[task.check]
extension = "blood"

[task.build]
extension = "blood"
args = ["app.main", "--release", "-o", "dist/app"]
needs = ["check"]
```

The check must run `dev-blood check` from the repository root, without a file. The build task must name it in `needs` itself, not through a group. Otherwise the description covers every package, so an edit anywhere builds the program again.

In this repository, `dev build` uses this for `dev`, `dev-npm` and `dev-cargo`. An edit in `npm/` or `cargo/` alone builds one program. An edit in `dev/`, another compiler, target or C library builds all three. Without `dev-blood` and its helper on `PATH`, the script builds all three itself. Each call writes the licences and notices again.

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
- `needs` can name only declared tasks. A repository that relies on an extension names it in a task with `extension = "NAME"`, in `version` of `[release]`, or in a command.

`dev` cannot show the plan of an extension. `--plan` after its name is a word for the program, which decides what it means.

Rejected:

- npm support inside `dev`: it would bring in knowledge of one package manager.
- Extensions declared in `dev.toml`: a declared command is already a task, and an extension must also work outside a repository.
- A settings file for each extension: the root of a repository would get one more file for each.
- `dev` passing the settings to the program: it would have to do so in a format of its own, and a direct call of `dev-npm` would lack them.

---

<a id="01MAWH1DHDM229BZ6BKBRNDPGY"></a>

### Name the extension in the task

| Type | Decision |
| --- | --- |
| ID | ADR-EXTENSION-TASK |
| Status | Accepted |
| Justifies | [REQ-EXTENSION-TASK](#01MAWH1DHDDYXGGK5QWWBW564W) |

`dev.toml` still shows everything that a repository can do, and no task in it has to call `dev` again. Rejected: tasks that appear because a program is installed, because they would differ between machines. Rejected: a list of extensions for the whole repository, and names such as `npm.publish` in `needs`, because both hide which task runs.
