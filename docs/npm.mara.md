# npm

`npm install -g --allow-scripts=@convesoft/dev @convesoft/dev` installs `dev`. Nine packages share each version:

| Package | Content |
| --- | --- |
| `@convesoft/dev-linux-x64` | The static program for x86-64 |
| `@convesoft/dev-linux-arm64` | The static program for ARM64 |
| `@convesoft/dev` | The install script that puts the program in the place of the command, and `docs/` |
| `@convesoft/dev-npm-linux-x64` | The static program `dev-npm` for x86-64 |
| `@convesoft/dev-npm-linux-arm64` | The static program `dev-npm` for ARM64 |
| `@convesoft/dev-npm` | The same install script for `dev-npm`, which sets up, packs and publishes the packages of any repository |
| `@convesoft/dev-cargo-linux-x64` | The static program `dev-cargo` for x86-64 |
| `@convesoft/dev-cargo-linux-arm64` | The static program `dev-cargo` for ARM64 |
| `@convesoft/dev-cargo` | The same install script for `dev-cargo`, which reads and sets crate versions, publishes to crates.io and sets up Trusted Publishing |

With `@convesoft/dev`, `@convesoft/dev-npm` or `@convesoft/dev-cargo`, npm installs only the platform package that fits the machine.

```sh
scripts/build.sh dist/linux-x64              # on x86-64, and dist/linux-arm64 on ARM64
dev pack                                     # packs all nine as dist/npm/*.tgz, and dist/release for GitHub
dev npm publish 0.5.0 dist/npm --dry-run     # shows what it would publish
dev npm publish 0.5.0 dist/npm               # publishes it
```

This repository declares its packages in `dev.toml`, and `dev npm pack` makes them, as for any other. `scripts/pack-release.sh` adds only what npm does not cover: `docs/VERSION`, which `dev --help` needs, and the archives for GitHub. The packages are made and published by the `dev-npm` that `.github/tools` pins, not by the one that is released.

`@convesoft/dev-npm` and `@convesoft/dev-cargo` have READMEs of their own, so `from` names their folders `npm/package/` and `cargo/package/`.

As the `publish` command of `[release]`, this is `dev npm publish {version} dist/npm`. The workflows run it with the version of `@convesoft/dev-npm` that `.github/tools` pins, because this repository cannot install its own unpublished version. [npm/package/README.md](../npm/package/README.md) shows the same for another repository.

The source of `dev-npm` is the Blood package in `npm/`. It uses the package `dev` to run programs and to find `dev.toml`. Nothing in `dev` uses it.

The program drops the settings of npm and pnpm in the environment that change what a command does, such as `npm_config_tag`. Settings in files stay, because they can hold the login. So each call names the registry, also that of the scope, and every other setting that could change the answer. Pack once and publish those files. Another version of npm can compress the same content differently, and the program then refuses it.

npm 10, 11 and 12 answer from their cache, with success, if the registry cannot be reached or answers with 503. So each question to npm gets an empty cache folder in `$TMPDIR`, which the program removes. pnpm 12 fails instead, so it keeps its cache.

The dist-tags come from `npm dist-tag ls` or `pnpm dist-tag ls`, which works without a login. It shows a dist-tag also while the list of versions lacks its version, and `view NAME@latest` can then look like a missing dist-tag. It has the same answer for a missing package and a failed request, so the answer of `view` tells whether the package exists. Before an upload, a package counts as new only if the registry says twice that it lacks it. So one wrong answer cannot hide the dist-tags. If the registry answers with success and an error in the place of the dist-tags, both clients print `error: Service unavailable` with status 0, so every line has to name a version.

pnpm since 12.12.1 uses Trusted Publishing for `dist-tag ls` too, and writes lines about it between the dist-tags, such as `GET https://... 200 1ms`. Up to 12.26, it writes one in each job of GitHub, also without `id-token: write`. So no call whose output the program reads gets `GITHUB_ACTIONS`, `ACTIONS_ID_TOKEN_REQUEST_URL`, `ACTIONS_ID_TOKEN_REQUEST_TOKEN` or `NPM_ID_TOKEN`. Neither do the commands that `verify` runs. Only a call whose output the user sees gets them, such as the upload.

With `client = "pnpm"`, `pack` calls `pnpm pack` in the folder of `from`, with `--dry-run` and `--json`. The answer names the files, and holds the `package.json` that pnpm would publish. `pack` checks each change in it, sets the versions of this release, and lets pnpm pack the result apart from the workspace. That needs pnpm 12.23, the first one whose answer has the `package.json`. In 12.1.0 and 12.5.1, `workspace:` also needs an installation. 12.1.0 packs a program that no `bin` names without the right to execute it.

Tried on 2026-12-27 with pnpm 12.23.0, 12.25.1, 12.27.0, 12.30.1 and 12.31.0. These changes of `package.json` are allowed:

