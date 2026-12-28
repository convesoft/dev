---
title: Re-check remote tag before queued or dependent publish tasks start
status: todo
type: feature
priority: low
discovered_from: dev-j866ph
created_at: 2026-12-28T03:46:44Z
---

When a release publish task waits in the machine queue or waits on another publish task in needs, an external force-move of the remote tag after reserve() is not detected until the final check before creating the GitHub release (REQ-RELEASE-TAG-COMMIT). Reproduction: reserve a tag on commit A, let a publish task wait for a queue slot or sibling publish task, force-move the tag on the remote to commit B, then release the slot; the waiting publish task runs before the final remote tag check refuses to publish the GitHub release. Consider an optional remote tag check after long queue or dependency waits without regressing normal call counts or signal handling.
