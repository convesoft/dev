# Releases

`dev` stores nothing about a release. Each fact has one owner:

| Fact | Owner |
| --- | --- |
| Version of a package | Its manifest |
| Commit of a released version | Its Git tag |
| A release is finished | The GitHub release |
| Release notes | Computed from commits and stored in the GitHub release |

Declared commands handle manifests and packages:

```toml
[release]
tag = "v{version}"
read_version = "scripts/version.sh"
set_version = "scripts/set-version.sh {version}"
publish = "scripts/publish.sh {version}"
assets = ["dist/*.tar.gz"]
```

`tag` and `read_version` are required. `read_version` prints the version in the manifest. `set_version` updates manifests and lockfiles. `publish` must be safe to repeat, and a repository that only has a GitHub release needs none. `assets` lists files and patterns for the GitHub release. Each command is one command or a list, as in a task. They run like `[setup] run`: from the directory of `dev.toml`, with the shared `[env]` and without waiting in the queue.

This version of `dev` has only the first two of these steps:

1. Run `dev release plan` to see the next version, the notes and every command.
2. Run `dev release apply` and open a release pull request, where the versions are reviewed.
3. After the merge, run `dev release publish`.

Later, a repository with several packages can declare groups. This version of `dev` refuses them. Packages in a `fixed` group share a version. Packages in an `independent` group each get their own. In a group, the three commands may use `{project}`:

```toml
[release.group.engine]
projects = ["engine", "cli"]
versions = "fixed"
tag = "engine-v{version}"

[release.group.plugins]
projects = ["plugin-a", "plugin-b"]
versions = "independent"
tag = "{project}-v{version}"
```

## Requirements

---

<a id="01MAVHPFZEF24Q09TPEXAF47WD"></a>

### Declare how a repository is released

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-SECTION |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

`[release]` accepts `tag`, `read_version`, `set_version`, `publish` and `assets`, and needs the first two. `tag` holds `{version}` exactly once and makes a name that Git accepts and that does not start with `-`. `set_version` holds `{version}` at least once. In `set_version` and `publish`, `{version}` becomes the planned version inside its word and never adds a word.

---

<a id="01MAT5N01PMW1WQFJHXN08Z16Z"></a>

### Compute the next release without changing anything

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-PLAN |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

`dev release plan` prints the current and the next version, the notes, and every command that writes and publishes that version. `--json` prints the same as data. The only declared command it runs is `read_version`. It changes no file and no Git reference. Without a commit since the last release, it says that there is nothing to release and succeeds, also with `--version` or `--pre`.

The planned commands create a tag without a signature or a message, and push only this tag under its own name, whatever the Git configuration says.

In text, `NOTES` stands for the notes in the command that creates the GitHub release. `--json` has them in full.

---

<a id="01MAVH8D6EAH3DP2JJVVEP42MC"></a>

### Derive the next version from the commits

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-NEXT |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

The last release is the highest version among the tags that fit `tag` and that the current commit contains. Prereleases do not count. The commits since then decide what rises:

| Commits | From 1.0.0 | Below 1.0.0 |
| --- | --- | --- |
| One has `!` before the colon or names a `BREAKING CHANGE` | First number | Middle number |
| One is a `feat` | Middle number | Last number |
| Any others, also those that are no Conventional Commits | Last number | Last number |

The scope runs to its closing parenthesis, so it can hold a colon. `BREAKING CHANGE:` or `BREAKING-CHANGE:` counts at the start of any line after the first, because a squashed message has footers in the middle. It does not count in an indented line or after other words.

If the current commit contains a prerelease for a higher version, that version is next. Merge commits do not count. If the tag of the next version exists on a commit that the current one does not contain, it is an error. So is another tag beside which Git cannot create it, such as `v1.1.0/old` for `v1.1.0`, here or on the remote. A version with a number above 64 bits is an error too, in a tag, in the manifest, from the caller or as the next one. The version in the manifest does not matter here, so running `apply` twice gives the same version.

---

<a id="01MAVH8D6ECSQQ62QSMSQ6T7CB"></a>

### Release the manifest version first

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-FIRST |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

