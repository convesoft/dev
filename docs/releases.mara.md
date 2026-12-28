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

A release needs `tag` and either `version` or `read_version`. `read_version` prints the version in the manifest. `set_version` updates manifests and lockfiles. `publish` must be safe to repeat, and a repository that only has a GitHub release needs none. It must leave no changes in the checkout, or running it again is refused. `assets` lists [files and patterns](#REQ-RELEASE-ASSETS) for the GitHub release, which must exist before you publish. Each command is one command or a list, as in a task. They run like `[setup] run`: from the directory of `dev.toml`, with the shared `[env]` and without waiting in the queue.

A release takes three steps:

1. Run `dev release plan` to see the next version, the notes and every command.
2. Run `dev release apply` and open a release pull request, where the versions are reviewed.
3. After the merge, build the files in `assets`, if there are any, and run `dev release publish`. If it stops, run it again on the same commit.

`dev release publish --dry-run` checks the repository, remote and GitHub state, prints the steps that are left, and runs each named extension publish task with `--dry-run`. It does **not** run tasks before the tag (such as `pack`), so files that an extension publish task reads — such as `dist/npm/*.tgz` for `dev-npm publish` — must already exist for the planned version. Before running `dev release publish --dry-run`, create those files first (for example `dev npm pack 1.0.2` in the project folder, or `DEV_VERSION=1.0.2 dev pack`); otherwise the dry run fails rather than passing without checking the tarballs.

### Explain a breaking change

The release notes show what a breaking change asks of the user. Write it in the description of the pull request, after `BREAKING CHANGE:` at the start of a line. A squash merge must put the description into the commit message, which is a setting of the repository on GitHub.

````markdown
BREAKING CHANGE: `--affected` is gone. Replace it before you upgrade:

- Locally, call `dev test --changed`.
- In CI, name the branch too:

  ```sh
  dev test --changed --base origin/main
  ```

## Verification
````

The heading ends the text, so the notes leave out the rest of the description. [REQ-RELEASE-NOTES](#01MAVH8D6E8JZH90X8YJYCHXYR) says what else ends it.

### In GitHub Actions

`dev release publish` works in a job on the default branch. It runs on each push, because a finished release is no error:

```yaml
permissions:
  contents: write
concurrency: # Two runs make one release, but would run `publish` twice.
  group: release
  cancel-in-progress: false
steps:
  - uses: actions/checkout@v7
    with:
      fetch-depth: 0 # The notes need every commit and tag.
  # Build or download the files in assets here.
  - run: dev release publish
    env:
      GH_TOKEN: ${{ github.token }}
```

Add the files that the job builds or downloads to `.gitignore`. Git ignores them then, and they do not count as changes. If a later push fixes the job of an unfinished release, that release still belongs to its own commit. So run the old job again, or check out the commit that `dev` prints. For a server with GitHub Enterprise, set `GH_HOST` to its name.

`version` in `[release]` replaces `read_version` and `set_version`:

```toml
# dev.toml at the root
[release]
tag = "v{version}"
version = { extension = "cargo" }
```

`publish` can also name a task that the root and each project declare for themselves:

```toml
# dev.toml at the root
format = 1

[release]
tag = "v{version}"
version = { extension = "cargo" }
publish = { task = "publish" }
```

```toml
# packages/web/dev.toml
format = 1

[[extension.npm.package]]
name = "@me/web"
from = "."

[task.pack]
extension = "npm"

[task.publish]
extension = "npm"
needs = ["pack"]
```

If no extension knows the place of the version, name the line that holds it:

```toml
version = { file = "src/version.txt", line = 'VERSION = "{version}"' }
```

If several files hold it, list them:

```toml
version = [
  { file = "src/package.blood", line = 'version: "{version}"' },
  { file = "src/command.blood", line = 'VERSION: str = "{version}"' },
]
```

The root says what is usual for all [projects](projects.mara.md), and a project writes only what differs. This project has a version of its own:

```toml
# crates/engine/dev.toml
format = 1

[release]
tag = "engine-v{version}"

[task.publish]
extension = "cargo"
```

This one has the version of the root, but publishes with another task:

```toml
# services/mail/dev.toml
format = 1

[release]
publish = { task = "send" }

[task.send]
run = "scripts/send.sh {version}"
```

Projects with the same `tag` are one release. They share the version, the notes and the GitHub release, wherever their folders are.

```sh
dev release plan                          # every release
dev release apply --project crates/engine # writes one version
dev release publish                       # every version that is not published yet
```

`dev release plan --json` prints a single flat JSON object (`current`, `next`, `tag`, `prerelease`, `since`, `notes`, `apply`, optional `write_files`, `publish`) when one release covers the whole repository and neither `--project` nor `--root` is given. Otherwise — when there are several releases, when the only release is in a project folder without a root `tag`, or when `--project` or `--root` is passed — it prints `{"releases": [...]}` where each element adds `pattern`, `root`, `projects` and `latest`.

A commit counts for a release only when it changes a file owned by one of its projects, or by the root if the release includes the root. A commit that changes only a file outside a project's folder, such as a root lockfile or shared code at the root, does not cause a release of that project. If you want to release a project after such a change, write the next version into its manifest yourself in a commit (or share one `tag` across projects that must release together). Conversely, when `apply` for a project also updates a lockfile at the root, that commit counts for the root release if the root has a `tag`, and nothing releases until you choose it with `dev release apply --root`.

A project with a `tag` of its own must keep its version in its own manifest, not inherited from the root (such as `version.workspace = true` in Cargo). `dev release apply` updates and verifies only the selected release, and the release pull request shows every changed file before anything is published.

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

`[release]` accepts `tag`, `version`, `read_version`, `set_version`, `publish`, `assets` and `latest`. At the root, `[release]` needs `tag` and either `version` or `read_version` (not both), unless it holds only defaults (`version` and/or `publish = { task = "NAME" }`) for projects that declare `tag`. `version` cannot be combined with `read_version` or `set_version`, and `latest` is accepted only in a project's `[release]` (as `latest = true`) when the root has no `tag`. `tag` holds `{version}` exactly once and makes a name that Git accepts and that does not start with `-`. `set_version` holds `{version}` at least once. `publish` is a command, a list of commands, or `{ task = "NAME" }`. A project's `[release]` can set `tag`, `version`, `read_version`, `set_version`, `publish`, `assets` or `latest = true`. In `set_version` and `publish`, `{version}` becomes the planned version inside its word and never adds a word.

---

<a id="01MAT5N01PMW1WQFJHXN08Z16Z"></a>

### Compute the next release without changing anything

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-PLAN |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

`dev release plan` prints the current and the next version, the notes, and every command that writes and publishes that version. `--json` prints the same as data: one flat object (`current`, `next`, `tag`, `prerelease`, `since`, `notes`, `apply`, optional `write_files`, `publish`) when a single release covers the whole repository and neither `--project` nor `--root` is passed, and `{"releases": [...]}` (each entry adding `pattern`, `root`, `projects` and `latest`) otherwise. The only declared command it runs is `read_version` (or extension version readers in `version`). It changes no file and no Git reference. Without a commit since the last release, it says that there is nothing to release and succeeds, also with `--version` or `--pre`.

The planned commands push the commit as a tag without a signature or a message, and nothing else, whatever the Git configuration says. Then they fetch this tag, so the local one is always that of the remote.

In text, `NOTES` stands for the notes in the command that shows the GitHub release. `--json` has them in full. In both, `ID` and `UPLOAD_URL` stand for what GitHub answers to the command that creates the draft. The files do not have to exist yet, so `NAME` stands for their names, and `OWNER/REPO` for the repository if no remote on GitHub is known.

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
| Status | Accepted |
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

The notes are Markdown. The title has the version and the date of the released commit, which is its committer date in UTC. So a rerun on another day writes the same notes. In a plan, it is the date of the current commit.

The notes list every commit since the last release with its short hash, each once: first the breaking changes, then the features, the fixes and all others. The first three leave out the type and show the scope in bold. Everything else in a first line shows as it was written, except that `#12` stays a link, and an `@name` notifies nobody. The notes of a prerelease start at the last tag, which can be a prerelease too.

Below a breaking change, the notes show the text after `BREAKING CHANGE:` or `BREAKING-CHANGE:`, indented. The text ends at a heading, at a line of three or more `-`, at a `Co-authored-by:` line, at a line such as `Signed-off-by: Name <address>` or `Cc: Name <address>` with an email address, at the next text of this kind, which follows it, or with the message. Lists, code blocks and inline code keep their form, including code spans wrapped across lines of the same paragraph, and these ends do not count inside a code block. Everything else shows as it was written, as in a first line. So no text can hide or change what follows it in the notes. A code block that nothing closes is no code block, and backticks without an equal partner in the same paragraph stay literal. In code, an `@name` stays as it is, because GitHub notifies nobody there.

The last section thanks the authors of these commits and the people in the `Co-authored-by:` lines of their messages. It has each name once, in alphabetical order. As for a breaking change, such a line counts anywhere after the first one, but not if it is indented. Names with `[bot]` and addresses that start with `noreply@`, such as those of coding agents, are left out. So is a name that holds an email address, and a line with several addresses. For authors, the names in `.mailmap` count. A section without entries is missing.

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

`dev release apply` computes the same plan as `dev release plan` and writes the planned version through `version` or `set_version`. Then reading back through `version` or `read_version` must match that version, or `apply` fails. It creates no commit and no tag, and it publishes nothing. Without `version` or `set_version`, it is an error.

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
- `--pre rc` adds `-rc.1` to the next version, or the number after the highest `rc` tag of that version. The result must also be higher than each release and prerelease that the current commit contains, or `plan` and `apply` stop with an error that names both versions.

A label holds only letters, digits and hyphens, and starts with no hyphen, such as `alpha`, `beta` or `rc`. A number with a zero in front, such as `01`, is no label. Each label counts on its own, so `rc.1` can follow `beta.3`. Semantic versioning compares labels with a letter as text. `alpha`, `beta`, `rc` and then the release therefore work in this order, but `beta` after `rc` of the same version does not. `dev npm publish` treats all labels alike. It gives them the dist-tag `next`, or `old` if `next` is on a higher version, as [REQ-NPM-PUBLISH](npm.mara.md#01MAVHNQMXXF03PGXEXX2WJVQM) describes.

A prerelease version makes a GitHub prerelease.

---

<a id="01MAT5N01PSYKB55J1HR8EM6CE"></a>

### Publish each unfinished version in a fixed order

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-PUBLISH |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

For each package whose manifest version is not `0.0.0` and has no finished release, `dev release publish` creates and pushes the tag, runs `publish`, and then creates the GitHub release with its notes and `assets`. The notes are those of the plan, and do not depend on the tag of the version itself.

Before the first change, it checks everything that can be checked: the manifest version, the login of `gh`, the tag, the commit, the files (which it opens, unless tasks run before the tag can create them, in which case they are checked after those tasks and before the tag), and that GitHub and `gh` can take the notes, which have at most 125000 characters and less than 128 KiB. It never asks for a password, so it works without a terminal and with the token of a CI job. If the release is finished, it says so and succeeds without a change, also on a later commit and in a changed checkout.

---

<a id="01MAVH8D6EHRH7KB711XHEVF1C"></a>

### Publish only what was merged

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-MERGED |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

`dev release publish` stops before it changes anything if the checkout has uncommitted changes, or if the default branch of the remote does not contain the current commit. It asks the remote for that branch and does not rely on the last `git fetch`. Every line of `git status` counts as a change, such as a staged change that the working copy no longer has, or an untracked file that a build left. Files that the user told Git to ignore do not count, whether through `.gitignore`, `assume-unchanged` or `skip-worktree`.

Directly before the tag, and again directly before `publish`, the current commit must still be the checked one and the checkout still clean. Otherwise the release stops there. `dev` does not watch what changes later. Replacements from `git replace` are refused, here and in submodules, because a push sends the real commits and not what the commands would see. `publish` runs without the variables that Git sets for one repository, such as `GIT_DIR` in a hook, unless `[env]` declares them.

---

<a id="01MAT5N01P0RR6K87RC4FW1M9W"></a>

### Finish a release that stopped

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-RESUME |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

After `dev release publish` stops at any step, running it again on the same commit finishes the release. This also holds after a signal, after an answer that got lost, in a new clone, and for two runs at once. The rerun repeats `publish`, but neither the tag nor a finished GitHub release.

If it stops, one message says which steps are done and how to continue. The exit status is that of the step that failed.

A release is finished when GitHub shows it with a file for each entry of `assets`. A draft is not finished. If another program showed a release before all its files were there, a run on its commit adds the missing ones. On another commit, `dev` only names the entries without a file, because that commit can declare more of them. If the release is immutable, GitHub accepts no more files, so `dev` stops before `publish` and asks for a new version.

If `gh` cannot say whether there is a release, `dev` stops. GitHub also answers that there is none if the login has no right to see it. So this answer counts only if the login can list the releases of the repository.

---

<a id="01MAVJZ3SNHAY5DJ5THBYMEB9G"></a>

### Show a GitHub release only with all its files

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-DRAFT |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

`dev release publish` uploads the files to a draft, which only people who can write to the repository see. It shows the release after the last file arrived. A run that stops can leave a draft, which says that it can be deleted. `dev` deletes no release.

---

<a id="01MAVJZ3SN4FXQNT5RQZGT43SA"></a>

### Publish to the repository that holds the tag

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-REPOSITORY |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

The GitHub release goes to the repository of the remote that gets the tag, whatever `GH_REPO`, other remotes or the settings of `gh` say. The remote is `origin`, or the only one. Upper and lower case in its address are the same, as for GitHub. If it is not on GitHub, or if it pushes to another repository than it reads from, `dev release publish` says so before any change. Besides `github.com` and `*.ghe.com`, only the host in `GH_HOST` counts as GitHub.

---

<a id="01MAVJZ3SNMZ1ZDZ9PAWDSHGPN"></a>

### Mark the latest release and prereleases

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-LATEST |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

A prerelease version makes a GitHub prerelease. A release becomes the latest one on GitHub only if it is no prerelease and the remote has no tag of a higher release. `dev` asks for the tags directly before it shows the release.

---

<a id="01MAVJZ3SNVAER06ZQND2Q17R1"></a>

### Find the files of a release

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-ASSETS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

Each entry of `assets` is a path from the directory of `dev.toml`, or an absolute one. In a pattern, `*`, `?` and `[a-z]` stand for characters, but not for `/` or for a dot at the start of a name. Any other character stands for itself, such as `#`, a space or `-` at the start. A pattern that fits nothing can also be the name of a file. A pattern skips directories.

`dev release publish` stops before any change if an entry has no file, if a file is empty, has 2 GiB or more or cannot be read, or if two files have the same name. It also refuses a name that GitHub would change. A name can have the letters `a-z` and `A-Z`, digits, `-` and `_`, and single dots between them.

---

<a id="01MAT5N01PJGW8KMAQRF53Q0ND"></a>

### Stop when the tag names another commit

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-TAG-COMMIT |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

If the tag of an unfinished release names another commit, `dev release publish` stops before it runs `publish` and prints the commit to check out. The remote decides which commit the tag names, also if the tag appears or moves there after the check. `publish` runs only after the tag on the remote and the local one both name the current commit. After the uploads, `dev` asks the remote again, and shows no release if the tag names another commit by then. A local tag that names another commit is an error, and so is another tag beside which Git cannot create this one, here or on the remote. `dev` never forces, moves or deletes a tag.

---

<a id="01MAT5N01P60G0FG3VR7YDXW26"></a>

### Pass arguments to the publish command

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-ARGUMENTS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

Arguments after `--` go to the `publish` command or single publish task, such as an npm dist-tag. They take the same place as [the arguments of a task](command-line.mara.md#REQ-ARGUMENT-PLACE), and a `{version}` in them stays. Without `publish`, or when several projects declare the named publish task, they are an error.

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
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-INSPECTABLE](product.mara.md#01MAT5N01P7JXDRD7YVDRWR5Y2) |

`dev release publish --dry-run` makes the same checks as the same call without it, prints the steps that are left, and runs none of the declared commands except version readers (`read_version` or extension readers in `version`) and each named publish task calling an extension with `--dry-run`. If tasks run before the tag, missing `assets` are named instead of stopping the dry run. Because tasks before the tag do not run during `--dry-run`, files read by an extension publish task (such as packed npm tarballs) must already exist for the planned version; otherwise the extension dry run fails rather than passing unchecked. It changes no tag, no branch and nothing on GitHub.

---

<a id="01MAT5N01PXRBAM2H98NJJTCP9"></a>

### Release projects with versions of their own

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-OWN-VERSION |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

All projects with the same `tag` are one release, and a project without a `tag` belongs to the release of the root. `dev.toml` needs no names for releases and no lists of folders.

- Distinct `tag` patterns must never match the same tag, such as `a-v{version}` and `a-v{version}-x`, or clash in Git's reference hierarchy, such as `a/{version}` and `a/{version}/x`. `dev` refuses patterns that cannot be told apart and names a tag that fits both.
- A commit counts for a release if it changed a file of one of its projects. A file belongs to the project with the nearest folder above it, and otherwise to the root. `dev` does not skip shared lockfiles or commits tagged by another release. In a repository with one release that covers the whole repository, every commit counts as before.
- `--project` and `--root` select the releases of these projects. `dev` then names every project that shares a selected release. In the folder of a project, each command works on the release of that project.
- At the root, `dev release plan` shows every release. If there are several, `dev release apply` starts nothing without a selection and lists them. `--version` and `--pre` need exactly one release.
- At the root, `dev release publish` publishes every version that has no finished release, one release after another. If a task `publish` or one of its `needs` depends on the `publish` task of another release, that release comes first. A cycle of dependencies between releases is an error. If a selected release depends on an unselected release that is not finished yet, `dev release publish` stops before any change and names that unfinished release. If that other release is finished already, the selected release goes on without running its task again.
- If a release fails, or its tag on the remote already names an earlier commit, `dev release publish` skips the releases that need it, publishes the others, and exits with a failure status. For a tag on an earlier commit, the message names that tag and commit and tells the caller to check out that commit, run `dev release plan` there to see which project owns the tag, and publish only that release, without printing a runnable command that could publish another release.
- On GitHub, only the release of the root can become the latest one. If the root has no `tag`, at most one project can set `latest = true`. Without one, no release becomes the latest one. Setting `latest` at the root, when the root has a `tag`, or in more than one project is an error.

`dev` never raises the version of a project because another one changed. The caller decides that.

---

<a id="01MAWH1DHDDVWBE6ZHB6SXHQGM"></a>

### Read and write the version without a script

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-VERSION |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

`version` in `[release]` takes the place of `read_version` and `set_version`. It has one of two forms:

- `{ extension = "NAME" }` runs `dev-NAME version` to read the version, and `dev-NAME version <version>` to write it.
- `{ file = "<path>", line = "<text>" }` finds the text in the file, with a version in place of `{version}`. If the file does not have it exactly once, it is an error. `dev` replaces only the version.

A list can hold several of these. All must have the same version, and `dev release apply` writes each of them.

---

<a id="01MAWH1DHDC43F2TE8SCJG17Y8"></a>

### Publish with the publish task of each project

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-PUBLISH-TASKS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

`publish = { task = "NAME" }` in `[release]` names the task that publishes. `dev release publish` runs it in the root and in every project of the release that has it. A project can [name another task](#REQ-RELEASE-DEFAULTS). The order is:

1. It runs the tasks that the named tasks need, such as `pack`. If one fails, there is no tag.
2. It creates and pushes the tag.
3. It runs the named tasks side by side. If one needs another, `needs` orders them.
4. It creates the GitHub release after all of them have passed.

If one named task fails, the others finish, and there is no GitHub release yet. A rerun repeats all of them, so each one skips what is already published. If the release is finished, no task runs. If neither the root nor a project has the task, `dev` stops before any change.

`dev release publish --dry-run` runs each named task that calls an extension with `--dry-run`, and shows what it says. If one fails, the dry run fails. It only prints the other tasks, because `dev` does not know whether their commands can run without a change.

Every task of the release gets the version in the variable `DEV_VERSION`, and `{version}` in its `run` becomes the version. The named task runs only as part of a release. A direct call of it starts nothing and names `dev release publish`. Without this line in `[release]`, no name of a task has a special meaning. A command in `publish` works as before.

---

<a id="01MAWJKG3VYCV577RVT53ZTMPZ"></a>

### Take the release settings of a project from the root

| Type | Requirement |
| --- | --- |
| ID | REQ-RELEASE-DEFAULTS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

A project takes these keys of `[release]` from the root unless it sets them itself:

- `tag`. If neither a project with `[release]` nor the root has one, it is an error. A root `[release]` without `tag` can hold only defaults that projects inherit (`version` and `publish = { task = "NAME" }`), and at least one project must set `tag`.
- `publish`, but only in the form `{ task = "NAME" }`. A command in `publish` of the root runs once, at the root.
- `version`, if the project sets a `tag`. It then works in the folder of the project. A project that sets neither has no version to read or write. Every release must have at least one `version` or `read_version` among its members.

`assets` counts only in the file that declares it, relative to that file's directory. If several projects of one release have a `version`, all of them must be the same. `dev release apply` writes each of them.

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

<a id="01MAVJZ3SNNE4Z93NSD6TJ1940"></a>

### Fill a draft of one run and show it by its ID

| Type | Decision |
| --- | --- |
| ID | ADR-RELEASE-DRAFT |
| Status | Accepted |
| Justifies | [REQ-RELEASE-DRAFT](#01MAVJZ3SNHAY5DJ5THBYMEB9G) |
| Justifies | [REQ-RELEASE-RESUME](#01MAT5N01P0RR6K87RC4FW1M9W) |

Each run creates a draft of its own, uploads its files and shows it with one request, all through `gh api` and the ID of the draft. GitHub accepts only one visible release for a tag, so the first run wins, and the files of two runs or two builds never mix.

Rejected: `gh release create`. It also uploads to a draft, but if a signal ends it, the draft stays. If the answer to its last request gets lost, it deletes the release that it has just shown, and a repository with immutable releases never accepts that tag again.

Rejected: `gh release view`, `upload` and `edit`. They find a draft by its tag, and several drafts can have the same one. `view` can also report a failed request as a missing release.

Rejected: continuing the draft of an earlier run. Its files can come from another build, and that run can still be working.

---

<a id="01MAVH8D6E6HF4KPVMSC7QSJHP"></a>

### Leave the builds for other platforms to CI

| Type | Decision |
| --- | --- |
| ID | ADR-RELEASE-BUILDS |
| Status | Accepted |
| Justifies | [REQ-RELEASE-PUBLISH](#01MAT5N01PSYKB55J1HR8EM6CE) |

CI builds and tests the files on each platform and puts them where `assets` finds them. `dev` only publishes them. Rejected: starting CI jobs from `dev`.

---

<a id="01MAWH1DHDFBN7MQA0BEQP6HA1"></a>

### Publish with tasks

| Type | Decision |
| --- | --- |
| ID | ADR-RELEASE-TASKS |
| Status | Accepted |
| Justifies | [REQ-RELEASE-PUBLISH-TASKS](#01MAWH1DHDC43F2TE8SCJG17Y8) |

A project already declares its tasks, so what it publishes is one of them, and `needs` orders the whole release. A tag cannot be taken back, so everything that can fail without publishing runs before it. Rejected: one command in `[release]` that calls every registry, because the first failure stops the rest. Rejected: a list of registries or `needs` in `[release]`, because they repeat what the projects declare. Rejected: a reserved name for the task, because nothing in `dev.toml` would show that it belongs to the release. Rejected: a mark on each task, because a project without it would be left out without a word.

---

<a id="01MAWJKG3V1J4SWY4AX3HAV89S"></a>

### Let the tag say what is one release

| Type | Decision |
| --- | --- |
| ID | ADR-RELEASE-TAG-GROUPS |
| Status | Accepted |
| Justifies | [REQ-RELEASE-OWN-VERSION](#01MAT5N01PXRBAM2H98NJJTCP9) |
| Justifies | [REQ-RELEASE-DEFAULTS](#01MAWJKG3VYCV577RVT53ZTMPZ) |

A tag names one version, so projects with the same tag have the same version. A wrong tag makes a release of its own, and `dev release plan` shows it before anything happens. Rejected: tables such as `[release.engine]` with a list of folders, because projects already have a folder and a name. Rejected: a shared version only for projects below one folder, because the tag already says it.

No repository needs separate versions yet. The operator chose to build them with version 0.5 all the same, because projects make them small.

---

<a id="01MAX97WKZHMYTNXZNC7Q2TQJ1"></a>

### Stop when a selected release needs an unfinished one

| Type | Decision |
| --- | --- |
| ID | ADR-RELEASE-STOP-ON-UNSELECTED |
| Status | Accepted |
| Justifies | [REQ-RELEASE-OWN-VERSION](#01MAT5N01PXRBAM2H98NJJTCP9) |

When a caller selects one release with `--project`, `--root`, or from a project folder, `dev release publish` never publishes another release that was not selected. If the selected release depends on the `publish` task of an unselected release whose GitHub release is not finished yet, `dev` stops before any change and names that release. Rejected: publishing the unselected release too, because tagging and publishing a project that the caller did not select can ship an unintended version.

---

<a id="01MAX983ES19GXE6CVHQDE04QB"></a>

### Count commits only by the folder of each changed file

| Type | Decision |
| --- | --- |
| ID | ADR-RELEASE-FOLDER-ONLY |
| Status | Accepted |
| Justifies | [REQ-RELEASE-OWN-VERSION](#01MAT5N01PXRBAM2H98NJJTCP9) |

A commit counts for a release whenever it changes a file owned by one of its projects, or by the root if the release includes the root, including shared lockfiles such as `Cargo.lock` written during another release's `apply`. Rejected: ignoring known lockfile names, because `dev` keeps knowledge of languages and package managers out of the program. Rejected: skipping commits tagged by another release, because a commit can change both releases and skipping it would drop breaking changes or release notes. Because `apply` requires a selection when there are several releases and `publish` never bumps versions, a shared lockfile change cannot publish the root by accident.

---

<a id="01MAX989D9P6SEVXAKAFVN6QYE"></a>

### Publish independent releases even when another belongs to an earlier commit

| Type | Decision |
| --- | --- |
| ID | ADR-RELEASE-SKIP-STALE |
| Status | Accepted |
| Justifies | [REQ-RELEASE-OWN-VERSION](#01MAT5N01PXRBAM2H98NJJTCP9) |

In a repository with several releases, an unfinished release whose remote tag already names an earlier commit blocks only itself and releases that depend on it. `dev release publish` on a later commit still publishes independent releases, names the blocked tag and its commit, tells the caller to check out that commit, run `dev release plan` there to see which project owns the tag, and publish only that release (with `--project` or `--root`), and exits nonzero so CI flags the unfinished release. It prints no runnable command for the earlier commit, because projects can be regrouped between commits and a guessed selector could publish another release. Rejected: aborting the whole command before checking other releases, which would halt every unrelated release in the monorepo until the broken one is fixed. Rejected: suggesting bare `dev release publish` or a guessed `--project` command on the earlier commit, which could publish another release from that commit.
