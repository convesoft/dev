#!/usr/bin/env bash
# Builds the programs of a release as DIRECTORY/dev, DIRECTORY/dev-npm and DIRECTORY/dev-cargo, with
# their licences and those of what they contain. They are static, so they run on every Linux with the
# kind of processor that this machine has: x86-64 or ARM64. This needs musl-dev and lld.
# With `dev`, `dev-blood` and its helper on PATH, `dev` builds only the programs that a change affects.
# It keeps those in dist/programs of this checkout, also if DIRECTORY is elsewhere.
# Usage: scripts/build.sh DIRECTORY
set -euo pipefail
PATH="$HOME/.blood/bin:$PATH"
# Blood compiles for newer processors by default. For ARM64, only `generic` means plain ARMv8-A:
# Blood can ignore another name, such as armv8-a, without a word.
case "$(uname -sm)" in
"Linux x86_64") target=x86_64-unknown-linux-musl cpu=x86-64 ;;
"Linux aarch64") target=aarch64-unknown-linux-musl cpu=generic ;;
*)
	echo "scripts/build.sh builds on Linux with an x86-64 or ARM64 processor, not on $(uname -sm)." >&2
	exit 1
	;;
esac
mkdir -p "$1"
directory="$(realpath -- "$1")"
CDPATH='' cd -- "$(dirname -- "$0")/.."

# The extension is optional, so that a machine without it can build it and everything else.
reuse=no
if command -v dev >/dev/null && command -v dev-blood >/dev/null && command -v dev-blood.inputs-v1 >/dev/null; then reuse=yes; fi

for name in dev dev-npm dev-cargo THIRD-PARTY-NOTICES.txt LICENSE-APACHE LICENSE-MIT; do
	if [ -d "$directory/$name" ]; then
		echo "$directory/$name is a directory. Remove it, or name another directory." >&2
		exit 1
	fi
done
new="$(mktemp -d "$directory/.dev.XXXXXXXX")"
trap 'rm -rf "$new"' EXIT
blood pkg fetch
export BLOOD_CPU="$cpu"
for name in dev npm cargo; do
	program="dev-$name"
	[ "$name" != dev ] || program=dev
	if [ "$reuse" = yes ]; then
		dev build --variant "$name" -- --target "$target"
		cp "dist/programs/$program" "$new/$program"
	else
		blood build "$name.main" --release --target "$target" -o "$new/$program"
	fi
done
chmod 755 "$new/dev" "$new/dev-npm" "$new/dev-cargo"

blood="$(dirname "$(readlink -f "$(command -v blood)")")"
blood_version="$(blood --version | awk 'NR == 1 { print $2 }')"
if [ -z "$blood_version" ]; then
	echo "blood --version did not report a version." >&2
	exit 1
fi
# workspace.blood can pin a toolchain other than the default that blood resolves to. Take the
# licences of the toolchain that blood --version reports, and fall back to the resolved one.
if [ -f "$(dirname "$blood")/v$blood_version/LICENSE" ]; then
	blood="$(dirname "$blood")/v$blood_version"
elif [ -f "$HOME/.blood/toolchains/v$blood_version/LICENSE" ]; then
	blood="$HOME/.blood/toolchains/v$blood_version"
fi
{
	echo "dev, dev-npm and dev-cargo contain parts of the standard library and packages of Blood. Their licences follow."
	for file in LICENSE THIRD-PARTY-NOTICES.md UNICODE-LICENSE.txt; do
		echo
		cat "$blood/$file"
	done
	printf '\ndev, dev-npm and dev-cargo contain musl, the C library. Its licences follow.\n\n'
	cat "${BLOOD_MUSL_SYSROOT:-}/usr/share/doc/musl-dev/copyright"
} >"$new/THIRD-PARTY-NOTICES.txt"
cp LICENSE-APACHE LICENSE-MIT "$new"
"$new/dev" --version
"$new/dev-npm" --version
"$new/dev-cargo" --version
# A rename replaces a file in one step. The programs come last, so they never lack their licences.
for name in THIRD-PARTY-NOTICES.txt LICENSE-APACHE LICENSE-MIT dev dev-npm dev-cargo; do
	mv -fT "$new/$name" "$directory/$name"
done
