# npm

`npm install -g @convesoft/dev` installs `dev`. Four packages share each version:

| Package | Content |
| --- | --- |
| `@convesoft/dev-linux-x64` | The static program for x86-64 |
| `@convesoft/dev-linux-arm64` | The static program for ARM64 |
| `@convesoft/dev` | `npm/dev.sh`, which finds the program and becomes it, and `docs/` |
| `@convesoft/dev-npm` | `npm/dev-npm.mjs`, which publishes the tarballs of any repository |

With `@convesoft/dev`, npm installs only the platform package that fits the machine.

```sh
scripts/build.sh dist/x86_64                             # on x86-64, and dist/arm64 on ARM64
scripts/pack-npm.sh dist                                 # packs all four as dist/npm/*.tgz
scripts/pack-release.sh dist                             # the same, and dist/release for GitHub
node npm/dev-npm.mjs publish 0.3.0 dist/npm --dry-run    # shows what it would publish
node npm/dev-npm.mjs publish 0.3.0 dist/npm              # publishes it
```

As the `publish` command of `[release]`, this is `dev npm publish {version} dist/npm`. It runs the installed `@convesoft/dev-npm` in the version that `.github/tools` pins, as in any other repository. The README of that package, `npm/dev-npm.md`, shows how.

The program drops the settings of npm in the environment that change what a command does, such as `npm_config_tag`, and so does `scripts/npm.sh` for `scripts/pack-npm.sh`. The program asks the registry with curl, because a file with settings of npm can change the answer. Behind a proxy, set `HTTPS_PROXY`. Pack once and publish those files. Another version of npm can compress the same content differently, and the program then refuses it.

npm accepts a Trusted Publisher only for a package that exists. So the first version of each package, a placeholder, needs a login. `dev-npm check NAME...` fails until all of them exist, and the workflow `release.yml` runs it first.

## Requirements

---

<a id="01MAVHNQMXMAPT45R55YFP927S"></a>

### Pack one package for each platform

| Type | Requirement |
| --- | --- |
| ID | REQ-NPM-PACKAGES |
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-ONE-COMMAND](product.mara.md#01MAT5N01P9XRN4A1CK1BQ97FY) |

`scripts/pack-npm.sh` packs a program for x86-64, one for ARM64, the main package, which depends optionally on exactly this version of both, and `@convesoft/dev-npm`, which depends on nothing. Each package has both licences, and each program has its third-party notices. The version is the one that the program for this machine prints. The script refuses a program for another processor. It also refuses one if the file `VERSION` beside it, from `scripts/build.sh`, does not name this version and the checksum of the program. A refusal leaves the packages of an earlier run in place. The same input packed again with the same npm gives the same bytes.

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
| Status | Draft |
| Enforcement | Behavioral |
| Contributes to | [GOAL-RESUMABLE-RELEASE](product.mara.md#01MAT5N01PDHBE822B18S06DGQ) |

`dev-npm publish` publishes every tarball in a directory. The names, versions and dependencies come from the tarballs. A package goes up after npm shows every other one of the set in its `dependencies` or `optionalDependencies`. The program waits up to 30 minutes for npm to show each package, and succeeds only after npm shows all of them.

It checks everything before the first upload. It is an error if a tarball has another version than the one named, if two have the same name, if they depend on each other in a cycle, if the `package.json` of one names another access, registry or dist-tag than the program uses, or if there is none. The program skips a package that npm has with the same content. It stops if npm has one with other content or shows no checksum for it, or if npm does not answer a question.

A prerelease gets the dist-tag `next`, and any other version gets `latest`. If that tag of the package is on a higher version, the new version gets the tag `old` instead. Packages are public, and the registry is always `registry.npmjs.org`. No lifecycle script of a package runs. With `--dry-run`, the program publishes nothing.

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

`dev` looks for `docs` and `dev/docs` in each folder above its program, and takes the first with its own version in `VERSION`. It starts from the real path of the program, and then from the path in `argv[0]`. pnpm keeps each package in a folder of its own and joins them with links. There, only the path that the launcher used leads back to `@convesoft/dev`. So `dev` needs to know nothing about package managers, and the lookup also works if the program lies in the same package as `docs`.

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

The npm package `@convesoft/dev-npm` holds a program that publishes finished tarballs. A repository names it in `publish` of `[release]`, so `dev` itself knows nothing about npm. It needs no protocol, because `publish` is a plain command. The order of the packages comes from the dependencies between the tarballs, so there is nothing to configure.

The program shares the version of `dev`, because a repository has one version until release groups exist. It has no dependencies of its own, because it runs where the right to publish is.

Building and packing stay with each repository. `publish` does not build either: a release that is run again must send the same bytes, and the files come from several machines.

Rejected: the same script copied into each repository, and npm support inside `dev`.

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
