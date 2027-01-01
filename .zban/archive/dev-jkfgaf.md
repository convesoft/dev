---
title: Let extensions describe task inputs and outputs
status: done
type: feature
parent: dev-rrybxw
blocked_by:
  - dev-hyb8v7
created_at: 2027-01-01T20:45:36Z
closed_at: 2027-01-01T21:38:29Z
---

Define an optional, versioned way to describe a resolved invocation before execution. Cover files and additions, tool identities, relevant environment, consumed outputs, and promised output paths. Let the extension decline reuse. Keep tool-specific rules outside dev.

Extend REQ-EXTENSION-TASK with REQ-EXTENSION-INPUTS. Preserve the existing invocation for older extensions.

- [x] Wait for dev-hyb8v7. Work in `dev/extension.blood`, `dev/execute.blood`, `docs/adapters.mara.md`.
- [x] Demonstrate the description protocol with a fixture extension and document compatibility for existing extensions.
- [x] **Unit.** Add `test_extension_task` cases for supported, unknown, malformed, and declined descriptions. Check argument boundaries, working directory, variants, and project context. Reject output paths outside the allowed destination.
- [x] **Live.** Run `dev test test_extension_task` with a fixture extension. Compare what it describes with what it executes. An older extension runs normally without accidental probe actions or a cached verdict.
- [x] **Work count.** Count fixture calls against the existing extension path. Allow at most one description per resolved invocation and zero extra task executions.

Compared f25ecd6 with 633a75b. `PATH="/usr/bin:$PATH" dev checks` passed all 749 tests, up from 742 with no losses in either Mara comparison. `dev test test_extension_task test_extension_task_inputs test_release_publish_tasks` passed 18 tests. The recorded request matched the actual project, variant, arguments, directory and environment. Invalid replies left the task's input, output and exit status intact. Cancellation released the slot without starting the task.

On a shared prerequisite, `dev all --plan --json` made zero calls. `dev all` ran the task once on each revision. The candidate made one extra call when the helper was installed, zero without it. A helper delayed for 14 seconds was reaped after five seconds and the task ran once.

An unknown probe argument could start work on an old extension. A separate PATH search could select a different installation. The chosen helper sits beside the resolved executable. The runner validates the description and leaves reuse to dev-36ykbq.

Review found that a missing interpreter can make the system try a later installation. Converting the executable path to UTF-8 also lost helpers in some directories. Three regression tests failed on 7fa5f03. The runner now skips helpers for distinct executable paths and preserves raw path bytes, including repeated entries. On 7423e0f, `PATH="/usr/bin:$PATH" dev checks` passed all 752 tests. Both Mara comparisons against f25ecd6 were complete. The shared prerequisite and five-second timeout counts stayed the same.

The reviewer reproduced four test failures with unrelated dev-hello and dev-demo installations on PATH at 5024ff7. With the fixture search paths isolated, `dev checks` passed all 752 tests even with both names on the caller's PATH. No production code changed in this follow-up.

On 3ad025c the helper was skipped for directory aliases and an absent task directory produced two errors. The alias test failed for all three spellings. The missing-directory test reproduced the extra warning. On a578359, `dev checks` passed all 755 tests with competing extension names on PATH. The runner compares both files by device and inode. The shared prerequisite had one description and one execution through hard-linked aliases, then only one execution when the second helper was removed. A missing directory produced just the directory error with status 127. Both Mara comparisons against f25ecd6 were complete.
