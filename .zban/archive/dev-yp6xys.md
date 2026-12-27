---
title: Give the release notes titles, icons and thanks
status: done
type: feature
parent: dev-kxj5m7
created_at: 2026-12-27T12:23:52Z
closed_at: 2026-12-27T12:26:29Z
---

Goal: the notes that `dev release plan` prints and `dev release publish` puts on GitHub have a title with version and date, a heading with an icon for each kind, bold scopes and a list of the people, like those of Nx.

Items: REQ-RELEASE-NOTES.

Decided: the date is that of the released commit in UTC, so a rerun writes the same notes. People are listed by name without `@`, because that needs a lookup at GitHub and the notes notify nobody. There is no configuration and there are no templates.

- [x] Change the contract
- [x] Write the new parts, each with a test that fails without it

## Summary of Changes

- The title has the version and the UTC date of the released commit. The headings have icons, the scope is bold, and the last section thanks authors and co-authors.
- `dev` ignores the `mailmap.file`, `mailmap.blob` and output encoding that only this user has set, because they would change the notes.
- The scope is escaped together with its colon, because both can be the name of an emoji. Spaces at its ends go, also those outside ASCII, because Markdown shows no bold text that starts with one.
- Left out: `.mailmap` for the names in `Co-authored-by:` lines. Git resolves only authors without another call.
- Proof: `scripts/check.sh`, `scripts/check-assumptions.sh` and `scripts/test.sh` pass, with 228 tests of the program and 289 tests in the source. Each of 28 new rules was undone once, and a test failed each time.
