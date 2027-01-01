---
title: Adopt dev merge for trusted changes after owner approval
status: draft
type: task
parent: dev-rrybxw
blocked_by:
  - dev-q5vp2f
created_at: 2027-01-01T20:45:38Z
---

Review the pilot evidence with the owner. Require explicit approval before changing any live branch policy. Keep independent review of one pinned Conventional Commit, focused tests and assumption checks. Keep external pull requests and history protection. Document rollback to the current PR path.

Propose ADR-MERGE-ADOPTION. Reconcile REQ-MERGE-PUBLISH, REQ-CI-GREEN, and existing release rules.

- [ ] Wait for dev-q5vp2f. Work in `AGENTS.md` and the repository handoff instructions.
- [ ] Keep live rules unchanged until the owner approves the pilot. Preserve the release and rollback paths after adoption.
- [ ] **Unit.** Check the proposed policy matrix with `dev test test_merge_pilot`. Only the publisher can update the protected branch through the new path. Ordinary pushes and history rewrites remain blocked.
- [ ] **Live.** In a disposable repository, demonstrate the reviewed path, the external PR path, and rollback. Record owner approval and verify the actual settings before updating agent instructions. Do not publish a release as a test.
- [ ] **Work count.** Compare with the current handoff for one approved internal submission. Expect zero internal PRs, one independent review for code, and one confirmed update. External changes still require a PR.
