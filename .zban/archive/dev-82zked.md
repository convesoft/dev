---
title: Let dev npm read the dist-tags with pnpm in a job of GitHub
status: done
type: bug
related:
  - dev-sg8zd9
created_at: 2026-12-27T21:12:35Z
closed_at: 2026-12-27T21:13:47Z
---

Goal: `dev npm publish` works with `client = "pnpm"` in the job of a workflow that may publish.

`pnpm dist-tag ls` uses Trusted Publishing since 12.12.1, and writes what it does there on standard output, before the dist-tags. `read_tags` in `npm/client.blood` refuses such a line with "its dist-tags are not readable". Found with `dev npm` 0.4.1 on 2026-12-27.

| Environment | pnpm | Line on standard output |
| --- | --- | --- |
| A GitHub job with `id-token: write` | 12.12.1 to 12.31 | `GET https://... 200 1ms` |
| A GitHub job without it | 12.12.1 to 12.26 | `[WARN] Skipped OIDC: ...` |
| `NPM_ID_TOKEN`, as in GitLab | 12.12.1 to 12.26 | `[WARN] Skipped OIDC: ...` if the token does not fit |

`pnpm --version`, `pnpm view --json` and `pnpm add` write the same as without these variables, and ask for no token. Other warnings of pnpm go to standard error.

- [x] No call whose output `dev-npm` reads gets the variables with which a client logs in as the workflow
- [x] `publish` still gets them
- [x] The strict reading of the dist-tags stays
- [x] A test with the real pnpm has a token service, and fails without the fix
- [x] A test without pnpm covers the same, because CI has none

## Summary of Changes

`run_at` in `npm/client.blood` withholds `GITHUB_ACTIONS`, `ACTIONS_ID_TOKEN_REQUEST_URL`, `ACTIONS_ID_TOKEN_REQUEST_TOKEN` and `NPM_ID_TOKEN` from each call whose output the program reads, and from the commands that `verify` runs. `publish` keeps them. Items: REQ-NPM-ASK, REQ-NPM-PUBLISH, REQ-NPM-CLIENT.

Proof: `dev test test_pnpm_publishes_from_a_workflow test_only_publishing_can_log_in_as_the_workflow` failed before the change with the message above, and passes after it. The first one also passes with pnpm 12.1.0, 12.12.1, 12.21.0, 12.25.1 and 12.31.0.

Ruled out:

- Withholding only the variables of the token service. pnpm 12.12.1 to 12.26 then write `[WARN] Skipped OIDC` instead.
- `--loglevel=error`. It gives a clean output with every version tried, but pnpm still asks for a right to publish that a question does not need.
- Skipping unknown lines, because the strict reading protects against wrong answers of a registry.