Without an earlier release, the next version is the one in the manifest. If the current commit contains a prerelease for a higher version, or for this one, that version is next.

---

<a id="01MAVH8D6EHV5EFA34NQ266N61"></a>

### Never release version 0.0.0

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-NEVER |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

If the manifest version is `0.0.0`, `plan`, `apply` and `publish` say that this repository is not released, do nothing and succeed. With `--version` or `--pre`, `plan` and `apply` stop with an error, because the first version belongs in the manifest. A prerelease of `0.0.0` is an error, because the version after it would be `0.0.0`.

---

<a id="01MAVH8D6E8JZH90X8YJYCHXYR"></a>

### Write the notes from the commits

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-NOTES |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

The notes are Markdown. They list every commit since the last release with its short hash, first the breaking changes, then the features, the fixes and all others. Each first line shows as it was written, except that `#12` stays a link, and an `@name` notifies nobody. The notes of a prerelease start at the last tag, which can be a prerelease too.

---

<a id="01MAVH8D6EZCS0Y2949T4G9HZK"></a>

### Refuse to plan from an incomplete history

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-HISTORY |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

In a shallow clone, or if the remote has a tag that fits `tag` and is missing here, `plan` and `apply` stop and print the `git fetch` command that helps. They do the same if such a tag names another object here than on the remote, and print what both name. A tag that exists only here is allowed. The remote is `origin`, or the only one. Without a remote, the local tags count.

---

<a id="01MAT5N01PQ9ZZWJ5RERVKRTMH"></a>

