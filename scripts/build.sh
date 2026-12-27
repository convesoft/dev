#!/usr/bin/env bash
# Builds the program of a release as DIRECTORY/dev, with the licences of what it contains.
# It is static, so it runs on every Linux with an x86-64 processor. This needs musl-dev and lld.
# Usage: scripts/build.sh DIRECTORY
set -euo pipefail
PATH="$HOME/.blood/bin:$PATH"
mkdir -p "$1"
directory="$(realpath -- "$1")"
cd "$(dirname "$0")/.."

for name in dev THIRD-PARTY-NOTICES.txt; do
	if [ -d "$directory/$name" ]; then
		echo "$directory/$name is a directory. Remove it, or name another directory." >&2
		exit 1
	fi
done
new="$(mktemp -d "$directory/.dev.XXXXXXXX")"
trap 'rm -rf "$new"' EXIT
blood pkg fetch
# Blood compiles for newer processors by default.
BLOOD_CPU=x86-64 blood build dev.main --release --target x86_64-unknown-linux-musl -o "$new/dev"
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
# A rename replaces a file in one step. The program comes last, so it never lacks its licences.
mv -fT "$new/THIRD-PARTY-NOTICES.txt" "$directory/THIRD-PARTY-NOTICES.txt"
mv -fT "$new/dev" "$directory/dev"