| Field | What pnpm does |
| --- | --- |
| All | Other spaces, another order, and `1.5` for `1.50`. In `exports`, `imports` and `typesVersions`, the order must stay, because the first entry that fits wins |
| `packageManager`, `pnpm` | Removes them, except `pnpm.config` |
| `scripts` | Removes `prepublishOnly`, `prepack`, `prepare`, `postpack`, `publish` and `postpublish` |
| `publishConfig` | Moves `bin`, `engines`, `type`, `imports`, `main`, `module`, `typings`, `types`, `exports`, `browser`, `esnext`, `es2015`, `unpkg`, `umd:main`, `os`, `cpu`, `libc` and `typesVersions` to the top |
| `bin` | Writes a text as an object |
| `repository` | Writes a text as an object. 12.31 also writes an address on a known host in full, such as `git+https://github.com/me/tool.git` for `me/tool` |
| `peerDependenciesMeta` | Adds `"optional": false` where it is missing |
| Dependencies | Replaces `workspace:`, `catalog:` and `jsr:` |

npm 11.21 and pnpm 12.23.0, 12.25.1, 12.27.0 and 12.31.0 chose the same files in 37 cases with `files`, `.npmignore`, `.gitignore`, bundled packages and a workspace, except for links and folders such as `.svn`. These are all differences that are known:

| Case | npm | pnpm | `pack` with pnpm |
| --- | --- | --- | --- |
| A link | Leaves it out | Packs it as a link | Leaves it out, because npm does not install it |
| No licence in a package of a workspace | Adds none | Takes `LICENSE` or `COPYING` from the root of the workspace | Adds only those beside `dev.toml`, as with npm |
| `"files": ["*"]` with folders `.svn`, `.hg` or `CVS` | Packs them | Leaves them out | As pnpm |
| A package of a workspace with its own `.npmignore` or `.gitignore` | The file at the root counts too | Only its own file counts | As pnpm |
| Where a workspace is declared | `workspaces` in `package.json` | `pnpm-workspace.yaml` | As pnpm |

Of 50 settings in `pnpm-workspace.yaml`, `.npmrc` and the files of the user, and 19 variables, only `embedReadme` and `skipManifestObfuscation` in `pnpm-workspace.yaml` changed the tarball, apart from hooks, scripts and `packageManager`. An option turns each of these off. Tried on 2026-12-28 with pnpm 12.1.0 and 12.31.0: without `--config.pm-on-fail=ignore`, pnpm downloads and runs the version in `packageManager` for `--version`, `view`, `dist-tag ls` and `publish`, and `pnpm --version` writes a `pnpm-lock.yaml`. With `--config.pm-on-fail=ignore`, every call uses the pnpm on the `PATH`, even if `pnpm-workspace.yaml` sets `pmOnFail: error`. Every pnpm call of `dev-npm` passes this option. Tried on 2026-12-28 with Corepack 0.34.5 and 0.37.0: when `pnpm` on the `PATH` is a Corepack shim, Corepack intercepts the call before pnpm sees `--config.pm-on-fail=ignore`. Setting `COREPACK_ENABLE_PROJECT_SPEC=0` and `COREPACK_ENABLE_AUTO_PIN=0` makes Corepack 0.34.5 or later ignore `packageManager` and `devEngines.packageManager` and run its active default pnpm 12 instead, without writing `package.json`. A new installation of pnpm 12 needs Corepack 0.34.5 or later. If an older Corepack put pnpm 12 into the cache, 0.34.5 cannot launch that copy either until it is replaced. A Corepack cache with no active pnpm downloads its own default once.

pnpm 12.0 writes errors as text although it gets `--json`, so the program needs 12.1 or later. Before 12.11, pnpm also ignores `fetch-retries=0` and repeats a failed request twice, which takes 70 seconds. With such a pnpm, it takes about five minutes until the program gives up on a registry that is down.

Tried on 2026-12-27 against a registry on the same machine: pnpm 12.1 and 12.31 publish a tarball with these options, also from a workspace whose settings name another registry. With a token service on the machine too, pnpm 12.31 publishes with its token. `pnpm publish` with Trusted Publishing on npm itself is untried.

`dev-npm verify` installs a published version and tries it. The job `verify` of `release.yml` runs it for both processors after publishing, with the programs that `.github/tools` pins. The tag and the GitHub release exist by then and stay, also if it fails.

npm 10 and 11 run every install script. So `verify` installs with `--ignore-scripts`, and `npm rebuild NAME@VERSION` then runs those of the checked package. npm 12 also needs the package in `allowScripts` of `package.json`. pnpm takes the same from `allowBuilds`, and refuses a version of the last day without `minimumReleaseAge: 0`. A pnpm that does not know `PNPM_CONFIG_HOME`, such as 12.1, can still send a login that `pnpm login` saved.

The workflows do the same for the programs in `.github/tools`: `npm ci --ignore-scripts`, and then `npm rebuild` for `@convesoft/dev` and `@convesoft/dev-npm` only. npm takes `--allow-scripts` only for a package from a registry. So the job `install` of `release.yml` runs `dev/tests/npm_tarball_registry.py`, which serves the packed files on the machine itself.

Tried on 2026-12-27 against such a registry, from 0.4.0 to a version with `launcher = "direct"`, and from there to the next:

