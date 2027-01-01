---
title: Evaluate file tracing for commands without an extension
status: draft
type: task
priority: deferred
blocked_by:
  - dev-q5vp2f
discovered_from: dev-rrybxw
created_at: 2027-01-01T20:45:38Z
---

Only investigate if the pilot shows substantial repeated work for unknown inputs. Compare observed reads with project fingerprints while all real tasks still run. Do not enable skipping on predictions.

Review REQ-CACHE-ELIGIBILITY and ADR-AFFECTED-BY before proposing broader reuse.

- [ ] Wait for dev-q5vp2f. Work in a disposable experiment and the evidence in this issue.
- [ ] Report where tracing would save work and which tasks must still run every time.
- [ ] **Unit.** Cover new files, missing paths, directory listings, ignored files, subprocesses, tool changes, and inherited settings. Mark unobservable inputs as unknown.
- [ ] **Live.** Replay the same edits with `dev verify --fresh` and compare predictions with actual verdicts and outputs. Record disagreements and unsupported inputs.
- [ ] **Work count.** Report overhead, potential saved executions, and wrong hits versus the same workload without tracing. Any false hit rules out enabling that prediction.
