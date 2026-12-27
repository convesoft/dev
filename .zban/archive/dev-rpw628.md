---
title: Refuse direct commands of agents
status: done
type: feature
created_at: 2026-12-27T13:00:42Z
closed_at: 2026-12-27T16:46:51Z
---

Goal: an agent that calls a heavy command directly is told which call of `dev` to use.

Items: REQ-GUARD-REFUSE, REQ-GUARD-OPEN, ADR-GUARD-REFUSES.

It covers Claude Code, Codex and Antigravity, as Berth does.

## Deferred

The operator deferred this on 2026-12-27. Trigger: agents often start heavy commands directly in repositories that have `dev`. Until then, `AGENTS.md` of each repository tells them to use `dev`.

A finished version without an independent review is on the branch `feat/guard-hook` at 620fff6, pull request 7. It has the hook for the three agents, `dev hook install` and `uninstall`, and tests. Known limits: nobody has seen a refusal inside a running agent, and a `dev.toml` with `[guard]` does not load in an older `dev`.

In the two weeks before, the agents of one kind on one machine started about 1,700 heavy commands directly. Most of those repositories had no `dev` yet, so the number says little about the need.

## Taken up again

The operator deferred this earlier on 2026-12-27. Later that day they asked for it in parallel with the npm work, as "optional hooks". Read as: nothing changes without `dev hook install`, and nothing is refused in a repository without `[guard]`.

## Summary of Changes

- `[guard] refuse` in `dev.toml`, and `hook` as a reserved name for tasks. `dev` 0.4.0 and older refuse a file with `[guard]`. So this repository cannot use it before its CI pins a later version.
- `dev hook claude|codex|antigravity` refuses a listed command. It names a task only if that task runs the same command and no other, in the same directory. Otherwise it points to `dev list`. It always names `dev exec` for a command that no task fits. Whatever fails, it exits with 0 and prints nothing.
- `dev hook install` and `uninstall`, with `--dry-run` (REQ-GUARD-INSTALL).

New since the version of pull request 7:

- The installed command ends with `|| true`. `dev` 0.4.0 exits with 2 on `dev hook claude`, which Claude Code reads as a refusal, so going back to an older `dev` would have blocked every command.
- `install` works if the `dev` on `PATH` is a script or program of a package manager. It asks each `dev` there for its version, and prefers a path without a version in it.
- `GEMINI_HOME` does not count. Antigravity does not read it when a person starts it.
- `berth` is no longer a known wrapper.

Proof: `dev checks` passes on the final commit.

Seen in running agents, each with a hook file that `dev hook install` wrote to a private folder: Claude Code 2.1.358, Codex 0.180.0 and Antigravity 1.6.4 each refused `heavy build --fast` and `heavy lint src`. Each then ran `dev build -- --fast` and `dev exec heavy lint src`, as the refusal says. With a `dev` that exits with 2, all three ran both commands directly. Codex skipped the hook without trust.

Not seen: Antigravity read the file from `.agents/` of a scratch repository, because a private home directory has no login. Its log shows that it loads one from `~/.gemini/config/` too. The profiles of T3 Code were not tried.

Decided:

- An entry matches the first words of a command, not words further on, so that a refusal is easy to predict.
- `dev` does not write the trust entry of Codex. Its hash comes from Codex alone, so `install` names the step `/hooks` instead.
- Under npx, `install` stops, because npm deletes that copy at some time.
- Command substitutions are read, because skipping them needs the same reader. Backquotes, here-documents, `eval` and `xargs` are not.

- Three reviews showed that a guessed task can publish or build something else, so the hook no longer guesses.
- A directory after a conditional `cd` counts as unknown, and then the command runs. Compared with Bash on 40,000 random lines with existing directories: no command was refused that Bash ran outside the guarded repository. Repeated on the final reader with many more substitutions: none again. Up to 1,850 that ran inside were let through.