| Client | Update from 0.4.0 | The next update |
| --- | --- | --- |
| npm 10.9 and 11.21 | Works, and npm 11 warns about the script | The same |
| npm 12.2 | `npm update -g` succeeds and warns. `dev` then says how to allow the script | The same again, unless `allow-scripts` is in `.npmrc` |
| pnpm 12.30 | `pnpm update -g` succeeds and names the blocked script. `dev` then says how to allow it | Works, because pnpm keeps the permission |
| mise 2026.12 | `mise upgrade` succeeds without a word. `dev` then names the commands to allow it | Works, because `allow_builds` is in the settings of mise |

With its own settings, mise 2026.12 refuses a package whose name is on npm for less than 30 days, unless it has `allow_low_downloads=true`. `mise use` adds an option to those that are in the settings, so the command that a blocked `dev` prints keeps this one.

With `ignore-scripts=true` in `.npmrc`, `--allow-scripts` alone changes nothing. It also needs `--ignore-scripts=false`.

`npx` of npm 10 and 11 runs the script. That of npm 12 needs `--allow-scripts`, and keeps a blocked installation in its cache, where the option no longer helps. `pnpm dlx` allows the script of the package that it starts.

npm accepts a Trusted Publisher only for a package that exists. `dev-npm init` creates the missing packages of a repository and names its workflow as their publisher, with one login. `dev-npm check` fails until all of them exist, and the workflow `release.yml` runs it first.

## Requirements

---

<a id="01MAW63AC3T08CC12D9BAJYSD5"></a>

### Ship the documentation with the command

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-DOCS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`@convesoft/dev` holds every file of `docs/`, and `docs/VERSION` with what `dev --version` prints. Packing fails if one is missing from the tarball. `dev --help` finds them in the folders that npm, pnpm and mise make.

---

<a id="01MAVHNQMX24EHDNRWGPQH848R"></a>

### Hide the launcher from the caller and the program

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-TRANSPARENT |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

With `launcher = "shell"` or `"direct"`, which `dev`, `dev-npm` and `dev-cargo` themselves use, the program that npm installed runs in the process that the caller started. It gets the arguments byte for byte, and the same streams, terminal, process group, ignored signals and limits as in a direct call. Its exit status is the caller's.

---

<a id="01MAVHNQMXAGHY5S6P9GAFTSW8"></a>

### Explain a missing program

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-MISSING |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

Without the package for its platform in exactly its own version, or on a platform without one, the installed command prints what is wrong and what to do, and exits with 127. With `launcher = "direct"`, the install script says it, and the installation fails.

---

<a id="01MAVHNQMXXF03PGXEXX2WJVQM"></a>

### Publish to npm in an order that can be repeated

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-PUBLISH |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

`dev-npm publish [VERSION [DIRECTORY]] [--dry-run]` publishes every tarball in a directory. Without `VERSION`, it reads `DEV_VERSION`; if both are set and disagree, it stops. Without `DIRECTORY`, it reads `dist/npm` inside the current directory. The names, versions and dependencies come from the tarballs. A package goes up after npm shows every other one of the set in its `dependencies` or `optionalDependencies`. The program waits up to 30 minutes for npm to show each package, and succeeds only after npm shows all of them.

It checks everything before the first upload. It is an error if a tarball has another version than the one named, if two have the same name, if they depend on each other in a cycle, if the `package.json` of one names another access, registry or dist-tag than the program uses, or if there is none. The program skips a package that npm has with the same content. It stops if npm has one with other content or shows no checksum for it, or if npm does not answer a question.

A tarball must have exactly one `package.json` that npm could read, as `package/package.json`. After a signal, the program starts nothing more, and ends when the client that it runs has ended.

A prerelease gets the dist-tag `next`, and any other version gets `latest`. If that tag of the package is on a higher version, the new version gets the tag `old` instead. If the package does not have the tag, the new version gets it. Packages are public, and the registry is always `registry.npmjs.org`. No lifecycle script of a package runs. With `--dry-run`, the program publishes nothing; if `DIRECTORY` does not exist or holds no `*.tgz` yet, it checks the client, says that the tarballs were not checked, gives a working pack command and directory to run it in, and fails. If a tarball has another version, it also names that pack command and directory.

---

<a id="01MAW6EWG8TE6BW1KAFWQE71J3"></a>

### Ask the registry without being misled

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-ASK |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

`dev-npm` asks `registry.npmjs.org` through the `view` and `dist-tag ls` of npm or pnpm. No file with settings and no variable changes the registry that it asks, and no answer from a cache counts, also not while the registry cannot be reached. No question logs in as the workflow that runs the program. Only the answer that the registry does not have a package counts as a missing one, so a package without the dist-tag `latest` is not missing. A dist-tag counts also while the registry does not show its version. A package that was unpublished, a refusal, an answer that is not readable, an error that the registry sends with success, and a failed connection are errors. An error that can pass is tried again, four times in all, with pauses of 1, 2 and 4 seconds.

`dev-npm check [NAME...]` fails if the registry lacks one of the named packages, and names those that it lacks. Without a name, it checks every package that `dev.toml` declares, also those for each platform. It is an error if there is none.

---

<a id="01MAW6EWG88VDQYRBEVFAAMTP1"></a>

### Choose the client in dev.toml

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-CLIENT |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

`dev-npm` reads the table `[extension.npm]` in the `dev.toml` of the repository around the current directory. Its key `client` is `"npm"` or `"pnpm"`. Without the key, the table or the file, it is `"npm"`. Any other value is an error that names it. The rest of `dev.toml` can be of a newer `dev`, so only its TOML and its `format` have to be valid.

