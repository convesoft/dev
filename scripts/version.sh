#!/usr/bin/env bash
# Prints the version of `dev`, `dev-npm` and `dev-cargo`, or writes VERSION into the source instead.
# Usage: scripts/version.sh [VERSION]
set -euo pipefail
CDPATH='' cd -- "$(dirname -- "$0")/.."
file=dev/help.blood
if [ $# -gt 0 ]; then
	if ! [[ "$1" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]]; then
		echo "Not a version: $1" >&2
		exit 2
	fi
	sed -i "s/^pub const VERSION: str = \".*\"$/pub const VERSION: str = \"$1\"/" "$file"
	exit
fi
version="$(sed -n 's/^pub const VERSION: str = "\(.*\)"$/\1/p' "$file")"
if [ -z "$version" ]; then
	echo "$file has no line that starts with: pub const VERSION: str =" >&2
	exit 1
fi
echo "$version"
