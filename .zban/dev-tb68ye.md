---
title: Ignore SIGXFSZ when reporting an invalid input description
status: todo
type: bug
discovered_from: dev-36ykbq
created_at: 2027-01-02T11:59:27Z
---

If standard error is a file at its size limit, `dev` can die by SIGXFSZ while it reports an invalid input description, in `attempt_quietly` in dev/execute.blood. The task then never runs. A reviewer of PR 130 found this by reading the code, and it is not reproduced yet. `report_cache` already ignores that signal for its own line.

- [ ] Reproduce it with a limited standard error file.
- [ ] Print the message in the way that `report_cache` does.
