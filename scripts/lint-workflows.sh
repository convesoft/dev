#!/usr/bin/env bash
# Lints .github/workflows/ with actionlint, which checks the `run` scripts with shellcheck, and then
# the shell scripts with shellcheck. The cache of the user keeps the archives of both programs. Each
# run compares them with the checksums here. To move to another release, change its version and both
# checksums.
set -euo pipefail
CDPATH='' cd -- "$(dirname -- "$0")/.."

actionlint=1.7.12
shellcheck=0.12.0
case "$(uname -sm)" in
"Linux x86_64")
	actionlint_file=linux_amd64 actionlint_sha256=8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8
	shellcheck_file=linux.x86_64 shellcheck_sha256=11b3672390576d2dc9d7172d52d51a90f917100b07e0f840a1a96bcc6bc9294e
	;;
"Linux aarch64")
	actionlint_file=linux_arm64 actionlint_sha256=325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6
	shellcheck_file=linux.aarch64 shellcheck_sha256=67c620344c90f87fe229844d537bc45499c9e6bb93efeb136d0ccf05b6f51aed
	;;
*)
	echo "scripts/lint-workflows.sh runs on Linux with an x86-64 or ARM64 processor, not on $(uname -sm)." >&2
	exit 1
	;;
esac

cache="${XDG_CACHE_HOME:-$HOME/.cache}/dev-lint"
mkdir -p "$cache"
tools="$(mktemp -d "$cache/.tools.XXXXXXXX")"
trap 'rm -rf "$tools"' EXIT

# fetch URL SHA256 MEMBER extracts one file of the archive, and downloads the archive if the cache
# lacks it or has other content.
fetch() {
	local archive="$cache/${1##*/}"
	if ! sha256sum --status -c - <<<"$2  $archive" 2>/dev/null; then
		curl -fsSL --retry 5 -o "$tools/archive" "$1"
		sha256sum --quiet -c - <<<"$2  $tools/archive"
		mv -fT "$tools/archive" "$archive"
	fi
	tar --no-same-owner -xzf "$archive" -C "$tools" "$3"
}
fetch "https://github.com/rhysd/actionlint/releases/download/v$actionlint/actionlint_${actionlint}_$actionlint_file.tar.gz" \
	"$actionlint_sha256" actionlint
fetch "https://github.com/koalaman/shellcheck/releases/download/v$shellcheck/shellcheck-v$shellcheck.$shellcheck_file.tar.gz" \
	"$shellcheck_sha256" "shellcheck-v$shellcheck/shellcheck"
shellcheck="$tools/shellcheck-v$shellcheck/shellcheck"

# This also stops if shellcheck cannot start, which actionlint would pass over in silence.
"$shellcheck" scripts/*.sh npm/*.sh
# actionlint takes the next folder upwards with `.git` for the repository. That could be another one, or
# none in a copy without Git. So it gets a folder of its own. No workflow holds Python, so the result
# does not depend on a pyflakes on PATH.
mkdir "$tools/repository" "$tools/repository/.git"
cp -R .github "$tools/repository"
cd "$tools/repository"
"$tools/actionlint" -shellcheck "$shellcheck" -pyflakes=
