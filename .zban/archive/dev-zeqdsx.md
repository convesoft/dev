---
title: Read and validate dev.toml
status: done
type: task
priority: high
parent: dev-xkd8qa
blocked_by:
  - dev-56nbfg
  - dev-byzpca
created_at: 2026-12-26T21:57:15Z
closed_at: 2026-12-26T23:17:33Z
---

Goal: `dev` turns `dev.toml` into one validated configuration before it starts anything.

Items: REQ-CONFIG-FORMAT, REQ-CONFIG-VALID, REQ-SHORT-FORM, REQ-RESERVED-NAMES, REQ-COMMAND-WORDS, ADR-NO-SHELL, ADR-FORMAT-NUMBER.

## Tasks

- [x] Parse `format`, `[task]` in both forms, and the keys that 0.1 supports
- [x] Split command strings into words with shell quoting rules
- [x] Reject invalid files, newer formats and reserved task names
- [x] Mark each finished requirement `accepted` only when a linked `@mara verifies` test passes.

## Decided

- An unknown key is an error that names the key, including a key of a later version such as `affected`.
- The command names of later versions are reserved now, so a later version breaks no repository.

## Open questions

- May `format` be missing? Recommendation: no, a file without it is invalid.
- Does `dev` work in a subdirectory? Recommendation: use the nearest `dev.toml` upward, not above the Git root, run in the root, and pass arguments unchanged.
- Is a bare shell operator such as `&&` in a command an error? Without a shell it becomes an ordinary argument. Recommendation: an error that suggests a list or a script.

## Done when

- [x] Tests cover a valid file in both forms and every rejected case, and show that a rejected file starts no process

## Result

`dev.config.load(start)` finds and validates `dev.toml`. The parser is in `dev/config_parse.blood`, the search in `dev/config_load.blood`, the word splitter in `dev/words.blood`. REQ-CONFIG-FORMAT, REQ-SHORT-FORM and REQ-RESERVED-NAMES are accepted. REQ-CONFIG-VALID and REQ-COMMAND-WORDS stay draft until dev-1wr0x8 proves with the binary that a rejected file starts no process.

Proof:

- `blood test`: 25 passed. `scripts/test.sh`: 21 passed. `scripts/check-assumptions.sh`: passes.
- `scripts/check.sh`: one finding, `unwired_export` for `load`, because nothing calls it before dev-1wr0x8. With a `main` that calls it, in a scratch copy, the check has 0 findings.
- 21 deliberate faults in the format, names, keys, args, variants, search and word rules each make a test fail.

Choices:

- An operator counts at the start or end of a word, and after a leading file descriptor (`2>file`). Inside a word it is ordinary text, so `http://host/?a=1&b=2` needs no quotes, and `a>b` is accepted too.
- A line break between words is whitespace. A trailing backslash is an error.
- `args` without a command, a variant that has nothing to run after merging, an empty `cwd`, an invalid variable name and a NUL character are errors.
- `needs = []` is valid where something else runs. In a variant it removes the needs of the task.
- Only syntax errors give a line number. Other messages give the key, such as `task.test.variant.release.args`.
- Tried and removed: checking the args of a task again for a variant that keeps its command. The check of the task already covers it.

`dev/main.blood` now loads the file and reports what is wrong with it, so `scripts/check.sh` has 0 findings. It starts no process at all. dev-1wr0x8 repeats the check of a rejected file once the binary can run tasks. The registered `test` command runs `blood test` too.

## Review, 2026-12-27

A review of 88cb09e found five defects. All are fixed: a clean machine did not fetch the `toml` package, a `dev.toml` that is a pipe hung, unquoted parentheses and operators next to empty quotes were accepted, and one test failed with `TMPDIR` inside the repository. It compared 5,000 generated commands with `sh` and found no other difference in quoting.
