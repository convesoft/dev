# dev-npm

Sets up npm packages with one command, packs them from finished programs and files, publishes them in the order of their dependencies, and checks what npm hands out afterwards. It is a static program for Linux on x86-64 and ARM64, and needs `tar` with gzip, and npm, or pnpm 12.1 or later.

```sh
npm install -g --allow-scripts=@convesoft/dev-npm @convesoft/dev-npm@VERSION
pnpm add -g --allow-build=@convesoft/dev-npm @convesoft/dev-npm@VERSION       # the same with pnpm
```

Replace `VERSION` with a fixed version, because the program runs where the right to publish is. An install script puts the program in place. Without the permission in these commands, `dev-npm` only says that the script did not run, and exits with 127. npm needs the permission again for each update.

```sh
dev-npm version [VERSION]                 # prints or writes the version in package.json and lockfile
dev-npm init                              # creates the packages and names their publisher
dev-npm pack [VERSION [DIRECTORY]]        # makes the tarballs (defaults: DEV_VERSION, dist/npm)
dev-npm publish [VERSION [DIRECTORY]] --dry-run  # shows what it would publish
dev-npm publish [VERSION [DIRECTORY]]     # publishes every *.tgz in DIRECTORY
dev-npm check                             # fails if npm lacks a package in dev.toml
dev-npm verify 1.2.3                      # installs them from npm and starts them
```

Without an installation, `npx` and `pnpm dlx` do the same:

```sh
npx --yes --allow-scripts=@convesoft/dev-npm @convesoft/dev-npm@VERSION check @me/tool
pnpm dlx @convesoft/dev-npm@VERSION check @me/tool
```

npm 12 keeps what `npx` installed. If you ran `npx` without `--allow-scripts` first, the same version stays blocked, also with it. Then delete the folder `_npx` in the folder that `npm config get cache` prints.

If your settings have `ignore-scripts=true`, add `--ignore-scripts=false` to the commands of `npm` and `npx`.

