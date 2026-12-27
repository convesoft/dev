# Adapters

Where a plain command is not enough, a repository can declare an adapter in `dev.toml` by its command. An adapter is a separate executable in any language. Likely requests are:

- list projects and their dependencies
- select affected tests
- read or write package versions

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
