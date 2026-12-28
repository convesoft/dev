---
title: Keep inline code spans wrapped across lines of a paragraph in release notes
status: todo
type: bug
created_at: 2026-12-28T05:01:52Z
---

GitHub wraps squash commit messages at 72 characters, splitting inline code spans across consecutive lines of the same paragraph or list item (e.g. `dev\nrelease publish` and `dev test\n--root` in 0.5.0 notes). `dev/notes.blood` currently scans backticks only within a single line, escaping the split backticks and mis-pairing later backticks. Keep wrapped inline code spans within the same paragraph intact without allowing backticks to pair across paragraph, list-item, heading, or fence boundaries.
