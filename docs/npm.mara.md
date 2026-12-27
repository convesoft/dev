# npm

`npm install -g @convesoft/dev` installs `dev`. Six packages share each version:

| Package | Content |
| --- | --- |
| `@convesoft/dev-linux-x64` | The static program for x86-64 |
| `@convesoft/dev-linux-arm64` | The static program for ARM64 |
| `@convesoft/dev` | `npm/dev.sh`, which finds the program and becomes it, and `docs/` |
| `@convesoft/dev-npm-linux-x64` | The static program `dev-npm` for x86-64 |
| `@convesoft/dev-npm-linux-arm64` | The static program `dev-npm` for ARM64 |
| `@convesoft/dev-npm` | The same launcher for `dev-npm`, which sets up and publishes the packages of any repository |

With `@convesoft/dev` or `@convesoft/dev-npm`, npm installs only the platform package that fits the machine.

```sh
scripts/build.sh dist/x86_64                             # on x86-64, and dist/arm64 on ARM64
scripts/pack-npm.sh dist                                 # packs all six as dist/npm/*.tgz
scripts/pack-release.sh dist                             # the same, and dist/release for GitHub
dist/x86_64/dev-npm publish 0.3.0 dist/npm --dry-run     # shows what it would publish
dist/x86_64/dev-npm publish 0.3.0 dist/npm               # publishes it
```

As the `publish` command of `[release]`, this is `dev npm publish {version} dist/npm`. The workflows run it with the version of `@convesoft/dev-npm` that `.github/tools` pins, because this repository cannot install its own unpublished version. [npm/dev-npm.md](../npm/dev-npm.md) shows the same for another repository.

The source of `dev-npm` is the Blood package in `npm/`. It uses the package `dev` to run programs and to find `dev.toml`. Nothing in `dev` uses it.

The program drops the settings of npm and pnpm in the environment that change what a command does, such as `npm_config_tag`, and so does `scripts/npm.sh` for `scripts/pack-npm.sh`. Settings in files stay, because they can hold the login. So each call names the registry, also that of the scope, and every other setting that could change the answer. Pack once and publish those files. Another version of npm can compress the same content differently, and the program then refuses it.

npm 10, 11 and 12 answer from their cache, with success, if the registry cannot be reached or answers with 503. So each question to npm gets an empty cache folder in `$TMPDIR`, which the program removes. pnpm 12 fails instead, so it keeps its cache.

The dist-tags come from `npm dist-tag ls` or `pnpm dist-tag ls`, which works without a login. It shows a dist-tag also while the list of versions lacks its version, and `view NAME@latest` can then look like a missing dist-tag. It has the same answer for a missing package and a failed request, so the answer of `view` tells whether the package exists. Before an upload, a package counts as new only if the registry says twice that it lacks it. So one wrong answer cannot hide the dist-tags. If the registry answers with success and an error in the place of the dist-tags, both clients print `error: Service unavailable` with status 0, so every line has to name a version.

pnpm 12.0 writes errors as text although it gets `--json`, so the program needs 12.1 or later. Before 12.11, pnpm also ignores `fetch-retries=0` and repeats a failed request twice, which takes 70 seconds. With such a pnpm, it takes about five minutes until the program gives up on a registry that is down.

Tried on 2026-12-27 against a registry on the same machine: pnpm 12.1 and 12.31 publish a tarball with these options, also from a workspace whose settings name another registry. `pnpm publish` with Trusted Publishing is untried.

`dev-npm verify` installs a published version and tries it. The job `verify` of `release.yml` runs it for both processors after publishing, with the program of the same release. The tag and the GitHub release exist by then and stay, also if it fails.

npm 10 and 11 run every install script. So `verify` installs with `--ignore-scripts`, and `npm rebuild NAME@VERSION` then runs those of the checked package. npm 12 also needs the package in `allowScripts` of `package.json`. pnpm takes the same from `allowBuilds`, and refuses a version of the last day without `minimumReleaseAge: 0`. A pnpm that does not know `PNPM_CONFIG_HOME`, such as 12.1, can still send a login that `pnpm login` saved.