### Write the planned versions

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-APPLY |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev release apply` computes the same plan as `dev release plan` and runs `set_version` with the planned version. Then `read_version` must print that version, or `apply` fails. It creates no commit and no tag, and it publishes nothing. Without `set_version`, it is an error.

---

<a id="01MAT5N01P134AZJHRNJWHMPS4"></a>

### Accept a version or a prerelease from the caller

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-OVERRIDE |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`plan` and `apply` accept `--version <version>` or `--pre <label>`, but not both.

- `--version` takes a semantic version without build metadata. It must be higher than each release and prerelease that the current commit contains, and its tag must be free. It cannot be `0.0.0`.
- `--pre rc` adds `-rc.1` to the next version, or the number after the highest `rc` tag of that version.

A prerelease version makes a GitHub prerelease.

---

<a id="01MAT5N01PSYKB55J1HR8EM6CE"></a>

### Publish each unfinished version in a fixed order

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-PUBLISH |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

For each package whose manifest version is not `0.0.0` and has no finished release, `dev release publish` creates and pushes the tag, runs `publish`, and then creates the GitHub release with its notes and `assets`.

---

<a id="01MAVH8D6EHRH7KB711XHEVF1C"></a>

### Publish only what was merged

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-MERGED |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

`dev release publish` stops before it changes anything if the checkout has uncommitted changes, or if the default branch of the remote does not contain the current commit. Untracked files that Git does not ignore count as changes.

---

<a id="01MAT5N01P0RR6K87RC4FW1M9W"></a>

### Finish a release that stopped

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-RESUME |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

After `dev release publish` stops at any step, running it again on the same commit finishes the release.

---

<a id="01MAT5N01PJGW8KMAQRF53Q0ND"></a>

### Stop when the tag names another commit

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-TAG-COMMIT |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

If the tag of an unfinished release names another commit, `dev release publish` stops before it runs `publish` and prints the commit to check out.

---

<a id="01MAT5N01P60G0FG3VR7YDXW26"></a>

### Pass arguments to the publish command

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-ARGUMENTS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

Arguments after `--` go to the `publish` command, such as an npm dist-tag.

---

<a id="01MAT5N01PZ9S68D7YMA3TAQD9"></a>

### Print what apply would run

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-DRY-RUN |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

`dev release apply --dry-run` prints the commands that the same call would run after the plan, and runs none of them. It changes nothing. Like the plan, it runs `read_version`. A call that would be refused is refused in the same way.

---

<a id="01MAVHYPS7TGPBYA1H5YDARADW"></a>

### Print what publish would run

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-PUBLISH-DRY-RUN |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

`dev release publish --dry-run` prints the steps that the same call would run, and runs none of them.

---

<a id="01MAT5N01PXRBAM2H98NJJTCP9"></a>

### Version packages together or separately

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-GROUPS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

Packages in a `fixed` release group share a version. Each package in an `independent` group has its own. In a group, `{project}` in `read_version`, `set_version` and `publish` becomes the package's project name.

---

<a id="01MAT5N01PYPXZG96VNYSSZSR6"></a>

### Release packages that depend on a new version

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-DEPENDENTS |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

If a package in `depends_on` gets a new version, the dependent package is released too. Packages are published in dependency order.

## Decisions

---

<a id="01MAT5N01PTNH7NZTG271NV640"></a>

### Store nothing about a release in dev

| Type | Decision |
| --- | --- |
| ID | ADR-RELEASE-FACTS |
| Status | Accepted |
| Justifies | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

The manifest, the tag and the GitHub release each own one fact, and every release command works from them. Rejected: a release state file and a changelog file.

---

<a id="01MAT5N01PHS8TZ9E6WRNY1PX2"></a>

### Create the tag first and the GitHub release last

| Type | Decision |
| --- | --- |
| ID | ADR-TAG-FIRST |
| Status | Accepted |
| Justifies | [REQ-RELEASE-PUBLISH](#01MAT5N01PSYKB55J1HR8EM6CE) |
| Justifies | [REQ-RELEASE-TAG-COMMIT](#01MAT5N01PJGW8KMAQRF53Q0ND) |

The tag comes first, so a later commit cannot be published under a half-released version. The GitHub release comes last, so its existence means that the release is finished.

---

<a id="01MAT5N01P533B0QJMCN25Z8XJ"></a>

### Review versions in a pull request

| Type | Decision |
| --- | --- |
| ID | ADR-RELEASE-REVIEW |
| Status | Accepted |
| Justifies | [REQ-RELEASE-APPLY](#01MAT5N01PQ9ZZWJ5RERVKRTMH) |

The result of `apply` goes through a normal release pull request.

---

<a id="01MAT5N01PH7WENTF9NN76P6FN"></a>

### Let the caller start and end a prerelease

| Type | Decision |
| --- | --- |
| ID | ADR-RELEASE-OVERRIDE |
| Status | Accepted |
| Justifies | [REQ-RELEASE-OVERRIDE](#01MAT5N01P134AZJHRNJWHMPS4) |

Commits cannot say when a prerelease starts or ends, so `--version` and `--pre` do.

---

<a id="01MAVH8D6EYMD7SHK84QMSHN2H"></a>

### Raise the last number for everything that does not break

| Type | Decision |
| --- | --- |
| ID | ADR-RELEASE-NUMBERS |
| Status | Accepted |
| Justifies | [REQ-RELEASE-NEXT](#01MAVH8D6EAH3DP2JJVVEP42MC) |

Below 1.0.0, only a breaking change raises the middle number. Every other commit raises the last number, because whoever starts a release wants one. Rejected: releasing only after a `feat` or a `fix`, as Nx does.

---

<a id="01MAVH8D6EFJEXWC54BHN34ZPW"></a>

### Reach GitHub through the gh program

| Type | Decision |
| --- | --- |
| ID | ADR-RELEASE-GH |
| Status | Accepted |
| Justifies | [REQ-RELEASE-PUBLISH](#01MAT5N01PSYKB55J1HR8EM6CE) |

`gh` already holds the login of a person and takes the token of a CI job. Rejected: calling the GitHub API from `dev`, which would need its own login, TLS and retries.

---

<a id="01MAVH8D6E6HF4KPVMSC7QSJHP"></a>

### Leave the builds for other platforms to CI

| Type | Decision |
| --- | --- |
| ID | ADR-RELEASE-BUILDS |
| Status | Accepted |
| Justifies | [REQ-RELEASE-PUBLISH](#01MAT5N01PSYKB55J1HR8EM6CE) |

CI builds and tests the files on each platform and puts them where `assets` finds them. `dev` only publishes them. Rejected: starting CI jobs from `dev`.
