---
title: Measure wasted verification across independent clones
status: draft
type: task
priority: deferred
blocked_by:
  - dev-q5vp2f
discovered_from: dev-rrybxw
created_at: 2027-01-01T20:45:38Z
---

Only investigate when separate clones contend for the same target. Quantify retries before considering a designated publisher and temporary branches. Cover authorization, offline recovery, duplicate submissions, results, and cleanup in any recommendation.

Review REQ-MERGE-PUBLISH and ADR-NO-DAEMON. Keep multi-machine coordination undecided.

- [ ] Wait for dev-q5vp2f. Work in a disposable Git remote and the evidence in this issue.
- [ ] Report whether repeats justify a shared publisher. Leave remote coordination out of the pilot.
- [ ] **Unit.** Check that two candidates for the same old base cannot both advance that base. Preserve each clone’s independent queue.
- [ ] **Live.** Submit from two clones with `dev merge` against a disposable bare remote. Hold both after verification, release them, and compare the final history with serial submissions.
- [ ] **Work count.** Record retries and repeated checks versus serial submission. Require zero lost commits and at most one recheck for a single competing update.
