#!/usr/bin/env bash
# Builds the programs of a release as DIRECTORY/dev and DIRECTORY/dev-npm, with their licences and
# those of what they contain. They are static, so they run on every Linux with the kind of processor that this machine has: x86-64
# or ARM64. VERSION beside them holds what each prints as its version, and its checksum, because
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

for name in dev dev-npm VERSION THIRD-PARTY-NOTICES.txt LICENSE-APACHE LICENSE-MIT; do
	if [ -d "$directory/$name" ]; then
		echo "$directory/$name is a directory. Remove it, or name another directory." >&2
		exit 1
	fi
done
new="$(mktemp -d "$directory/.dev.XXXXXXXX")"
trap 'rm -rf "$new"' EXIT
blood pkg fetch
BLOOD_CPU="$cpu" blood build dev.main --release --target "$target" -o "$new/dev"
BLOOD_CPU="$cpu" blood build npm.main --release --target "$target" -o "$new/dev-npm"
chmod 755 "$new/dev" "$new/dev-npm"

blood="$(dirname "$(readlink -f "$(command -v blood)")")"
{
	echo "dev and dev-npm contain parts of the standard library and packages of Blood. Their licences follow."
	for file in LICENSE THIRD-PARTY-NOTICES.md UNICODE-LICENSE.txt; do
		echo
		cat "$blood/$file"
	done
	printf '\ndev and dev-npm contain musl, the C library. Its licences follow.\n\n'
	cat /usr/share/doc/musl-dev/copyright
} >"$new/THIRD-PARTY-NOTICES.txt"
cp LICENSE-APACHE LICENSE-MIT "$new"
for name in dev dev-npm; do
	"$new/$name" --version
	sha256sum <"$new/$name"
done >"$new/VERSION"
# A rename replaces a file in one step. The programs come last, so they never lack their licences.
for name in THIRD-PARTY-NOTICES.txt LICENSE-APACHE LICENSE-MIT VERSION dev dev-npm; do
	mv -fT "$new/$name" "$directory/$name"
done
