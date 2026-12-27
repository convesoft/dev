---
title: Prepare a checkout with dev setup
status: done
type: task
priority: high
parent: dev-xkd8qa
blocked_by:
  - dev-1wr0x8
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-26T23:30:16Z
---

Goal: one command prepares a checkout or worktree.

Items: REQ-SETUP, REQ-SETUP-MAIN-CHECKOUT.

`cleanup` is out of scope.

## Tasks

- [x] Run `[setup] run` and stop at the first failure
- [x] Set `DEV_MAIN_CHECKOUT` in a worktree and in the main checkout
- [x] Mark each finished requirement `accepted` only when a linked `@mara verifies` test passes.

## Open questions

- What does `dev setup` do without a `[setup]` section? Recommendation: print that there is nothing to do and exit with 0, so one worktree hook works everywhere.
- Does setup wait in the queue? `[setup]` has no `weight`. Recommendation: no, run it directly.

## Done when

- [x] Tests run setup in a real Git worktree and in the main checkout, twice each

## Result

- A setup is one step from `dev.plan.setup`, run by the same `dev.execute.run` as a task. `dev/execute.blood` and `dev/process.blood` are unchanged.
- `dev.checkout` asks `git`, before `dev` starts to watch signals. The first version read Git's files and passed wrong paths, so it was replaced. Also ruled out: an index as the sign of a checkout, because a bare repository can have one and a new clone can lack one.
- In a linked worktree, the first path of `git worktree list` leads to the repository, and `git rev-parse --show-toplevel` there names the checkout, `core.worktree` included. The path is passed only if it leads back to the same shared Git directory.
- `DEV_MAIN_CHECKOUT` is set but empty outside a Git repository, for a bare repository, and if the repository does not name its checkout. Leaving it unset was ruled out: a value from the caller's environment would get through.
- Refused with status 2 before anything starts: a lost main checkout, a repository that does not list the worktree, and a `.git` that `git` is missing for or refuses. A worktree moved by hand needs `git worktree repair` first, because Git's answers do not tell it from an abandoned one.
- Known limit: with `--separate-git-dir=elsewhere/.git` and no `core.worktree`, a linked worktree gets `elsewhere`. Git itself treats that directory as the main checkout.
- Setup starts in the directory of `dev.toml`, like a task.

Proof: `scripts/test.sh` gives 25 and 78 passed. `scripts/check.sh` and `scripts/check-assumptions.sh` pass. Seven broken versions of `dev/checkout.blood` each fail at least one test: an unlisted worktree accepted, a checkout not checked against the repository, the variables of a hook kept, a refusal of Git taken for no repository, an ignored SIGCHLD kept, the first listed path passed as it is, and links in listed paths not resolved.

## Fixes after the third review

- `dev` recognises its own worktree in Git's list by device and file number, not by path text. A path with invalid UTF-8 can no longer pass for a similar one.
- Git gets none of the variables in `git rev-parse --local-env-vars`, so a hook or `git -c` around `dev` does not change the answer. A test compares the list with that of the installed Git.
- Proof: `scripts/test.sh`, 84 passed. Three of these tests fail on the code before the fix.
