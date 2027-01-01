# Product

People, agents and CI use `dev` to set up, build, test, check and release a repository. It replaces three things: the commands registered in `t3.json` by hand for each project, Berth, and Nx with nx-rust in every repository that does not need Nx to compile.

## Goals

---

<a id="01MAT5N01P9XRN4A1CK1BQ97FY"></a>

### One command works in every repository

| Type | Goal |
| --- | --- |
| ID | GOAL-ONE-COMMAND |
| Status | Accepted |

People, agents and CI set up, build, test, check and release any repository through the same command.

---

<a id="01MAT5N01P6ZVXEPPQ68CXH8P9"></a>

### Only what is declared exists

| Type | Goal |
| --- | --- |
| ID | GOAL-DECLARED-ONLY |
| Status | Accepted |

`dev.toml` shows everything a repository can do. `dev` has no built-in tasks, variants, groups or tool integrations.

---

<a id="01MAT5N01PYARN41ZQCC1CHX0R"></a>

### Native tools keep their jobs

| Type | Goal |
| --- | --- |
| ID | GOAL-NATIVE-TOOLS |
| Status | Accepted |

Native tools compile code, manage intermediate files and resolve dependencies. They remain usable without `dev`. Across trusted worktrees of one clone, `dev` can reuse a completed task's result.

---

<a id="01MAT5N01PBV48A545AA8XH14W"></a>

### Nobody has a reason to go around dev

| Type | Goal |
| --- | --- |
| ID | GOAL-NO-BYPASS |
| Status | Accepted |

Everything goes through `dev`. Arguments and long-running tasks work as they do with the direct command.

---

<a id="01MAT5N01P7JXDRD7YVDRWR5Y2"></a>

### Plans are inspectable

| Type | Goal |
| --- | --- |
| ID | GOAL-INSPECTABLE |
| Status | Accepted |

A person or a program can see the exact commands before they run, as text or as structured data.

---

<a id="01MAT5N01P406HQ8W6GKS5ZZZX"></a>

### Heavy work shares one machine

| Type | Goal |
| --- | --- |
| ID | GOAL-SHARED-MACHINE |
| Status | Accepted |

Tasks from several agents and worktrees share a machine without overloading it, and measurements can run alone.

---

<a id="01MAT5N01PDHBE822B18S06DGQ"></a>

### A stopped release can be finished

| Type | Goal |
| --- | --- |
| ID | GOAL-RESUMABLE-RELEASE |
| Status | Accepted |

A release that stops at any step can be run again, and it never publishes a different commit under the same version.

## Scope

---

<a id="01MAT5N01PDFTK72PWDER81NHX"></a>

### Leave these features out of v1

| Type | Decision |
| --- | --- |
| ID | ADR-SCOPE |
| Status | Accepted |
| Justifies | [GOAL-NATIVE-TOOLS](#01MAT5N01PYARN41ZQCC1CHX0R) |

v1 excludes:

- knowledge of any language, build tool or package manager
- caching intermediate compilation steps, sharing results across clones or distributing execution
- an adapter registry
- pinning or downloading versions of `dev` for each repository
- a changelog file, because the notes are in the GitHub release
- generated combinations of variants
- installing tools or generating CI workflows

---

<a id="01MAT5N01PYX1PGB0WPZB0GSHQ"></a>

### Build a feature when a named repository needs it

| Type | Decision |
| --- | --- |
| ID | ADR-BUILD-ON-DEMAND |
| Status | Accepted |
| Justifies | [GOAL-ONE-COMMAND](#01MAT5N01P9XRN4A1CK1BQ97FY) |

A described feature is built only when a named repository needs it. Each version is used in real repositories before work on the next one starts. Non-goal: completing these documents for their own sake.

---

<a id="01MAVSCXQ8WBB21ZPDW9488HE8"></a>

### Call it 1.0 when the repositories run on it

| Type | Decision |
| --- | --- |
| ID | ADR-VERSION-ONE |
| Status | Accepted |
| Justifies | [GOAL-ONE-COMMAND](#01MAT5N01P9XRN4A1CK1BQ97FY) |

Version 1.0.0 means three things:

- zban and mara release with `dev`.
- The built-in queue has replaced Berth.
- `dev.toml` and the JSON output change only with a new major version.

Running monorepos without Nx is not part of it, nor is any feature that no named repository needs. nx-rust does not have to move either, because it may end when mara and ripple no longer need it. Berth does not move its releases to `dev`, because the queue replaces it.

---

<a id="01MAT5N01P0AGVQE8BXRSTDJHV"></a>

### Keep Nx where it compiles the project

| Type | Decision |
| --- | --- |
| ID | ADR-NX-WHERE-IT-COMPILES |
| Status | Accepted |
| Justifies | [GOAL-NATIVE-TOOLS](#01MAT5N01PYARN41ZQCC1CHX0R) |

A repository whose build needs Nx keeps it, such as an Angular monorepo. Mara used Nx only to order, cache and select its commands, so since 2026-12-28 its `dev.toml` files call Cargo, TypeScript and the other tools directly. `dev` sees Nx as one command, and Nx keeps its graph, plugins and cache. Rejected: special support for Nx in `dev`.