npm accepts a Trusted Publisher only for a package that exists. `dev-npm init` creates the missing packages of a repository and names its workflow as their publisher, with one login. `dev-npm check NAME...` fails until all of them exist, and the workflow `release.yml` runs it first.

## Requirements

---

<a id="01MAVHNQMXMAPT45R55YFP927S"></a>

### Pack one package for each platform

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-PACKAGES |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

For each of the commands `dev` and `dev-npm`, `scripts/pack-npm.sh` packs a program for x86-64, one for ARM64, and a main package, which depends optionally on exactly this version of both. Each package has both licences, and each program has its third-party notices. The version is the one that both programs for this machine print. The script refuses a program for another processor. It also refuses one if the file `VERSION` beside it, from `scripts/build.sh`, does not name this version and the checksum of each program. A refusal leaves the packages of an earlier run in place. The same input packed again with the same npm gives the same bytes.

---

<a id="01MAW63AC3T08CC12D9BAJYSD5"></a>

### Ship the documentation with the command

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-DOCS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`@convesoft/dev` holds every file of `docs/`, and `docs/VERSION` with what `dev --version` prints. Packing fails if one is missing from the tarball. `dev --help` finds them in the folders that npm and pnpm make.

---

<a id="01MAVHNQMX24EHDNRWGPQH848R"></a>

