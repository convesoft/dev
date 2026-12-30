# dev

One command to set up, build, test, check and release any repository. `dev` runs the commands that a repository declares in its `dev.toml`, and knows nothing about languages or build tools. It is written in [Blood](https://github.com/anomalyco/blood).

## Use

```toml
# dev.toml
format = 1

[task.test]
run = "cargo test"

[task.test.variant.affected]
run = "cargo affected run"

[task.build]
run = "cargo build"

[task.build.variant.release]
args = ["--release"]

[task.checks]
needs = ["test", "build"]

[setup]
run = "cargo fetch"

[doctor]
programs = ["cargo"]

[guard]  # needs a dev later than 0.4.0
refuse = ["cargo build", "cargo test"]

[release]
tag = "v{version}"
read_version = "scripts/version.sh"
set_version = "scripts/set-version.sh {version}"
publish = "scripts/publish.sh {version}"
assets = ["dist/*.tar.gz"]
```

```sh
dev list                       # the tasks of this repository
dev test my_test               # arguments go to the command
dev build --variant release
dev test --variant affected    # any named variant of a task
dev test --project web         # run a task in one project of a monorepo
dev test --root                # run only the root task of a monorepo
dev test --changed             # run a task only in the projects affected by changes
dev checks                     # everything it needs, side by side, with a list of results
dev checks --plan              # what that would run
dev exec cargo test slots      # any command, in the queue of this machine
dev status                     # what runs and waits on this machine
dev setup                      # prepares a new checkout
dev doctor                     # names the programs of [doctor] that are missing
dev hook install               # optional: makes coding agents call dev instead of the commands in [guard]
dev release plan               # the next version, its notes and the commands that make it
dev release apply              # writes that version, ready for a pull request
dev release publish            # after the merge: the tag, your publish command and the GitHub release
```

`publish` can be any command that is safe to repeat. Two extensions replace scripts of your own:

- [`@convesoft/dev-npm`](npm/package/README.md) for npm packages. `dev npm pack` makes the tarballs from the programs and files that you built, and `dev npm publish` publishes them.
- [`@convesoft/dev-cargo`](cargo/package/README.md) for Rust crates. `dev cargo version` reads and writes the version, and `dev cargo publish` publishes to crates.io.

For both, `init` creates the packages before the first release, and lets your workflow publish them. In `dev.toml`, `[release]` and tasks can name them directly:

```toml
[release]
tag = "v{version}"
version = { extension = "cargo" }
publish = { task = "publish" }

[task.publish]
extension = "cargo"
```

In a monorepo, each project can have its own task `publish`, and with a `tag` of its own also its own version and release.

A program `dev-NAME` on your `PATH` works as a subcommand: `dev npm publish` runs `dev-npm publish`. Commands of `dev` and tasks of the repository come first.

`dev --help` describes the command line and names the folder with the documentation of the installed version. The rules for `dev.toml` are in [docs/configuration.mara.md](docs/configuration.mara.md), those for monorepo projects in [docs/projects.mara.md](docs/projects.mara.md), those for `[release]` in [docs/releases.mara.md](docs/releases.mara.md), and those for `[guard]` in [docs/queue.mara.md](docs/queue.mara.md).

## Install

`dev` runs on Linux with an x86-64 or ARM64 processor and needs nothing else.

Install `dev` with npm, pnpm or mise:

```sh
npm install -g --allow-scripts=@convesoft/dev @convesoft/dev
pnpm add -g --allow-build=@convesoft/dev @convesoft/dev
mise use -g 'npm:@convesoft/dev[allow_builds=@convesoft/dev,allow_low_downloads=true]'
```

mise refuses a package whose name is younger than 30 days, and `allow_low_downloads` permits this one. It also waits 24 hours before it installs a new version.

An install script puts the program in the place of the command, so nothing runs between you and `dev`. Without the permission in these commands, `dev` only says that the script did not run, and exits with 127. To update:

- **npm:** run the same command again, because npm 12 forgets the permission. To keep it for `npm update -g`, run `npm config set allow-scripts=@convesoft/dev --location=user` once. This replaces the list that `npm config get allow-scripts` shows, so add its packages, separated by commas. If your settings have `ignore-scripts=true`, add `--ignore-scripts=false` to the command.
- **pnpm:** `pnpm update -g` keeps the permission.
- **mise:** `mise upgrade` keeps it.

Up to version 0.4.1-rc.1, `dev` needed no permission. To update from there with npm or pnpm, use the command for a new installation. With mise, run its command too, and then `mise upgrade npm:@convesoft/dev`. If mise already installed a version whose script did not run, end with `mise install -f npm:@convesoft/dev` instead.

Or download the latest release from GitHub, which needs curl:

```sh
(
  case "$(uname -m)" in
    x86_64) platform=linux-x86_64 ;;
    aarch64) platform=linux-arm64 ;;
    *) echo "There is no dev for $(uname -m)." >&2; exit 1 ;;
  esac
  url=https://github.com/convesoft/dev/releases
  cd "$(mktemp -d)" &&
    curl -fsSLO "$url/latest/download/SHA256SUMS" &&
    archive="$(grep -o "dev-[^ ]*-$platform\.tar\.gz" SHA256SUMS)" &&
    version="${archive#dev-}" &&
    curl -fsSLO "$url/download/v${version%"-$platform.tar.gz"}/$archive" &&
    sha256sum --ignore-missing -c SHA256SUMS &&
    tar -xzf "$archive" &&
    mkdir -p ~/.local/bin &&
    cp dev ~/.local/bin/.dev.new &&
    mv ~/.local/bin/.dev.new ~/.local/bin/dev
)
```

Run the same command again to update. Install `dev` in only one of these ways, so that a machine has one version. To build from a checkout instead, run `scripts/install.sh [DIRECTORY]`. This needs Clang 16 or later, and Blood 0.0.28 in `~/.blood/bin` or on `PATH`. The directory is `~/.local/bin` by default.

## Share the machine

With a settings file, the tasks of all terminals and agents share one queue, so that they do not overload the machine. Every key has a default, so the file can be empty:

```toml
# ~/.config/dev/config.toml
slots = 4  # tasks that run at once
```

A task with `weight = "exclusive"`, such as a benchmark, waits until it is alone. One with `weight = "light"` never waits. The other settings are in [docs/queue.mara.md](docs/queue.mara.md).

`dev exec` puts any other command in the same queue, also in a repository without `dev.toml`. Use the task if the repository has one:

```sh
dev exec cargo test slots
dev exec --exclusive cargo bench
```

`dev exec npm test` runs npm in the queue, while `dev npm` starts the [extension](docs/adapters.mara.md) `dev-npm`.

`dev status` shows what runs and waits. Without a settings file, there is no queue and every task runs at once.

## Release

1. On a new branch from `main`, look at the plan and write the version. Without `--version`, the commits decide it. This needs `dev` 0.4.1 or later.

   ```sh
   dev release plan --version 0.5.0
   dev release apply --version 0.5.0
   ```

2. Open a pull request with that change and merge it.
3. Start the workflow `Release` on `main`. It builds, tests and packs `dev`, `dev-npm` and `dev-cargo` for both processors, installs the npm packages and shows what it would publish. This publishes nothing:

   ```sh
   gh workflow run release.yml -R convesoft/dev --ref main
   ```

4. Start it again with `-f dry_run=false`. After the same steps, it runs `dev release publish` with the `dev` that `.github/tools` pins, which creates the tag, publishes to npm and then creates the GitHub release. Then it installs all three commands (`dev`, `dev-npm` and `dev-cargo`) from npm on both processors and starts them. If that job fails, the release exists, but does not work for users.

If the job `publish` stops, use "Re-run failed jobs" on that run within 30 days. It continues with the same files, which GitHub deletes after that. A new run builds new ones, and the release stops if npm has other content for that version. Then raise the version.

## License

dev is available under your choice of the [MIT license](LICENSE-MIT) or the [Apache License 2.0](LICENSE-APACHE).

Unless you explicitly state otherwise, any contribution intentionally submitted for inclusion in dev by you, as defined in the Apache-2.0 license, shall be dual licensed as above, without any additional terms or conditions.
