# AGENTS.md

## Project

`dev` is one command to set up, build, test, check and release any repository. It runs the commands a repository declares in `dev.toml` and knows nothing about languages or build tools. It is a native binary written in [Blood](https://github.com/anomalyco/blood).

Use `$increment` for each issue. This file takes precedence.

## Commands

`dev.toml` declares these, and `dev list` shows them. Without `dev`, call the scripts. CI does that on each pull request and on `main`, on x86-64 and on ARM64.

| Command | Script | Time | Checks |
| --- | --- | --- | --- |
| `dev test [TEST...]` | `scripts/test.sh [TEST...]` | 20 s | Runs the Blood tests, then commands, signals and terminals for real. With names, only those of the second kind. Without names, it also fails when a test in the source did not run or was skipped |
| `dev check` | `scripts/check.sh` | 1 s | Types and lint of the Blood code. Runs no tests |
| `dev check --variant assumptions` | `scripts/check-assumptions.sh` | 1 s | Issues, requirements and their links to code. Runs no tests |

`dev checks` runs all three. `dev doctor` names the programs that are missing, except Blood, because the scripts also find it in `~/.blood/bin`.

They need Linux on x86-64 or ARM64, Python 3, Clang 16 or later, Node 26.1 or later, `mara` 0.4.1-rc.4 or later, `zban`, `berth`, and Blood 0.0.25 in `~/.blood/bin` or on `PATH`. Run `mara code add blood` and `mara code add python` once per machine to fetch the grammars that `.mara/config.toml` pins.

`dev build` builds the static program of a release in `dist/`, for the processor of the machine, which also needs musl-dev and lld. `DEV=dist/dev scripts/test.sh` tests it, as CI does.

`test` replaces `reports/` on each run. `mara results read` reads `reports/blood.json` with `--reporter blood`, and `reports/program.xml` with `--reporter pytest` (JUnit, family `xunit1`). After a full run, `reports/cases.json` holds the cases of both under the candidate `this-run`.

## Verification

- Before handing in a change to code, requirements or checks, use `$govern-verification` with the scope `change`. Compare with the merge base, or with the branch below in a stack.
- A test counts for a contract only if it ran and passed. `test` checks that for every test, so put `@mara verifies` directly above a test, not on a helper or a class.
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

## The first release on npm

npm accepts a Trusted Publisher only for a package that exists. While one of the three packages is missing, `release.yml` stops before it builds anything, and a dry run only warns. There is no npm token anywhere. The operator does this once, after the repository is public and a dry run on `main` passed:

1. Create the GitHub environment `release`, which only `main` can use and the operator approves. Without this step, GitHub creates it without any protection.

   ```sh
   gh api -X PUT repos/convesoft/dev/environments/release --input - <<END
   {"reviewers": [{"type": "User", "id": $(gh api user --jq .id)}],
    "deployment_branch_policy": {"protected_branches": false, "custom_branch_policies": true}}
   END
   gh api -X POST repos/convesoft/dev/environments/release/deployment-branch-policies -f name=main -f type=branch
   ```

2. Publish a placeholder of each package and name the workflow as its publisher. This needs npm 11.15 or later and two-factor authentication.

   ```sh
   npm login
   bash -e <<'END'
   for name in dev-linux-x64 dev-linux-arm64 dev; do
     folder="$(mktemp -d)"
     echo "{\"name\": \"@convesoft/$name\", \"version\": \"0.0.0-bootstrap.0\", \"description\": \"Placeholder\", \"license\": \"MIT OR Apache-2.0\", \"os\": [\"none\"]}" >"$folder/package.json"
     npm publish "$folder" --access public --tag bootstrap </dev/tty
     npm trust github "@convesoft/$name" --repo convesoft/dev --file release.yml --env release --allow-publish </dev/tty
   done
   END
   ```

   Nobody can install a placeholder by accident, because it fits no system. The commands stop at the first failure. Then run only the ones that are missing.

3. Check that `npm trust list PACKAGE` names `release.yml` for each of the three packages. `release.yml` cannot check this, and would stop after the tag.
4. Finish the release within two days. After that, npm drops a publisher that has not published yet. Then find it with `npm trust list PACKAGE`, remove it with `npm trust revoke --id ID PACKAGE` and add it again.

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

- Keep knowledge of specific languages, build tools and package managers out of `dev`. A repository's `dev.toml` holds it.
- Blood is pre-alpha and breaks compatibility between releases. Pin the compiler version and upgrade it as a change of its own.
- `dev/tests/run.py` runs unittest and writes the report in the form of pytest, because Mara has no reader for unittest. A Blood file with tests must end in `_tests.blood`, or `scripts/check-results.py` does not pass it to Mara.
