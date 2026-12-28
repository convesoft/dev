---
title: Write release resume message through a bounded child writer on cancellation
status: todo
type: bug
priority: low
discovered_from: dev-j866ph
created_at: 2026-12-28T03:57:09Z
---

In dev/publish.blood write_resume(), checking POLLOUT on stderr before writing can drop a short resume message on a 1-page pipe (4096 bytes) that already holds a short queue line, because Linux pipe poll() reports POLLOUT only when a free pipe buffer slot exists even if the current page still has bytes left. Reproduction: redirect stderr to a 1-page pipe (F_SETPIPE_SZ=4096), emit a short queue notification, cancel a release publish run with SIGTERM before draining the pipe; write_resume waits 1s for POLLOUT and drops the resume line instead of writing it via a bounded child writer.