With `"pnpm"`, every question and every upload of `publish`, `check` and `verify` goes through the pnpm on the `PATH`, with the same promises, and `pack` packs with it. It does not download or run the version in `packageManager` (including through a Corepack 0.34.5 or later shim with an active pnpm 12) and writes no lockfile into the repository. An older pnpm than 12.1.0 is an error, and for `pack` one older than 12.23.0. Version 12.0 does not write its errors as JSON, and those before pass the registry of a scope on in a form that npm ignores.

---

<a id="01MAW7TN401KXABD6BEKPTWPAT"></a>

### Declare the packages in dev.toml

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-SETTINGS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

`[extension.npm]` can name the `workflow` that publishes, as a file name that ends in `.yml` or `.yaml`, and the `environment` of GitHub in which it runs. `license` is the licence of the packages in the words of SPDX. Each `[[extension.npm.package]]` has the `name` of a package, and can list `platforms`. `launcher`, `program`, `files`, `platform_files`, `from` and `description` say how `pack` makes it. A platform is `os-cpu` or `os-cpu-libc`: `linux`, `darwin` or `win32`, then `x64` or `arm64`, then `gnu` or `musl`, which only Linux has. The platform package is called `NAME-PLATFORM`.

Every path starts at the folder of `dev.toml` and names something inside it. Only `from` can also be `.`, the folder itself. `{platform}` in `program` and `platform_files` is the name of the platform. The last part of `program` is the name of the command, also with `.exe` at its end, so it holds no `{platform}`.

Two packages with the same name are an error, and so is any other key or value. `launcher`, `program` and `platform_files` need `platforms`, and `launcher` needs `program`. Only `launcher = "node"` can have a platform for Windows. The message names the place. `publish`, and `check` with names, work without these keys, and refuse wrong ones too.

---

<a id="01MAWEF9ZCWMJ04CFDJKQM95BE"></a>

