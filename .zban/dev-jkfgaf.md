---
title: Let extensions describe task inputs and outputs
status: in-progress
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-hyb8v7
created_at: 2027-01-01T20:45:36Z
---

Define an optional, versioned way to describe a resolved invocation before execution. Cover files and additions, tool identities, relevant environment, consumed outputs, and promised output paths. Let the extension decline reuse. Keep tool-specific rules outside dev.

Extend REQ-EXTENSION-TASK with REQ-EXTENSION-INPUTS. Preserve the existing invocation for older extensions.

- [ ] Wait for dev-hyb8v7. Work in `dev/extension.blood`, `dev/execute.blood`, `docs/adapters.mara.md`.
- [ ] Demonstrate the description protocol with a fixture extension and document compatibility for existing extensions.
- [ ] **Unit.** Add `test_extension_task` cases for supported, unknown, malformed, and declined descriptions. Check argument boundaries, working directory, variants, and project context. Reject output paths outside the allowed destination.
- [ ] **Live.** Run `dev test test_extension_task` with a fixture extension. Compare what it describes with what it executes. An older extension runs normally without accidental probe actions or a cached verdict.
- [ ] **Work count.** Count fixture calls against the existing extension path. Allow at most one description per resolved invocation and zero extra task executions.
