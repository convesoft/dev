---
title: Create npm packages and their Trusted Publisher with dev npm init
status: done
type: feature
parent: dev-a5z5we
blocked_by:
  - dev-wtgxh5
created_at: 2026-12-27T16:29:32Z
closed_at: 2026-12-27T18:27:07Z
---

Goal: the operator sets up all packages of a repository with one command and a passkey. They are tired of the steps by hand, so this is the most wanted part.

- [x] It finds the packages of the repository that npm does not have, and shows what it will do before it starts
- [x] It logs in through the browser, creates each missing package, and lets the workflow and environment of the repository publish it
- [x] It checks the result, can be run again after a stop, and says that npm drops an unused permission after two days
- [x] It never asks for a password or a code itself

Find out first, in the documentation of npm: how often npm asks for the passkey, and whether `npm stage publish` makes the placeholder version unnecessary. A guide of a third party says so since October 2026.

This needs npm also with `client = "pnpm"`: `npm trust` exists, and no such command was found in pnpm 12.21.

The names come from the same settings as for `pack` (dev-7jxs8q): each `[[extension.npm.package]]` and its platform packages. So agree on those keys before `init` is built. For ripple these are three packages, and npm has none of them yet.

## Findings

From the documentation and source of npm, read on 2026-12-27 with npm 11.21 and 12.2. Not tried unless it says so.

- `npm stage publish` creates a package that does not exist. npm then publishes a placeholder `0.0.0-stage` of its own, and the uploaded version waits for an approval. It asks for no second factor. So a placeholder of our own is unnecessary. The history of `@convesoft/dev` on npm shows this version 76 seconds before our own placeholder.
- `npm trust github` needs npm 11.15, a package that exists and a login with a second factor. It has `--dry-run` and `--json`. `npm trust list NAME` shows what there is, and can ask for the second factor too.
- npm drops a publisher that has not published within two days. It must then be removed with `npm trust revoke` and added again.
- The page for the second factor of `npm trust` offers to ask no more for 5 minutes. Whether that also covers other commands is unknown.
- The question for the second factor needs a terminal on standard input and output, so `dev-npm` must not capture the output of these calls.
- `npm login` opens the browser. With `--userconfig FILE`, the login stays out of `~/.npmrc`.
- pnpm 12 has `stage`, but no `trust`. `pnpm trust` starts another program of the system.

## Design

- `[extension.npm]` gets `workflow`, such as `release.yml`, and `environment`. Both belong to the repository, and `init` needs them.
- `[[extension.npm.package]]` gets `name` and `platforms` here. dev-7jxs8q adds the other keys.
- `init` logs in with a settings file of its own in a temporary folder, and logs out at the end.
- For each package that npm lacks, it stages a placeholder and then sets the publisher. For each that exists, it sets the publisher only if none is there, and never changes another one.

## Summary of Changes

`dev npm init [--dry-run]` creates the packages that npm lacks and lets the workflow of the repository publish them. One settings value serves all three commands. Items: REQ-NPM-SETTINGS, REQ-NPM-INIT, REQ-NPM-LOGIN, ADR-NPM-STAGE, ADR-NPM-LOGIN.

Proof, on 2026-12-27:

- `dev test`, `dev check` and `dev check --variant assumptions` pass. `dev/tests/test_npm_init.py` drives the program in a pseudo terminal against a stand-in for npm, and kills it before and after each call.
- The unchanged code of npm 11.15.0, 11.21.3 and 12.2.3 ran twice against a local stub of the registry, through a wrapper that only replaced its address. All three sent the same requests, asked for one confirmation, revoked each login and left no folder. This was done by hand and is no part of the tests.
- `init --dry-run` for the six packages of this repository, with the real registry: npm lacks `@convesoft/dev-npm-linux-x64` and `@convesoft/dev-npm-linux-arm64`.

What the source and documentation of npm say, beyond the findings above:

- `--allow-publish` and `npm stage` came together in 11.15.0. Version 11.14.1 has neither.
- `npm trust` of npm 11 refuses `--@SCOPE:registry`. Only npm 12 accepts it. So `init` names no registry for a scope, and lets npm read no file that could.
- `npm trust list --json` prints one object after the other, no list, and nothing if there is none. It cannot ask for a confirmation while its output is captured, and then fails with EOTP.
- `npm stage list` needs no second factor. It tells whether a refused placeholder was staged before.
- The website allows ten publishers for one package, and the manual of `npm trust` one. All fields are case-sensitive. An expired publisher must be deleted by hand.
- A login in the `.npmrc` of the repository outranks a new login, and `npm logout` would revoke it. So the calls use a prefix of their own too.

Rejected: publishing a placeholder, a pseudo terminal around npm, setting a publisher without a look at the others, a pause between packages, and a login in the settings of the user. The reasons are in the two decisions.

## First real run

On 2026-12-27, the operator ran `init` for the six packages of this repository, with npm 11.21.3 and a build of cd4c51d. It created `@convesoft/dev-npm-linux-x64` and `@convesoft/dev-npm-linux-arm64`, and all six now accept `release.yml` with the environment `release`. `dev-npm check` passes for all six.

- npm accepts the staged placeholder for a new package. The registry answered 404 for about 4 minutes after it, although `/-/package/NAME/dist-tags` already named `0.0.0-stage`.
- The operator missed the link for the confirmation after this wait. It expired within about 5 minutes with E404 on `/-/v1/done`. `init` failed with a clear message, and the second run did only what was left.
- The second run needed one login and one confirmation for all six packages. The 5 minutes cover `npm trust github` and `npm trust list`, also with captured output.
- Both logouts succeeded, but nobody looked whether the token is gone on the website.
- After this, `init` says what it waits for (#41), announces the confirmation, and rings the bell of the terminal.

Still unknown: whether `npm trust list` shows a publisher that expired, and how npm refuses a version that is staged already. The next release shows whether the workflow can publish.