### Read the packages of every project

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-PROJECTS |
| Status | Accepted |
| Enforcement | Behavioral |
| Derives from | [REQ-PROJECT-FOUND](projects.mara.md#01MAWCVE9ED6SDB35P2GNXK9MQ) |

In a repository with projects, each `dev.toml` can declare packages, and their paths start at its folder. At the root, `init`, `pack`, `check` and `verify` cover the packages of the root and of all projects. In the folder of a project, they cover only those of that project. When `DEV_PROJECT` is set (as for an extension task), they cover only that project, or only the root `dev.toml` when it is empty. The same name in two files is an error that names both.

`client`, `workflow`, `environment` and `license` count for the whole repository, so only the `dev.toml` at the root can have them. In a project they are an error. A project without a `LICENSE` file gets those of the root, and packing fails if neither has one.

---

<a id="01MAW7TN40691P27EE44ZCQDZH"></a>

### Set up the packages with one command

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-INIT |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev-npm init` creates each declared package that npm lacks, and lets the declared workflow and environment of the repository publish all of them. The repository is the one on github.com to which the remote `origin` leads. The workflow must exist in `.github/workflows`. Another host, a missing workflow, no declared package and an npm older than 11.15 are errors. It always uses npm, also with `client = "pnpm"`.

Without a login, it first finds out what npm lacks. After the login, it asks again about these packages, because a private one looks missing before. It shows the packages, the repository, the workflow and the environment, and asks once whether to continue. Anything but yes changes nothing. With `--dry-run`, it stops before the question. Without a terminal for input and output, it refuses at once, except with `--dry-run`.

A new package gets no usable version. A package that exists keeps its publishers. If one of them is the declared workflow, there is nothing to do. If there are only others, the program changes nothing there, says what to do and fails at the end, after the other packages.

After a stop at any point, the same command continues with what is left. While it waits for npm, it says for what. After the wait, it rings the bell of the terminal, because the link for the confirmation expires. At the end, the program compares what npm says with the settings, unless npm would ask for another confirmation. It says so if it could not compare. It also names the time in which the first release must follow, and the next command.

---

<a id="01MAW7TN40T3BVNP2YQX9T1QS0"></a>

### Keep the login of the setup apart

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-LOGIN |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

The login of `dev-npm init` belongs to this one run. npm keeps it in a temporary folder that only the user can open. No login in a file or variable of the user is used for it, changed or revoked. Only the questions which packages exist are asked like those of `dev-npm check`, with the usual settings of npm. At the end, also after a failure or a signal, npm revokes the login and the program removes the folder. If npm cannot revoke it, the program says where to do it. Only SIGKILL leaves the folder behind.

Every question for a password, a code or a passkey comes from npm itself, on the terminal of the user. The program never asks for one, and prints none.

---

<a id="01MAW9CR7HG72Y6TBZBT3PD98Z"></a>

### Pack the declared packages

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-PACK |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

`dev-npm pack [VERSION [DIRECTORY]]` writes a tarball for each package that `dev.toml` declares, and for each of its platforms. Without `VERSION`, it reads `DEV_VERSION`; if both are set and disagree, it stops. Without `DIRECTORY`, it writes into `dist/npm` inside the current directory. `publish` accepts them as they are. The same input with the same client gives the same bytes. npm makes them, or pnpm with `client = "pnpm"`.

- The package of a platform holds the `program` and the `platform_files`, and names its `os`, `cpu` and `libc`. The main package holds the `files`, and depends optionally on exactly this version of each platform package.
- A file keeps its path from the folder of `dev.toml`. One of `platform_files` keeps only what follows the part with `{platform}`, or its name if nothing follows. A folder brings everything in it.
- The program is `VERSION/COMMAND` in its package, where a launcher finds it. Without `launcher`, it is `bin/COMMAND`, for the code of the main package.
- With `from`, the main package is what the client would pack from that folder, without links. The folder can be that of `dev.toml` itself. Tarballs of the declared packages in DIRECTORY, and temporary folders of `pack`, do not count. It keeps the fields of its `package.json` except the version, apart from the changes that pnpm makes for publishing, and gets the platform packages and the launcher in addition.
- Each `LICENSE` file beside `dev.toml` goes into every package, and `README.md` into the main one, unless `from` has its own.
- `description` and `license` come from `dev.toml`, or from `package.json` of `from`. `repository` comes from there too, or else from the remote `origin` if it leads to github.com. What nobody says stays out.

---

<a id="01MAW9CR7HZ5CQ6X0ERVJ0V0TY"></a>

### Refuse to pack what would not work

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-PACK-CHECKS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

`dev-npm pack` fails, names the reason and leaves DIRECTORY as it was, if

- a program, or another program among `platform_files`, is for another processor or system than its package
- a program asks for another C library than its package names, or was compiled but not linked for this machine
- the program for this machine does not print the version with `--version`, or one that this machine cannot start does not contain it as text
- a declared file, a licence, the README or a file that `package.json` of `from` names is missing, or is a link that npm would leave out
- a path leads out of the folder of `dev.toml`, or two files want the same place in a package
- `package.json` of `from` has a pattern for files, and nothing is where it begins
- a package depends on something that only works in its own repository, such as `../other`, or `workspace:*` with npm
- with pnpm, a package depends through `workspace:` on one that `dev.toml` does not declare, or on a fixed range or a path there, or bundles one of the workspace. `devDependencies` do not count
- a tarball lacks a file, has other content, has a file that only pnpm added or has a program that is not executable
- `publish` would refuse a tarball
- DIRECTORY holds anything but tarballs, is in a folder that `files` or `platform_files` names, or holds a file that a package needs
- a package would hold a tarball of a declared package from an earlier run, or a file that such a run left in its temporary folder

---

<a id="01MAW9CR7HDG2G4JTPK8PGYTPG"></a>

### Start the program in the declared way

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-LAUNCHERS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`launcher` decides how the command of a package starts its program:

- `"shell"`: a script for `/bin/sh` becomes the program. It needs no Node and no install script, and works on Linux and macOS.
- `"node"`: Node starts the program and waits for it. The program gets the arguments, the streams and the signals, and Node ends with its exit status, or by the same signal. A signal to the whole process group, such as from `kill -- -PID`, can reach the program twice. It also works on Windows.
- `"direct"`: an install script puts the program in the place of the command. Until it ran, the command says how to allow it with npm, pnpm and mise, and exits with 127.

Without `launcher`, `dev-npm` adds no command.

---

<a id="01MAW96ATCHXS5K1N9JYCP9Q60"></a>

### Check what npm hands out

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-VERIFY |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev-npm verify VERSION [NAME...]` checks the named packages, or else the main packages that `dev.toml` declares. It succeeds only if all of them work. After a failure it checks the others too, and names each that failed.

For each package, it installs exactly this version from `registry.npmjs.org` into a new project in a temporary folder, with an empty cache. The installed `package.json` must have the version. Each command of the package runs with `--version`. It must succeed, and its output must have the version as a whole word, also after a `v`. Node must be able to import a package without a command, if it has an entry point for Node. The program says what it checked.

If npm does not show the version yet, or that of a dependency on exactly the same version, the program asks again for up to 30 minutes. npm can also hide a version again for a moment. So the program tries each package that fails once more, after all others, and then reports the failure with the output of the client. A command that runs for a minute gets SIGTERM, and SIGKILL 10 seconds later, and counts as failed.

Only the checked package in this version can run install scripts. No setting of the user changes the registry, the cache, the folder or the scripts, and the program needs no login. The temporary folder is gone at the end, also after a failure or a signal. Only SIGKILL leaves it behind.

---

<a id="01MAWK1FJTZ55RNEHB8VJ5PJ3E"></a>

### Read and write the version in package.json

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-VERSION |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`dev-npm version` prints the version in `package.json` of the current folder. `dev-npm version VERSION` writes it there and, if npm keeps a lockfile in the same folder, also there. It changes nothing else in these files, creates no commit and no tag, and runs no script of the package. With it, `version = { extension = "npm" }` works in [`[release]`](releases.mara.md).

---

<a id="01MAWN3H0F0ZHNMHF57JVH2VS0"></a>

### Pack with the declared client

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-PACK-PNPM |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NATIVE-TOOLS](product.mara.md#01MAT5N01PYARN41ZQCC1CHX0R) |

With `client = "pnpm"`, `dev-npm pack` makes every tarball with `pnpm pack` and needs no npm. The same input with the same pnpm gives the same bytes. In `package.json`, only the changes that pnpm makes for publishing are allowed, and any other is an error.

A dependency with `workspace:*`, `workspace:^` or `workspace:~` on a package that `dev.toml` declares gets the version of this release, also if the `package.json` there has another one, and through a catalog too. In `devDependencies`, one on another package keeps the version that pnpm finds. `catalog:` becomes the version in the catalog.

No hook and no script of the repository runs, and no setting or variable changes the tarballs. The pnpm on the `PATH` packs, not the one that `packageManager` names, and it writes nothing into the repository but the tarballs.

## Decisions

---

<a id="01MAVHNQMXCPB19Z3NNAK35V0M"></a>

### Start the program from a shell script

| Type | Decision |
| --- | --- |
| ID | ADR-NPM-LAUNCHER |
| Status | Draft |
| Accepts | [RISK-NPM-ENVIRONMENT](#01MAVHNQMXJMFA3MGCGXYVVJC7) |
| Justifies | [REQ-NPM-TRANSPARENT](#01MAVHNQMX24EHDNRWGPQH848R) |

The launcher `"shell"` is a `/bin/sh` script that ends in `exec`, so it works with every version of Node. `dev` and `dev-npm` used it up to 0.4.1-rc.1. Since then they use `"direct"`, see [ADR-NPM-OWN-LAUNCHER](#01MAWDSZ0N3EP3HW70A1YQ191H).

Rejected:

- `process.execve` of Node: it needs Node 22.15 or later. Node also stops ignoring signals that the caller ignored, as `nohup` does, ignores SIGPIPE, raises the limit of open files and changes arguments that are not UTF-8. The program inherits all of that.
- A child process of Node: a second process stands between the caller and `dev`, and has to imitate signals and job control.
- An install script that replaces the launcher with the program, for everyone: many people turn install scripts off. A repository can choose it with `launcher = "direct"`, see [ADR-NPM-LAUNCHER-CHOICE](#01MAW9CR7H7AVMFP51BNAZ7BSJ).

---

<a id="01MAW63AC3QSQY939892P7K8DY"></a>

### Find the documentation from the path of the program

| Type | Decision |
| --- | --- |
| ID | ADR-DOCS-LOOKUP |
| Status | Accepted |
| Justifies | [REQ-HELP-DOCS](command-line.mara.md#01MAW63AC3JCC6FM41Y83N00AM) |
| Justifies | [REQ-NPM-DOCS](#01MAW63AC3T08CC12D9BAJYSD5) |

`dev` looks for `dev/docs` in each folder above its program, and takes the first with its own version in `VERSION`. It starts from the real path of the program, and then from the path in `argv[0]`. The program is `bin/dev` in the same package as `docs`, so its real path leads there with every package manager, also through the links of pnpm and mise.

`argv[0]` is for a program that a launcher starts from another package, as with `launcher = "shell"`. pnpm keeps each package in a folder of its own and joins them with links. There, only the path that the launcher used leads back to `@convesoft/dev`.

Rejected:

- A variable from the launcher: every command that `dev` runs would see it, also a `dev` of another installation.
- The documentation in each platform package: it would be there twice, and not in the package that people look at.

---

<a id="01MAVSCXQ8SKEQSSGPGJMKF2V7"></a>

### Publish to npm with a program of its own

| Type | Decision |
| --- | --- |
| ID | ADR-NPM-EXTENSION |
| Status | Accepted |
| Justifies | [REQ-NPM-PUBLISH](#01MAVHNQMXXF03PGXEXX2WJVQM) |
| Justifies | [REQ-NPM-ASK](#01MAW6EWG8TE6BW1KAFWQE71J3) |
| Justifies | [REQ-NPM-CLIENT](#01MAW6EWG88VDQYRBEVFAAMTP1) |

The npm package `@convesoft/dev-npm` installs a program that publishes finished tarballs. A repository names it in `publish` of `[release]`, so `dev` itself knows nothing about npm. It needs no protocol, because `publish` is a plain command. The order of the packages comes from the dependencies between the tarballs, so there is nothing to configure.

The program shares the version of `dev` (when it was introduced, `dev` knew only one release for each repository, and the programs still share one version). It is a static program in Blood, like `dev`, and shares its code to run programs and find `dev.toml`. So it needs no Node of its own, and nothing but its own two platform packages is installed where the right to publish is.

It leaves to other programs what they do already: npm or pnpm asks the registry and uploads, and `tar` reads the tarballs.

Building stays with each repository, and `pack` is a command of its own. `publish` does neither: a release that is run again must send the same bytes, and the files come from several machines.

Rejected:

- The same script copied into each repository.
- npm support inside `dev`.
- A script for Node, as up to version 0.4.0: it needed Node also with pnpm, which no longer does.
- curl for the questions: it knows no proxy and certificate from the settings of npm. Options of npm outrank the files with settings, so curl is not needed to get the right answer.

---

<a id="01MAW7TN40KSYS1Y1HS378ESKV"></a>

### Create a package by staging a placeholder

| Type | Decision |
| --- | --- |
| ID | ADR-NPM-STAGE |
| Status | Accepted |
| Justifies | [REQ-NPM-INIT](#01MAW7TN40691P27EE44ZCQDZH) |

`dev-npm init` stages a placeholder with `npm stage publish`. npm then creates the package with a version `0.0.0-stage` of its own, and keeps ours until someone approves it, which nobody has to. By its documentation and source, npm asks for no second factor here, so the calls that do ask, `npm trust`, can follow each other. npm offers to ask no more for 5 minutes.

`npm trust list` can ask too, and only with a terminal for its output. So the program first calls it with captured output. If npm wants a confirmation, the program calls it once with the terminal, and then again with captured output. If npm still asks, the user did not choose the 5 minutes, and the program stops and says so.

If npm refuses to stage, `npm stage list` says whether an earlier run staged the placeholder. The text of the refusal is not documented.

Rejected:

- `npm publish` of a placeholder, as for version 0.3.0: it asks for the second factor for each package, and leaves a useless version that everyone sees.
- Reading the terminal of npm through a pseudo terminal: the program would see addresses and codes of the login.
- Setting the publisher without a look at the existing ones: the website of npm allows ten for one package, so a second one could be added unnoticed.
- A pause of 2 seconds between two packages, as npm advises for bulk changes: a repository has too few packages for that.

---

<a id="01MAW7TN402TSS84GSVT6K87C3"></a>

### Log in for one setup only

| Type | Decision |
| --- | --- |
| ID | ADR-NPM-LOGIN |
| Status | Accepted |
| Justifies | [REQ-NPM-LOGIN](#01MAW7TN40T3BVNP2YQX9T1QS0) |

Each call of npm in `dev-npm init`, except `npm view` before the login, names a settings file and a prefix in the temporary folder. So npm reads neither the settings of the user, the machine and the repository, nor a token in them. A token of the repository would outrank the new login, and `npm logout` would revoke it. For the same reason, these calls get no login from the environment. A proxy or a certificate for them has to be in the environment, such as `HTTPS_PROXY`.

Rejected:

- The login in `~/.npmrc`: it stays on the machine with the right to publish every package.
- A token that the user makes on the website: more steps, and `npm trust` accepts none that skips the second factor.

---

<a id="01MAW9CR7H7AVMFP51BNAZ7BSJ"></a>

### Let the repository choose one of three launchers

| Type | Decision |
| --- | --- |
| ID | ADR-NPM-LAUNCHER-CHOICE |
| Status | Accepted |
| Justifies | [REQ-NPM-LAUNCHERS](#01MAW9CR7HDG2G4JTPK8PGYTPG) |

No launcher is best for everyone. `shell` hides best from the program and needs nothing else. `node` is the only one for Windows. `direct` costs no time at each start, but works only for people who allow install scripts. So there is no default, and each does one thing without falling back to another.

`shell` and `node` look where Node looks for a package, and only for a path that holds the own version. The install script of `direct` is a shell script that looks in the same way. So it needs no Node, which pnpm can lack. It copies the program and renames the copy, because pnpm shares the files of a package between projects.

A child of Node cannot be hidden. If one of its standard streams is a terminal, the launcher passes SIGINT and SIGQUIT on to nobody, because a terminal sends them to the program itself. Otherwise Ctrl-C would arrive twice. Node also stops ignoring the signals that `nohup` ignores, and changes arguments that are not UTF-8.

If both `gnu` and `musl` are declared, a package manager that does not know `libc` installs both. The launcher then takes `gnu` only if the loader of glibc exists. On macOS, it takes the program for the other processor if only that is installed, as with a Node for Intel on Apple silicon. It uses `readlink -f`, which macOS has since version 12.3. macOS itself is untried, and the tests only let `uname` name it.

Rejected:

- `direct` that starts the program through Node or a shell until the script ran: nobody would notice that the script is blocked.
- An installation with `direct` that succeeds on a platform without a program: the command would be there and never work.

---

<a id="01MAWDSZ0N3EP3HW70A1YQ191H"></a>

### Start dev and dev-npm without a launcher

| Type | Decision |
| --- | --- |
| ID | ADR-NPM-OWN-LAUNCHER |
| Status | Accepted |
| Justifies | [REQ-NPM-TRANSPARENT](#01MAVHNQMX24EHDNRWGPQH848R) |

`dev` runs before every task, so it starts directly, with `launcher = "direct"` for `dev`, `dev-npm` and `dev-cargo`. If the install script is blocked, the command says how to allow it, and does not start the program in another way. The operator decided this on 2026-12-27.

The price is one more step for people whose package manager blocks install scripts. So the README allows the script in the first command.

Rejected:

- `launcher = "shell"`, as up to 0.4.1-rc.1: it needs no permission, but a shell runs before every call of `dev`, and drops some variables ([RISK-NPM-ENVIRONMENT](#01MAVHNQMXJMFA3MGCGXYVVJC7)).
- A shell launcher until the script ran: nobody would notice that the script is blocked.

---

<a id="01MAW9CR7HQD3KBHS1J54XETNW"></a>

### Pack with npm from declared files

| Type | Decision |
| --- | --- |
| ID | ADR-NPM-PACK |
| Status | Accepted |
| Justifies | [REQ-NPM-PACK](#01MAW9CR7HG72Y6TBZBT3PD98Z) |

`pack` puts the files of each package into a folder and lets the client make the tarball. It then unpacks each one and compares it with that folder, because npm leaves out some files without a word. How this works with pnpm is in [ADR-NPM-PACK-PNPM](#01MAWN3H0FGF4XQSXQW6T9FCXS).

For `from`, the client itself says which files belong to the package. So `files`, `.npmignore` and its other rules hold.

Tried on 2026-12-27: npm 10.9, 11.21 and 12.2 pass the same tests, and pnpm 12.30 installs and starts all three launchers.

DIRECTORY is replaced as a whole. So it never holds the tarballs of two runs, and may hold nothing else.

DIRECTORY is often inside the folder of `from`, such as `dist/npm` beside a library with `files = ["dist"]`. From the second run on, npm then lists the tarballs of the run before. `pack` leaves them out, because it replaces them anyway. To refuse them would make every second run fail. It knows them by the names that npm gives to the declared packages. Any other tarball there is refused, because it would be lost. A tarball of a declared package in another folder is refused too, because nothing replaces it, and leaving it out in silence would hide that the package holds less than npm says.

---

<a id="01MAW9CR7HJ8ZED4DZH02PT7EN"></a>

### Look for the version in a program that cannot run here

| Type | Decision |
| --- | --- |
| ID | ADR-NPM-PACK-VERSION |
| Status | Accepted |
| Accepts | [RISK-NPM-FOREIGN-VERSION](#01MAW9CR7H5V339BJ78MPNHJKC) |
| Justifies | [REQ-NPM-PACK-CHECKS](#01MAW9CR7HZ5CQ6X0ERVJ0V0TY) |

A machine can start only the programs for its own processor and system. `pack` starts those with `--version`. In the others, it looks for the version as text. On 2026-12-27, this found the version in the published programs of `dev`, zban and mara for Linux and macOS, on both processors.

A prerelease does not count for its release: `1.2.3-rc.1` in a program is not `1.2.3`.

Rejected:

- A file beside each program with its version and checksum, as this repository had up to 0.4.1-rc.1: every repository would have to write one, and it proves only what the build wrote down.
- No check: a program that is left from the last release would go unnoticed.

---

<a id="01MAWN3H0FGF4XQSXQW6T9FCXS"></a>

### Let pnpm pack for its own repositories

| Type | Decision |
| --- | --- |
| ID | ADR-NPM-PACK-PNPM |
| Status | Accepted |
| Justifies | [REQ-NPM-PACK-PNPM](#01MAWN3H0F0ZHNMHF57JVH2VS0) |

A repository uses one client, and a release packs once and publishes the same files. So it does no harm that the tarballs of npm and pnpm differ. pnpm also turns its own notations into what npm understands, and `npm pack` does not.

pnpm itself says in a dry run what it makes of `package.json`. `pack` compares that with the source, field by field, and accepts only the known changes. It then sets the versions of this release, so nothing is left for pnpm to change, and the tarball must say exactly the same as the folder. A later pnpm that changes more is an error until someone looks at it.

A dependency through `workspace:` on a package that `dev.toml` does not declare is an error, because nothing says that its version is on npm. The same holds for `workspace:^1.0.0`, because it stays as it is while the release moves on.

Rejected:

- npm for both clients: a repository with pnpm then needs npm too.
- pnpm 12.1 for `pack` as for the other commands: it does not show the converted `package.json`, needs an installation, and drops the right to execute a program.
- The versions from the other `package.json`, as pnpm does it: the version of a release comes from `dev`, and that file can have another one.
- The pnpm that `packageManager` names: pnpm would download it and write a lockfile into the repository in the middle of a release.
- Links in the tarball, as pnpm packs them: npm does not install them.

## Risks

---

<a id="01MAVHNQMXJMFA3MGCGXYVVJC7"></a>

### The shell drops some environment variables

| Type | Risk |
| --- | --- |
| ID | RISK-NPM-ENVIRONMENT |
| Status | Draft |
| Kind | Operational |
| Threatens | [REQ-NPM-TRANSPARENT](#01MAVHNQMX24EHDNRWGPQH848R) |

Dash, which is `/bin/sh` on Debian and Ubuntu, does not pass on a variable whose name is not a shell name, such as `a.b` or a function that Bash exported. A shell can also set or correct `PWD`, `OLDPWD` and `SHLVL`, and drop `_`. With `launcher = "direct"`, as for `dev` itself, no shell runs before the program, and it gets everything.

---

<a id="01MAW9CR7H5V339BJ78MPNHJKC"></a>

### The version of a program for another machine is only likely

| Type | Risk |
| --- | --- |
| ID | RISK-NPM-FOREIGN-VERSION |
| Status | Accepted |
| Kind | Verification-gap |
| Threatens | [REQ-NPM-PACK-CHECKS](#01MAW9CR7HZ5CQ6X0ERVJ0V0TY) |

A program can hold the text of the version for another reason, such as a library with the same version. `pack` then accepts an old one. A program that puts its version together only when it runs, or that is compressed, is refused although it is right. Starting each program after the release, on a machine of its kind, closes the gap.