With [`dev`](https://github.com/convesoft/dev), it is the `publish` command of a release:

```toml
[release]
publish = "npx --yes --allow-scripts=@convesoft/dev-npm @convesoft/dev-npm@VERSION publish {version} dist/npm"
```

- Every tarball must have the version that you name. All are checked before the first one goes up.
- A package goes up after npm shows those of the others that it depends on. That can take up to 30 minutes for each.
- It is safe to repeat. A package that npm has with the same content is skipped, and other content is an error. So pack once, and publish the same files again.
- A prerelease gets the dist-tag `next`, and any other version `latest`. If that tag is on a higher version, the new one gets `old`.
- Packages are public, and the registry is always `registry.npmjs.org`. Log in as for `npm publish`, with Trusted Publishing or a token. Behind a proxy, set `HTTPS_PROXY`.
- Your `.npmrc` can hold the login and the proxy. It cannot change the registry, the dist-tag or the access.

## Set up the packages

Name the packages in `dev.toml`, and the workflow in `.github/workflows` that publishes them:

```toml
[extension.npm]
workflow = "release.yml"
environment = "release"                  # only if the workflow uses one

[[extension.npm.package]]
name = "@me/tool"
platforms = ["linux-x64", "linux-arm64"] # also @me/tool-linux-x64 and @me/tool-linux-arm64
```

Then run `dev npm init`, or `dev npm init --dry-run` to only see the plan. It creates the packages that npm lacks, and lets the workflow publish all of them with Trusted Publishing, so you need no token.

- It needs npm 11.15 or later, also with `client = "pnpm"`, a terminal, and an npm account with two-factor authentication. The remote `origin` must lead to github.com.
- npm asks you to log in and then to confirm. Choose there to skip further questions for 5 minutes.
- Publish the next release within two days. After that, npm no longer accepts the workflow. Remove it with `npm trust revoke`, and run `init` again.
- It never changes a publisher that is there already. If a package has only others, `init` says how to remove them.
- It is safe to repeat, and continues after a stop.
- The login is only for this run and ends with it. It does not touch your `.npmrc` and does not read it either. Behind a proxy, set `HTTPS_PROXY`.
- A platform is `os-cpu` or `os-cpu-libc`, with `linux`, `darwin` or `win32`, then `x64` or `arm64`, then `gnu` or `musl` for Linux.

## Pack the packages

Say in `dev.toml` what is in each package. Every path starts at the folder of `dev.toml`:

```toml
[extension.npm]
license = "MIT"

[[extension.npm.package]]
name = "@me/tool"
description = "Does one thing well"
platforms = ["linux-x64", "linux-arm64", "darwin-arm64"]
program = "dist/{platform}/tool"                # the finished program for each platform
launcher = "shell"
files = ["docs"]                                # in the main package
platform_files = ["dist/{platform}/NOTICES.txt"] # in the package of each platform
```

Build the programs, then run `dev npm pack 1.2.3 dist/npm`. It writes one tarball for each platform and one for `@me/tool`, ready for `publish`.

`launcher` decides how the command starts the program, which has the name of the file in `program`:

| Launcher | How it works |
| --- | --- |
| `"shell"` | A small script turns into the program. It needs no Node and no install script. For Linux and macOS 12.3 or later |
| `"node"` | Node starts the program and passes everything on. For Windows too. Start-up takes a little longer |
| `"direct"` | An install script puts the program in place, so nothing runs before it. For Linux and macOS. The user has to allow the script |

Without `launcher`, there is no command, and the program is `bin/tool` in the package of its platform. Then your own code can start it.

With `"direct"`, tell your users how to allow the script. Without it, the command only shows how:

```sh
npm install -g --allow-scripts=@me/tool @me/tool
pnpm add -g --allow-build=@me/tool @me/tool
mise use -g 'npm:@me/tool[allow_builds=@me/tool]' && mise install -f npm:@me/tool
```

A library, or any package with a `package.json` of its own, names its folder:

```toml
[[extension.npm.package]]
name = "@me/library"
from = "packages/library"                       # or "." if package.json is beside dev.toml
```

- `from` packs what npm would pack from that folder. `pack` sets the version, and adds the packages of the platforms and the launcher, if there are any. Build the library first.
- With `from = "."`, that is the whole repository, also `dev.toml`, unless `files` in `package.json` or a file `.npmignore` says less.
- The folder for the tarballs can be in that of `from`, such as `dist/npm` with `"files": ["dist"]`. The tarballs of the last run there never go into the package. If you change the folder, delete the old one, or `pack` can refuse its tarballs.
- The files `LICENSE*` beside `dev.toml` go into every package, and `README.md` into the main one. A folder in `from` can have its own.
- `repository` in `package.json` comes from the remote `origin`, if that is on github.com.
- `pack` checks that each program is for its platform and has the version. It starts those for this machine with `--version`, and looks for the version as text in the others. It also checks that every file is in its tarball.
- If something is wrong or missing, it says what, and the tarballs in the folder stay as they were. Otherwise it replaces them all. So the folder may hold nothing else, and must not be in a folder that `files` or `platform_files` names.
- On Windows, the file of the program ends in `.exe`. Leave that out in `program`.
- `pack` uses npm, or only pnpm with `client = "pnpm"`. See [Use pnpm](#use-pnpm).

## Monorepos with projects

In a repository with projects, each folder with a `dev.toml` can declare its own `[[extension.npm.package]]` tables. Every path in a package table starts at the folder of its `dev.toml`.

- Put `client`, `workflow`, `environment` and `license` only in the `dev.toml` at the root. In a project `dev.toml`, they are an error.
- At the root, `init`, `pack`, `check` and `verify` cover the packages of the root and of every project. Inside the folder of a project, they cover only the packages of that project. When `DEV_PROJECT` is set (as for an extension task), they cover only that project, or only the root `dev.toml` when it is empty.
- Two `dev.toml` files cannot declare the same package name.
- A project without a `LICENSE` file beside its `dev.toml` gets the `LICENSE` files of the root.
- `dev-npm` uses the same project discovery as `dev`, so `exclude`, `.gitignore` and submodules apply here too. Finding projects needs `git`; in a repository with a single `dev.toml` at the root, `pack`, `publish`, `check` and `verify` still work without `git`.

## Check a published version

`dev npm verify 1.2.3` installs each package in `dev.toml` from npm into a new, empty folder, and fails if one does not work. With names after the version, it checks those and needs no `dev.toml`.

- It starts each command of the package with `--version`. The command must succeed within a minute, and its output must have the version. Node imports a package without a command, if it has an entry point.
- npm can take a while to show a new version. `verify` waits up to 30 minutes for it.
- It needs no login, and your `.npmrc` does not change the result. Behind a proxy, set `HTTPS_PROXY`.
- Only the package itself can run install scripts, not those that it depends on.

In a workflow, run it in a job after the one that publishes. That job needs no right to publish, and can run on each kind of machine that you support.

## Use pnpm

By default, every command uses npm. To use pnpm for all but `init`, say so in the `dev.toml` of the repository:

```toml
[extension.npm]
client = "pnpm"
```

This needs pnpm 12.1 or later, and `pack` needs 12.23 or later. Only `verify` needs Node then, for a package without a command. Nobody has tried Trusted Publishing on npm with it here yet.

`pack` then calls `pnpm pack`, which turns the notations of pnpm in `package.json` into what npm understands:

- `workspace:*`, `workspace:^` and `workspace:~` become the version that you pack, also if the `package.json` of the other package has another one. `dev.toml` must declare that package. In `devDependencies`, any package of the workspace can stand.
- `workspace:^1.0.0` and `workspace:../other` are errors, because they do not follow the version of the release.
- `catalog:` becomes the version in `pnpm-workspace.yaml`.
- Fields such as `main` in `publishConfig` replace those at the top. `directory` and `name` there are errors.
- `packageManager`, the settings in `pnpm` and scripts such as `prepack` are not in the package.

No script and no hook of the repository runs, such as `prepack` or `.pnpmfile.cjs`. Every command uses the pnpm on the `PATH`, not the version in `packageManager`, and writes no lockfile into the repository. For a Corepack shim on the `PATH`, `dev-npm` sets `COREPACK_ENABLE_PROJECT_SPEC=0` and `COREPACK_ENABLE_AUTO_PIN=0` so Corepack 0.34.5 or later runs its active pnpm 12 instead of `packageManager`. pnpm chooses the same files as npm, with one difference that can surprise: if a package of a workspace has its own `.npmignore` or `.gitignore`, the file at the root of the workspace does not count for it.
