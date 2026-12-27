---
title: Show in the notes what a breaking change asks of the user
status: done
type: feature
parent: dev-bx7y99
discovered_from: dev-922h16
created_at: 2026-12-27T17:39:39Z
closed_at: 2026-12-27T21:20:33Z
---

Goal: whoever upgrades reads in the release notes what they must do, and the author writes it in the pull request of the change.

Items: REQ-RELEASE-NOTES.

Today the notes list a breaking change only by the first line of its commit. The text after `BREAKING CHANGE:` makes the version rise, but nobody sees it.

- [x] Below the line of a breaking change, the notes show the text after `BREAKING CHANGE:` or `BREAKING-CHANGE:`, indented
- [x] The text can have several lines, with lists and code
- [x] It ends where the explanation ends: at a heading, a line `---`, a `Co-authored-by:` line or the end. A squashed message holds the whole description of the pull request, so more follows
- [x] It cannot hide the rest of the notes, such as with an open comment or code block, and it notifies nobody with `@name`
- [x] A commit with `!` and without the text looks as it does now

Nx ends the text at the same places. release-please, git-cliff and Nx all have the text. The operator liked this on 2026-12-27.

The operator put this into version 0.5 on 2026-12-27, because removing `--affected` (dev-yw30x7) needs steps for an upgrade. Until it is built, edit the release on GitHub after publishing, because `dev` never changes a finished one.

`dev/notes.blood` writes what is published, so this gets `thermo-nuclear-review`.

## Summary of Changes

- `dev/notes.blood` shows the text below the line of a breaking change. It writes lists and code blocks anew, with its own indentation and a fence longer than any in the code. Code within a line stays, and every other line shows as written, as a subject does.
- Several texts in one message all show. A code block that nothing closes is text, so a heading after it still ends the explanation.
- REQ-RELEASE-NOTES has the contract, and `docs/releases.mara.md` shows the author how to write the text.
- Ruled out: passing the Markdown through and only closing what is open. Raw HTML, tables, headings made by a line below and link definitions would each need a rule of their own, and a missed one hides the notes.
- Ruled out: showing all as plain text, because steps need lists and code to copy. Also an invisible character after `@` in code, because it would break a copied command such as `npm i @scope/pkg`. GitHub notifies nobody there.
- Proof: four new tests in `dev/notes_tests.blood` and `test_explanation_of_a_breaking_change` in `dev/tests/test_release.py`. With the old code, all fail except the one that a change without a text looks as before. `dev test`, `dev check` and `dev check --variant assumptions` pass.
- Proof on GitHub: its Markdown API rendered 300 random explanations made of open comments, fences, HTML, lists and names. Every commit stayed an item of its own, and no name became a link.

After the review of the first version:

- A tab in a fenced block of an item keeps the columns that the item does not take. An item that starts with code without a fence stays code.
- `Signed-off-by:` and other lines that name a person with an address end the text too. Otherwise the notes would show the address.
- Left as it is: 10,000 fences that nothing closes, in a message of 60 KB, take 2 seconds in a release build.

After the second review, a comparison with markdown-it 14 took 3,200 random texts with nested lists, fences, code without a fence, tabs and blanks at the end of lines. The notes held the same code as the text in all of them. Before these fixes, about 30 of 100 differed, most by a lost blank at the end of a line. A line such as `group-by: "@timestamp"` does not end the text, and a heading ends an item with an open block.
