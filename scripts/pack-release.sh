#!/usr/bin/env bash
# Packs everything that a release publishes. DIRECTORY/linux-x64 and DIRECTORY/linux-arm64 each hold
# what scripts/build.sh writes. DIRECTORY/npm gets the npm packages, and DIRECTORY/release the archives for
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
	built="$directory/linux-${cpu/x86_64/x64}"
	mkdir "$new/$cpu"
	# An artifact of a workflow does not keep modes, so each file gets its mode here.
	install -m 755 "$built/dev" "$new/$cpu"
	install -m 644 "$built/THIRD-PARTY-NOTICES.txt" LICENSE-APACHE LICENSE-MIT "$new/$cpu"
	tar -czf "$new/release/dev-$version-linux-$cpu.tar.gz" --owner=0 --group=0 -C "$new/$cpu" \
		dev THIRD-PARTY-NOTICES.txt LICENSE-APACHE LICENSE-MIT
done
(cd "$new/release" && sha256sum -- *.tar.gz >SHA256SUMS)
rm -rf "$directory/release"
mv -T "$new/release" "$directory/release"
