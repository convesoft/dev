#!/usr/bin/env bash
# Checks that npm has each package of `dev`. npm accepts a Trusted Publisher only for a package that
# exists, so a release would stop after its tag.
# Usage: scripts/check-npm.sh
set -euo pipefail
missing=()
for name in dev-linux-x64 dev-linux-arm64 dev; do
	status="$(curl -q -sS --proto =https --retry 3 --max-time 60 -o /dev/null -w '%{http_code}' \
		"https://registry.npmjs.org/@convesoft%2f$name")" || { echo "Cannot read @convesoft/$name on npm." >&2; exit 1; }
	case "$status" in
		200) ;;
		404) missing+=("@convesoft/$name") ;;
		*) echo "Cannot read @convesoft/$name on npm: it answered with $status." >&2; exit 1 ;;
	esac
done
if [ ${#missing[@]} -gt 0 ]; then
	echo "npm does not have ${missing[*]} yet. AGENTS.md says how to create a package, under \"The first release on npm\"." >&2
	exit 1
fi
