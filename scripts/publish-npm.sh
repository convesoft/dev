#!/usr/bin/env bash
# Publishes the packages that scripts/pack-npm.sh wrote to DIRECTORY, the main one last. It is safe
# to repeat: it skips a package that npm already has, and stops if npm has it with other content.
# With --dry-run, it only shows what it would publish.
# Usage: scripts/publish-npm.sh VERSION DIRECTORY [--dry-run]
set -euo pipefail
if [ $# -lt 2 ] || [ $# -gt 3 ] || [ "${3:---dry-run}" != --dry-run ]; then
	echo "Usage: scripts/publish-npm.sh VERSION DIRECTORY [--dry-run]" >&2
	exit 2
fi
version="$1"
if ! [[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]]; then
	echo "Not a version: $version" >&2
	exit 2
fi
directory="$(realpath -- "$2")"
CDPATH='' cd -- "$(dirname -- "$0")/.."
if [ $# = 3 ]; then dry_run=true; else dry_run=false; fi
case "$version" in
	*-*) channel=next ;;
	*) channel=latest ;;
esac
# The main package names the others. If it came first, an installation could miss them.
names=(dev-linux-x64 dev-linux-arm64 dev)
answer="$(mktemp)"
trap 'rm -f -- "$answer"' EXIT
# An option outranks each file with settings of npm. A registry for the scope outranks the general one.
registry=--@convesoft:registry=https://registry.npmjs.org/

# Asks the registry about a package. Sets `found` to the integrity of $version, or to nothing if it does
# not exist, and `current` to the version that has the dist-tag $channel, or to nothing.
# This does not ask through npm, because each of its files with settings can change the answer.
ask() {
	local shown status
	# In a file, because a retry of curl replaces it. On its standard output, a retry adds to the first answer.
	status="$(curl -q -sS --proto =https --retry 3 --max-time 60 -H 'Cache-Control: no-cache' -o "$answer" -w '%{http_code}' \
		"https://registry.npmjs.org/@convesoft%2f$1")" || { echo "Cannot read @convesoft/$1 on npm." >&2; exit 1; }
	found="" current=""
	if [ "$status" = 404 ]; then return; fi
	if [ "$status" != 200 ]; then
		echo "Cannot read @convesoft/$1 on npm: it answered with $status." >&2
		exit 1
	fi
	# The last line keeps the shell from dropping empty ones.
	shown="$(node -e '
		const [version, channel, file] = process.argv.slice(1);
		const about = JSON.parse(fs.readFileSync(file, "utf8"));
		const known = about.versions[version];
		console.log(known ? known.dist.integrity?.trim() || "none" : "");
		console.log(about["dist-tags"][channel] ?? "");
		console.log("end");
	' "$version" "$channel" "$answer")"
	{ read -r found; read -r current; } <<<"$shown"
	if [ "$found" = none ]; then
		echo "npm already has @convesoft/$1@$version, but shows no checksum to compare." >&2
		exit 1
	fi
	if [ -n "$found" ] && [ "$found" != "${integrity[$1]}" ]; then
		echo "npm already has @convesoft/$1@$version with other content. Publish the tarballs of that release, or raise the version." >&2
		exit 1
	fi
}

# Prints whether version $1 is `lower` than version $2 or `not lower`, by semantic versioning.
compare() {
	node -e '
		const [a, b] = process.argv.slice(1).map((version) => {
			const parts = /^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$/.exec(version);
			if (!parts) throw new Error("Not a version: " + version);
			// A version is higher than its prereleases. A tilde sorts after each word of a prerelease.
			return [...parts.slice(1, 4), ...(parts[4] ?? "~").split(".")];
		});
		const isNumber = (word) => /^\d+$/.test(word);
		const isLower = (x, y) => {
			if (isNumber(x) && isNumber(y)) return BigInt(x) < BigInt(y);
			return isNumber(x) === isNumber(y) ? x < y : isNumber(x);
		};
		let at = 0;
		while (at < a.length && a[at] === b[at]) at++;
		const lower = at < a.length && at < b.length ? isLower(a[at], b[at]) : a.length < b.length;
		console.log(lower ? "lower" : "not lower");
	' "$1" "$2"
}

# Every package is checked before the first one is published.
declare -A integrity there tags
for name in "${names[@]}"; do
	integrity[$name]="$(node -p '"sha512-" + crypto.createHash("sha512").update(fs.readFileSync(process.argv[1])).digest("base64")' "$directory/convesoft-$name-$version.tgz")"
	ask "$name"
	there[$name]="$found"
	tags[$name]="$channel"
	# A tag never moves to a lower version.
	if [ -z "$found" ] && [ -n "$current" ]; then
		order="$(compare "$version" "$current")"
		if [ "$order" = lower ]; then tags[$name]=old; fi
	fi
done

for name in "${names[@]}"; do
	if [ -n "${there[$name]}" ]; then
		echo "npm already has @convesoft/$name@$version"
		continue
	fi
	scripts/npm.sh publish "$directory/convesoft-$name-$version.tgz" --access=public "--tag=${tags[$name]}" "--dry-run=$dry_run" "$registry"
	if [ "$dry_run" = true ]; then continue; fi
	# npm can take a while to show a new version, and the next package may need this one.
	for ((attempt = 1; ; attempt++)); do
		ask "$name"
		if [ -n "$found" ]; then break; fi
		if [ "$attempt" = 60 ]; then
			echo "npm does not show @convesoft/$name@$version yet. Run this again later." >&2
			exit 1
		fi
		sleep 5
	done
	echo "published @convesoft/$name@$version as ${tags[$name]}"
done
