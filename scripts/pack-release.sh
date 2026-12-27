#!/usr/bin/env bash
# Packs everything that a release publishes. dist/linux-x64 and dist/linux-arm64 each hold what
# scripts/build.sh writes. dist/npm gets the npm packages that dev.toml declares, and dist/release the
# archives for GitHub with their checksums. The programs must have the version of this checkout.
# This needs `dev` and `dev-npm` on PATH.
# Usage: scripts/pack-release.sh
set -euo pipefail
CDPATH='' cd -- "$(dirname -- "$0")/.."
version="$(scripts/version.sh)"

# `dev --help` names the installed docs only if this file holds what the program prints. It does not stay,
# because a `dev` near this checkout would take these docs for its own.
new=
cleanup() {
	# The terminal and `dev` can both send the same signal. The second one must not stop this.
	trap '' HUP INT TERM
	rm -f docs/VERSION
	if [ -n "$new" ]; then rm -rf "$new"; fi
}
trap cleanup EXIT
echo "dev $version" >docs/VERSION
# This also checks the processor and the version of each program.
dev npm pack "$version" dist/npm

new="$(mktemp -d dist/.release.XXXXXXXX)"
mkdir "$new/release"
for cpu in x86_64 arm64; do
	built="dist/linux-${cpu/x86_64/x64}"
	mkdir "$new/$cpu"
	# An artifact of a workflow does not keep modes, so each file gets its mode here.
	install -m 755 "$built/dev" "$new/$cpu"
	install -m 644 "$built/THIRD-PARTY-NOTICES.txt" LICENSE-APACHE LICENSE-MIT "$new/$cpu"
	tar -czf "$new/release/dev-$version-linux-$cpu.tar.gz" --owner=0 --group=0 -C "$new/$cpu" \
		dev THIRD-PARTY-NOTICES.txt LICENSE-APACHE LICENSE-MIT
done
(cd "$new/release" && sha256sum -- *.tar.gz >SHA256SUMS)
rm -rf dist/release
mv -T "$new/release" dist/release
