---
title: Refine cancellation warning during multi-source release apply
status: todo
type: bug
priority: low
discovered_from: dev-j866ph
created_at: 2026-12-28T02:13:31Z
---

Two low-severity cancellation messaging polish items from PR #91 review (9498255):
1. In dev/release.blood, for a file-only release, a signal arriving during post-commit file verification remains pending until unwatch() and exits without printing the partial-update warning. Reproduction: send SIGTERM during verify_sources after commit_writes completes on a file-only release.
2. In dev/release.blood finish_cancelled, an interrupted active extension is listed together with already-completed extensions and the message suggests re-running dev release apply, which refuses if versions disagree; the wording should distinguish possibly-updated active sources and recommend restoring the checkout (git checkout) when versions disagree.
