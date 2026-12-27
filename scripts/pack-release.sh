#!/usr/bin/env bash
# Packs everything that a release publishes. DIRECTORY/x86_64 and DIRECTORY/arm64 each hold what
# scripts/build.sh writes. DIRECTORY/npm gets the npm packages, and DIRECTORY/release the archives for
# GitHub with their checksums. Both programs must have the version of this checkout.
# Usage: scripts/pack-release.sh DIRECTORY
set -euo pipefail
directory="$(realpath -- "$1")"
CDPATH='' cd -- "$(dirname -- "$0")/.."
version="$(scripts/version.sh)"
# This also checks the processor, the version and the checksum of each program.
scripts/pack-npm.sh "$directory" "$version"

new="$(mktemp -d "$directory/.release.XXXXXXXX")"
trap 'rm -rf "$new"' EXIT
mkdir "$new/release"
for cpu in x86_64 arm64; do
	mkdir "$new/$cpu"
	# An artifact of a workflow does not keep modes, so each file gets its mode here.
	install -m 755 "$directory/$cpu/dev" "$new/$cpu"
	install -m 644 "$directory/$cpu/THIRD-PARTY-NOTICES.txt" LICENSE-APACHE LICENSE-MIT "$new/$cpu"
	tar -czf "$new/release/dev-$version-linux-$cpu.tar.gz" --owner=0 --group=0 -C "$new/$cpu" \
		dev THIRD-PARTY-NOTICES.txt LICENSE-APACHE LICENSE-MIT
done
(cd "$new/release" && sha256sum -- *.tar.gz >SHA256SUMS)
rm -rf "$directory/release"
mv -T "$new/release" "$directory/release"
