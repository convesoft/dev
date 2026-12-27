# dev

One command to set up, build, test, check and release any repository. `dev` runs the commands that a repository declares in its `dev.toml`, and knows nothing about languages or build tools. It is written in [Blood](https://github.com/anomalyco/blood).

## Use

```toml
# dev.toml
format = 1

[task.test]
run = "cargo test"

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
dev checks                     # everything it needs, with a list of results
dev checks --plan              # what that would run
dev test --affected            # only if something changed since the remote's default branch
dev test --affected --base main  # the same for another branch, or without a remote
dev setup                      # prepares a new checkout
dev doctor                     # names the programs of [doctor] that are missing
dev release plan               # the next version, its notes and the commands that make it
dev release apply              # writes that version, ready for a pull request
dev release publish            # after the merge: the tag, your publish command and the GitHub release
```

`dev --help` describes the command line. The rules for `dev.toml` are in [docs/configuration.mara.md](docs/configuration.mara.md), and those for `[release]` in [docs/releases.mara.md](docs/releases.mara.md).

## Install

`dev` runs on Linux with an x86-64 or ARM64 processor and needs nothing else. If [Berth](https://github.com/convesoft/berth) is installed, the tasks of all terminals and agents share its queue, so that they do not overload the machine. With access to this repository, download the latest release:

```sh
(
  case "$(uname -m)" in
    x86_64) platform=linux-x86_64 ;;
    aarch64) platform=linux-arm64 ;;
    *) echo "There is no dev for $(uname -m)." >&2; exit 1 ;;
  esac
  cd "$(mktemp -d)" &&
    gh release download -R convesoft/dev -p "dev-*-$platform.tar.gz" -p SHA256SUMS &&
    sha256sum --ignore-missing -c SHA256SUMS &&
    tar -xzf dev-*-"$platform".tar.gz &&
    mkdir -p ~/.local/bin &&
    cp dev ~/.local/bin/.dev.new &&
    mv ~/.local/bin/.dev.new ~/.local/bin/dev
)
```

Run it again to update. Releases have a program for ARM64 from 0.3.0 on. To build from a checkout instead, run `scripts/install.sh [DIRECTORY]`. This needs Clang 16 or later, and Blood 0.0.25 in `~/.blood/bin` or on `PATH`. The directory is `~/.local/bin` by default.

## Release

Raise `VERSION` in `dev/help.blood` and merge it. Then start the workflow `Release` on `main`. It tests the programs that it publishes, one for x86-64 and one for ARM64. Without `dry_run=false`, it publishes nothing.

```sh
gh workflow run release.yml -R convesoft/dev -f dry_run=false
```

## License

dev is available under your choice of the [MIT license](LICENSE-MIT) or the [Apache License 2.0](LICENSE-APACHE).

Unless you explicitly state otherwise, any contribution intentionally submitted for inclusion in dev by you, as defined in the Apache-2.0 license, shall be dual licensed as above, without any additional terms or conditions.
