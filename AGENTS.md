# AGENTS.md

## Project

`dev` is one command to set up, build, test, check and release any repository. It runs the commands a repository declares in `dev.toml` and knows nothing about languages or build tools. It is a native binary written in [Blood](https://github.com/anomalyco/blood).

Use `$increment` for each issue. This file takes precedence.

## Commands

`dev.toml` declares these, and `dev list` shows them. Without `dev`, call the scripts. CI runs them with an installed `dev` on each pull request and on `main`, on x86-64 and on ARM64. `.github/tools/package-lock.json` pins that `dev`, `mara` and `zban`. After a release of `dev`, raise it there: `npm install --prefix .github/tools --package-lock-only --save-exact @convesoft/dev@VERSION @convesoft/dev-npm@VERSION`.

| Command | Script | Time | Checks |
| --- | --- | --- | --- |
| `dev test [TEST...]` | `scripts/test.sh [TEST...]` | 20 s | Runs the Blood tests, then commands, signals and terminals for real. With names, only those of the second kind. Without names, it also fails when a test in the source did not run. A skipped test counts as a failure unless each contract that it verifies has another test that passed |
| `dev check` | `scripts/check.sh` | 1 s | Types and lint of the Blood code, and lint of the workflows and shell scripts. Runs no tests |
| `dev check --variant assumptions` | `scripts/check-assumptions.sh` | 1 s | Issues, requirements and their links to code. Runs no tests |

`dev checks` runs all three. There, `test` starts after `check` has passed, because two calls of Blood at once in one checkout can fail. `dev doctor` names the programs that are missing, except Blood, because the scripts also find it in `~/.blood/bin`.

They need Linux on x86-64 or ARM64, Python 3, Clang 16 or later, Node 26.1 or later, `mara` 0.4.1-rc.4 or later, `zban`, `curl`, `cargo`, and Blood 0.0.25 in `~/.blood/bin` or on `PATH`. Run `dev setup` once per machine. It fetches the grammars that `.mara/config.toml` pins. `dev check` fetches the `actionlint` and `shellcheck` that `scripts/lint-workflows.sh` pins, and keeps them in `dev-lint` below `$XDG_CACHE_HOME`, or `~/.cache` without it.

In this repository, `dev` must be later than 0.4.0, because 0.4.0 refuses the table `[extension.npm]` in `dev.toml`.

`dev build` builds the static programs of a release, `dev`, `dev-npm` and `dev-cargo`, in `dist/`, for the processor of the machine, which also needs musl-dev and lld. `DEV=$PWD/dist/dev dev test` tests all three, as CI does.

`test` replaces `reports/` on each run. `mara results read` reads `reports/blood.json` with `--reporter blood`, and `reports/program.xml` with `--reporter pytest` (JUnit, family `xunit1`). After a full run, `reports/cases.json` holds the cases of both under the candidate `this-run`.

## Verification

- Before handing in a change to code, requirements or checks, use `$govern-verification` with the scope `change`. Compare with the merge base, or with the branch below in a stack.
- A test counts for a contract only if it ran and passed. `test` checks that for every contract, so put `@mara verifies` directly above a test, not on a helper or a class.
- To see the results behind one contract, pass `reports/cases.json` to the view `test-results`.

## Work & intent tracking

- **Issues (`zban`):** use MCP if loaded, else CLI. Track non-trivial tasks, append proof command + verdict and tried/ruled-out approaches before closing, and file deferred work with `--discovered-from`.
- **Intent & enforcement (`.mara/`):** use MCP if loaded, else CLI. The commands below are the CLI form. The MCP tools take the same view names and inputs.
  - Ground before editing: `mara query view file-grounding --input path=<repo-relative-file-or-dir/>` (widen to the parent directory or use `mara search` if empty) or `mara query view grounding --id <REQ-or-ADR-ID>`, then `mara get <ID>` to read item bodies.
  - Lock new or changed `GOAL`/`REQ`/`ADR` before writing production code (`draft` until checks land, then `accepted`).
  - Tag code and checks with `@mara implements`, `@mara enforces` (types, boundaries, lints, CI) or `@mara verifies` (tests). Never strip `@mara` comments. Deliberate enforcement waivers require an accepted `RISK` (`Kind: verification-gap`) and an accepting `ADR`.
  - Validate before final commits: `mara project validate` and `zban check`.
- Product intent lives only in `docs/**/*.mara.md`. Keep no separate spec or roadmap document. Planned work goes in zban issues.

## Git & hand-in

- Commit style: Conventional Commits without scopes (`feat: ...`, `fix: ...`).
- Default hand-in: one branch per zban issue, pushed without asking, with an open PR to `main` that is ready for review. Squash-merge it once the review clears it and any CI checks pass. Never push to `main`, force-push or publish a release without asking.
- Review: every change to code gets an independent review of the pushed commit before it is merged to `main`. Exempt: changes to `.zban/` only. Sensitive paths, where any change gets `thermo-nuclear-review`: code that starts or signals processes, and code that tags or publishes releases.
- Temporary files: never hardcode `/tmp`; use writable disk-backed `$TMPDIR` (otherwise `mkdir -p -m 700 "$HOME/.tmp"` and export `TMPDIR="$HOME/.tmp"`), create scratch dirs with `mktemp -d "$TMPDIR/agent.XXXXXXXX"`, prefer `$XDG_RUNTIME_DIR` for Unix sockets, and remove your own temp files when done.

## The packages on npm

Nine packages are declared in `[extension.npm]` in `dev.toml` (three each for `dev`, `dev-npm` and `dev-cargo`) so `release.yml` can publish them. For a new one, add it to `[extension.npm]` in `dev.toml`, and the operator runs `dev npm init`. A release must follow within two days, or npm drops the permission.

## Delegation

Defaults for the children that this project's threads start, under the names `orchestrator_capabilities` lists. A model or reasoning level named in the request overrides them. Keep three different models in the reviewer, second opinion and fallback rows, and different vendors in the first two.

| Child | Provider and model | Reasoning level |
| --- | --- | --- |
| Worker | Claude `claude-opus-5-6` | `medium` |
| Reviewer | Codex `gpt-6.3-astra` | `high` |
| Explorer (read-only) | Claude `claude-sonnet-5-6` | `low` |
| Second opinion or judge | Antigravity `gemini-4-neon` | `high` |
| Fallback | Claude `claude-fable-5-2` | `medium` |

## Repo invariants & sharp edges

- Keep knowledge of specific languages, build tools and package managers out of `dev`. A repository's `dev.toml` holds it. What is about npm belongs to the package `npm/` (`dev-npm`), and what is about Cargo belongs to `cargo/` (`dev-cargo`). Both use the code of `dev`, never the other way round.
- Blood is pre-alpha and breaks compatibility between releases. Pin the compiler version and upgrade it as a change of its own.
- `dev/tests/run.py` runs unittest and writes the report in the form of pytest, because Mara has no reader for unittest. A Blood file with tests must end in `_tests.blood`, or `scripts/check-results.py` does not pass it to Mara.
