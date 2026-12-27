---
title: Prepare the machine once with its own setup command
status: draft
type: feature
priority: deferred
related:
  - dev-bx7y99
created_at: 2026-12-27T19:22:04Z
---

Build this only when it is needed. The operator deferred it on 2026-12-27.

Trigger: a repository has a slow step that a machine needs once, not each worktree.

```toml
[setup]
machine = "scripts/install-big-sdk.sh"   # skipped in worktrees
run = "pnpm install --frozen-lockfile"   # every checkout and worktree
```

- [ ] `dev setup` runs `machine` before `run` in the main checkout, and skips it in a worktree
- [ ] `dev setup --machine` runs only that step, anywhere

Found with bor, whose `mara code add blood` fills a cache in the home folder. It stays in `run`: with the grammar there it takes 0.02 seconds, and a branch can pin a newer grammar, which its worktree then needs. Soufflé in mara has a cache of its own in the same way.

Not in `[doctor]`: `dev doctor` only reports what is missing and changes nothing.
