#!/usr/bin/env bash
# Packs the four npm packages into DIRECTORY/npm. DIRECTORY/x86_64 and DIRECTORY/arm64 each hold
# what scripts/build.sh writes, with its file VERSION. The version is what the program for this
# machine prints. A VERSION that differs from it is an error.
# Usage: scripts/pack-npm.sh DIRECTORY [VERSION]
set -euo pipefail
directory="$(realpath -- "$1")"
wanted="${2:-}"
CDPATH='' cd -- "$(dirname -- "$0")/.."

new="$(mktemp -d "$directory/.npm.XXXXXXXX")"
trap 'rm -rf "$new"' EXIT
mkdir "$new/main" "$new/x64" "$new/arm64" "$new/tool" "$new/npm"

# An artifact of a workflow does not keep modes, so each file gets its mode here.
install -m 644 README.md "$new/main"
install -m 644 npm/dev-npm.md "$new/tool/README.md"
install -m 755 "$directory/x86_64/dev" "$new/x64.dev"
install -m 755 "$directory/arm64/dev" "$new/arm64.dev"
install -m 644 "$directory/x86_64/THIRD-PARTY-NOTICES.txt" "$new/x64"
install -m 644 "$directory/arm64/THIRD-PARTY-NOTICES.txt" "$new/arm64"

case "$(uname -m)" in
	x86_64) printed="$("$new/x64.dev" --version)" ;;
	aarch64) printed="$("$new/arm64.dev" --version)" ;;
	*) echo "This machine runs neither program, so their version is unknown." >&2; exit 1 ;;
esac
version="${printed#dev }"
if ! [[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]]; then
	echo "Not a version: $printed" >&2
	exit 1
fi
if [ "${wanted:-$version}" != "$version" ]; then
	echo "The program has the version $version, not $wanted." >&2
	exit 1
fi

# program CPU FOLDER MACHINE puts the program into its package. MACHINE is the processor in the header
# of a 64-bit ELF file, as two bytes. This machine cannot run both programs. So VERSION holds what
# each printed where it was built, and the checksum of the program that printed it.
program() {
	local header
	header="$(od -An -v -tx1 -N20 "$new/$1.dev" | tr -d ' \n')"
	if [ "${header:0:12} ${header:36}" != "7f454c460201 $3" ]; then
		echo "$directory/$2/dev is not a program for $1." >&2
		exit 1
	fi
	if [ "$(<"$directory/$2/VERSION")" != "$printed"$'\n'"$(sha256sum <"$new/$1.dev")" ]; then
		echo "$directory/$2/VERSION does not say that the program beside it has the version $version. Build it again with scripts/build.sh." >&2
		exit 1
	fi
	# The launcher finds a program only below its own version.
	mkdir "$new/$1/$version"
	mv "$new/$1.dev" "$new/$1/$version/dev"
}
program x64 x86_64 3e00
program arm64 arm64 b700
sed "s/@VERSION@/$version/g" npm/dev.sh >"$new/main/dev.sh"
sed "s/@VERSION@/$version/g" npm/dev-npm.mjs >"$new/tool/dev-npm.mjs"
chmod 755 "$new/main/dev.sh" "$new/tool/dev-npm.mjs"
# `dev --help` names this folder only if VERSION holds what the program prints.
cp -R docs "$new/main/docs"
chmod -R u+w "$new/main/docs"
echo "$printed" >"$new/main/docs/VERSION"
chmod -R u=rwX,go=rX "$new/main/docs"

# manifest FOLDER NAME DESCRIPTION FIELDS
manifest() {
	install -m 644 LICENSE-APACHE LICENSE-MIT "$new/$1"
	cat >"$new/$1/package.json" <<-END
		{
		  "name": "$2",
		  "version": "$version",
		  "description": "$3",
		  "license": "MIT OR Apache-2.0",
		  "repository": { "type": "git", "url": "git+https://github.com/convesoft/dev.git" },
		  $4
		}
	END
	chmod 644 "$new/$1/package.json"
}
for cpu in x64 arm64; do
	manifest "$cpu" "@convesoft/dev-linux-$cpu" "The program of @convesoft/dev for Linux on $cpu. Install @convesoft/dev instead." \
		"\"os\": [\"linux\"], \"cpu\": [\"$cpu\"]"
done
# Windows has no /bin/sh for the launcher, so npm refuses there. Elsewhere the launcher explains.
manifest main @convesoft/dev "One command to set up, build, test, check and release any repository" \
	"\"bin\": { \"dev\": \"dev.sh\" }, \"os\": [\"!win32\"],
  \"optionalDependencies\": { \"@convesoft/dev-linux-x64\": \"$version\", \"@convesoft/dev-linux-arm64\": \"$version\" }"
# On Windows, Node cannot start npm like the program does.
manifest tool @convesoft/dev-npm "Publishes finished npm tarballs in the order of their dependencies" \
	"\"bin\": { \"dev-npm\": \"dev-npm.mjs\" }, \"os\": [\"!win32\"], \"engines\": { \"node\": \">=20\" }"

scripts/npm.sh pack --dry-run=false --ignore-scripts --loglevel=error --pack-destination "$new/npm" "$new/x64" "$new/arm64" "$new/main" "$new/tool"
for name in dev-linux-x64 dev-linux-arm64 dev dev-npm; do
	if ! [ -s "$new/npm/convesoft-$name-$version.tgz" ]; then
		echo "npm did not write convesoft-$name-$version.tgz." >&2
		exit 1
	fi
done
# npm leaves out some files without a word, such as links.
packed="$(tar --quoting-style=literal -tzf "$new/npm/convesoft-dev-$version.tgz")"
pages="$(find docs ! -type d)"
while IFS= read -r page; do
	if ! grep -Fxq -- "package/$page" <<<"$packed"; then
		echo "$page is missing from convesoft-dev-$version.tgz." >&2
		exit 1
	fi
done <<<"docs/index.mara.md"$'\n'"docs/VERSION"$'\n'"$pages"
rm -rf "$directory/npm"
mv -T "$new/npm" "$directory/npm"