### Hide the launcher from the caller and the program

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-TRANSPARENT |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-NO-BYPASS](product.mara.md#01MAT5N01PBV48A545AA8XH14W) |

The program that npm installed runs in the process that the caller started. It gets the arguments byte for byte, and the same streams, terminal, process group, ignored signals and limits as in a direct call. Its exit status is the caller's.

---

<a id="01MAVHNQMXAGHY5S6P9GAFTSW8"></a>

### Explain a missing program

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-MISSING |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

Without the package for its platform in exactly its own version, or on a platform without one, the installed command prints what is wrong and what to do, and exits with 127.

---

<a id="01MAVHNQMXXF03PGXEXX2WJVQM"></a>

### Publish to npm in an order that can be repeated

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-PUBLISH |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

`dev-npm publish` publishes every tarball in a directory. The names, versions and dependencies come from the tarballs. A package goes up after npm shows every other one of the set in its `dependencies` or `optionalDependencies`. The program waits up to 30 minutes for npm to show each package, and succeeds only after npm shows all of them.

It checks everything before the first upload. It is an error if a tarball has another version than the one named, if two have the same name, if they depend on each other in a cycle, if the `package.json` of one names another access, registry or dist-tag than the program uses, or if there is none. The program skips a package that npm has with the same content. It stops if npm has one with other content or shows no checksum for it, or if npm does not answer a question.

A tarball must have exactly one `package.json` that npm could read, as `package/package.json`. After a signal, the program starts nothing more, and ends when the client that it runs has ended.

A prerelease gets the dist-tag `next`, and any other version gets `latest`. If that tag of the package is on a higher version, the new version gets the tag `old` instead. If the package does not have the tag, the new version gets it. Packages are public, and the registry is always `registry.npmjs.org`. No lifecycle script of a package runs. With `--dry-run`, the program publishes nothing.

---

<a id="01MAW6EWG8TE6BW1KAFWQE71J3"></a>

### Ask the registry without being misled

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-ASK |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

`dev-npm` asks `registry.npmjs.org` through the `view` and `dist-tag ls` of npm or pnpm. No file with settings and no variable changes the registry that it asks, and no answer from a cache counts, also not while the registry cannot be reached. Only the answer that the registry does not have a package counts as a missing one, so a package without the dist-tag `latest` is not missing. A dist-tag counts also while the registry does not show its version. A package that was unpublished, a refusal, an answer that is not readable, an error that the registry sends with success, and a failed connection are errors. An error that can pass is tried again, four times in all, with pauses of 1, 2 and 4 seconds.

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

With `"pnpm"`, every question and every upload of `publish` and `check` goes through pnpm, with the same promises. An older pnpm than 12.1.0 is an error. Version 12.0 does not write its errors as JSON, and those before pass the registry of a scope on in a form that npm ignores.

---

<a id="01MAW7TN401KXABD6BEKPTWPAT"></a>

### Declare the packages in dev.toml

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-SETTINGS |
| Status | Accepted |
| Enforcement | Behavioral |
| Contributes to | [GOAL-DECLARED-ONLY](product.mara.md#01MAT5N01P6ZVXEPPQ68CXH8P9) |

`[extension.npm]` can name the `workflow` that publishes, as a file name that ends in `.yml` or `.yaml`, and the `environment` of GitHub in which it runs. Each `[[extension.npm.package]]` has the `name` of a package, and can list `platforms`. A platform is `os-cpu` or `os-cpu-libc`: `linux`, `darwin` or `win32`, then `x64` or `arm64`, then `gnu` or `musl`, which only Linux has. The platform package is called `NAME-PLATFORM`.

Two packages with the same name are an error, and so is any other key or value. The message names the place. `publish` and `check` work without these keys, and refuse wrong ones too.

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

After a stop at any point, the same command continues with what is left. At the end, the program compares what npm says with the settings, unless npm would ask for another confirmation. It says so if it could not compare. It also names the time in which the first release must follow, and the next command.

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

The launcher is a `/bin/sh` script that ends in `exec`, so it works with every version of Node.

Rejected:

- `process.execve` of Node: it needs Node 22.15 or later. Node also stops ignoring signals that the caller ignored, as `nohup` does, ignores SIGPIPE, raises the limit of open files and changes arguments that are not UTF-8. The program inherits all of that.
- A child process of Node: a second process stands between the caller and `dev`, and has to imitate signals and job control.
- An install script that replaces the launcher with the program: many people turn install scripts off.

---

<a id="01MAW63AC3QSQY939892P7K8DY"></a>

### Find the documentation from the path of the program

| Type | Decision |
| --- | --- |
| ID | ADR-DOCS-LOOKUP |
| Status | Accepted |
| Justifies | [REQ-HELP-DOCS](command-line.mara.md#01MAW63AC3JCC6FM41Y83N00AM) |
| Justifies | [REQ-NPM-DOCS](#01MAW63AC3T08CC12D9BAJYSD5) |

`dev` looks for `dev/docs` in each folder above its program, and takes the first with its own version in `VERSION`. It starts from the real path of the program, and then from the path in `argv[0]`. pnpm keeps each package in a folder of its own and joins them with links. There, only the path that the launcher used leads back to `@convesoft/dev`. So `dev` needs to know nothing about package managers, and the lookup also works if the program lies in the same package as `docs`.

If a package manager puts the platform package further up than `@convesoft/dev`, the help names the web page.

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

The program shares the version of `dev`, because a repository has one version until release groups exist. It is a static program in Blood, like `dev`, and shares its code to run programs and find `dev.toml`. So it needs no Node of its own, and nothing but its own two platform packages is installed where the right to publish is.

It leaves to other programs what they do already: npm or pnpm asks the registry and uploads, and `tar` reads the tarballs.

Building and packing stay with each repository. `publish` does not build either: a release that is run again must send the same bytes, and the files come from several machines.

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

Dash, which is `/bin/sh` on Debian and Ubuntu, does not pass on a variable whose name is not a shell name, such as `a.b` or a function that Bash exported. A shell can also set or correct `PWD`, `OLDPWD` and `SHLVL`, and drop `_`. The program from the GitHub release has no launcher and gets everything.
