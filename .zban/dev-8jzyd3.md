---
title: Show in the notes what a breaking change asks of the user
status: draft
type: feature
parent: dev-bx7y99
discovered_from: dev-922h16
created_at: 2026-12-27T17:39:39Z
---

Goal: whoever upgrades reads in the release notes what they must do, and the author writes it in the pull request of the change.

Items: REQ-RELEASE-NOTES.

Today the notes list a breaking change only by the first line of its commit. The text after `BREAKING CHANGE:` makes the version rise, but nobody sees it.

- [ ] Below the line of a breaking change, the notes show the text after `BREAKING CHANGE:` or `BREAKING-CHANGE:`, indented
- [ ] The text can have several lines, with lists and code
- [ ] It ends where the explanation ends: at a heading, a line `---`, a `Co-authored-by:` line or the end. A squashed message holds the whole description of the pull request, so more follows
- [ ] It cannot hide the rest of the notes, such as with an open comment or code block, and it notifies nobody with `@name`
- [ ] A commit with `!` and without the text looks as it does now

Nx ends the text at the same places. release-please, git-cliff and Nx all have the text. The operator liked this on 2026-12-27.

The operator put this into version 0.5 on 2026-12-27, because removing `--affected` (dev-yw30x7) needs steps for an upgrade. Until it is built, edit the release on GitHub after publishing, because `dev` never changes a finished one.

`dev/notes.blood` writes what is published, so this gets `thermo-nuclear-review`.
