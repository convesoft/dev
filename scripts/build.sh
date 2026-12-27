#!/usr/bin/env bash
# Builds the program of a release as DIRECTORY/dev, with its licences and those of what it contains.
# It is static, so it runs on every Linux with the kind of processor that this machine has: x86-64
# or ARM64. VERSION beside it holds what the program prints as its version, and its checksum, because
# scripts/pack-npm.sh cannot run a program for another processor. This needs musl-dev and lld.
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

for name in dev VERSION THIRD-PARTY-NOTICES.txt LICENSE-APACHE LICENSE-MIT; do
	if [ -d "$directory/$name" ]; then
		echo "$directory/$name is a directory. Remove it, or name another directory." >&2
		exit 1
	fi
done
new="$(mktemp -d "$directory/.dev.XXXXXXXX")"
trap 'rm -rf "$new"' EXIT
blood pkg fetch
BLOOD_CPU="$cpu" blood build dev.main --release --target "$target" -o "$new/dev"
chmod 755 "$new/dev"

blood="$(dirname "$(readlink -f "$(command -v blood)")")"
{
	echo "dev contains parts of the standard library and packages of Blood. Their licences follow."
	for file in LICENSE THIRD-PARTY-NOTICES.md UNICODE-LICENSE.txt; do
		echo
		cat "$blood/$file"
	done
	printf '\ndev contains musl, the C library. Its licences follow.\n\n'
	cat /usr/share/doc/musl-dev/copyright
} >"$new/THIRD-PARTY-NOTICES.txt"
cp LICENSE-APACHE LICENSE-MIT "$new"
{ "$new/dev" --version; sha256sum <"$new/dev"; } >"$new/VERSION"
# A rename replaces a file in one step. The program comes last, so it never lacks its licences.
for name in THIRD-PARTY-NOTICES.txt LICENSE-APACHE LICENSE-MIT VERSION dev; do
	mv -fT "$new/$name" "$directory/$name"
done
