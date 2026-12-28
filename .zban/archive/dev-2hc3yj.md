---
title: Keep inline code spans wrapped across lines of a paragraph in release notes
status: done
type: bug
created_at: 2026-12-28T05:01:52Z
closed_at: 2026-12-28T05:30:24Z
---

GitHub wraps squash commit messages at 72 characters, splitting inline code spans across consecutive lines of the same paragraph or list item (e.g. `dev\nrelease publish` and `dev test\n--root` in 0.5.0 notes). `dev/notes.blood` currently scans backticks only within a single line, escaping the split backticks and mis-pairing later backticks. Keep wrapped inline code spans within the same paragraph intact without allowing backticks to pair across paragraph, list-item, heading, or fence boundaries.

## Verification

- Landed in PR #104 (`https://github.com/convesoft/dev/pull/104`, squash-merged to `main` as `13ea9a9`).
- Updated `dev/notes.blood` (`ParaLine`, `flush_paragraph`, `breaks_paragraph`, `is_underline_bar`, `is_thematic_bar`, `push_explanation`), `dev/notes_tests.blood`, and `docs/releases.mara.md` (`REQ-RELEASE-NOTES`).
- Local verification on reviewed head `8a531a3`:
  - `dev check`: passed (0 lint findings).
  - `dev check --variant assumptions`: passed (0 errors, 0 warnings).
  - `blood test`: 210/210 passed.
  - `dev build` + `DEV=$PWD/dist/dev dev test test_release`: 31/31 passed.
  - Full `dev checks` (with native `pnpm` in `$TMPDIR`, per `dev-302be0`): 511/511 program tests + 210/210 Blood tests (721/721 source tests run and passed).
  - `dist/dev release plan` for 0.5.0: zero escaped backticks or `\--` in #100 and #101.
  - Earlier-tag comparison (`v0.2.0` through `v0.4.3`, all 10 tags vs `dev` 0.4.3): byte-for-byte identical notes on all 10 tags.
  - Mara `govern-verification` (`verification-changes`, `test-changes`, `tests-passed` gate on `REQ-RELEASE-NOTES`): complete, 0 losses, gate passed.
- Independent `thermo-nuclear-review` (Codex `gpt-6.3-astra`, `high`) on exact pushed head `8a531a3c2edc097232c5d51505f24a6cd275d859` (thread `thread:delegated-task:command%3Amcp%3Ac629e1f0-f824-440e-9d47-c050da2ab2cc%3Adelegate-task%3Areview-pr104-8a531a3`): **CLEAN** (0 blocking, high, medium, or low findings).
- CI on `8a531a3`: 3/3 passed (`Test (linux-x86_64)`, `Test (linux-arm64)`, required check).

## Tried and ruled out

- Truncating list `levels` and setting `open = false` on structural lines (`breaks_paragraph`) risked turning 4-space continuation lines after bare list markers (`-`) or blockquotes (`>`) into unescaped indented code blocks; keeping `levels` and `open` identical to `main` and only flushing `para` preserves escaping and indentation.
- Lookahead `next_underlines` before `---` misclassified a trailing `---` explanation terminator as a heading underline and split a valid wrapped span immediately above it; removing the lookahead and letting underline bars (`=`, `==`, `===`, `-`, `--`, `---`) break `para` directly in `breaks_paragraph` handles both Setext headings and trailing separators cleanly.
