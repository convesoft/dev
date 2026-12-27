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

`read_version` prints the version in the manifest. `set_version` updates manifests and lockfiles. `publish` must be safe to repeat.

1. Run `dev release plan` to see the next versions, the notes and every command.
2. Run `dev release apply` and open a release pull request, where the versions are reviewed.
3. After the merge, run `dev release publish`.

A repository with several packages declares groups. Packages in a `fixed` group share a version. Packages in an `independent` group each get their own. In a group, the three commands may use `{project}`:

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

<a id="01MAT5N01PMW1WQFJHXN08Z16Z"></a>

### Compute the next release without changing anything

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-PLAN |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

`dev release plan` reads the Conventional Commits since the last tag and prints the next versions, the notes and every command. `--json` prints the same as data. It changes nothing.

---

<a id="01MAT5N01PQ9ZZWJ5RERVKRTMH"></a>

### Write the planned versions

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-APPLY |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev release apply` computes the same plan as `dev release plan` and runs `set_version` with the planned versions. It creates no tag and publishes nothing.

---

<a id="01MAT5N01P134AZJHRNJWHMPS4"></a>

### Accept a version or a prerelease from the caller

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-OVERRIDE |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`plan` and `apply` accept `--version <version>` or `--pre <label>`. A prerelease version makes a GitHub prerelease.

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

### Print release steps without running them

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-DRY-RUN |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

`dev release apply --dry-run` and `dev release publish --dry-run` print their steps and run none of them.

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
