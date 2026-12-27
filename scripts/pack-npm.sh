#!/usr/bin/env bash
# Packs the six npm packages into DIRECTORY/npm. DIRECTORY/linux-x64 and DIRECTORY/linux-arm64
# each hold what scripts/build.sh writes, with its file VERSION. The version is what the programs for this
# machine print. A VERSION that differs from it is an error.
# Usage: scripts/pack-npm.sh DIRECTORY [VERSION]
set -euo pipefail
directory="$(realpath -- "$1")"
wanted="${2:-}"
CDPATH='' cd -- "$(dirname -- "$0")/.."

new="$(mktemp -d "$directory/.npm.XXXXXXXX")"
trap 'rm -rf "$new"' EXIT
mkdir "$new/dev" "$new/dev-npm" "$new/npm"

# An artifact of a workflow does not keep modes, so each file gets its mode here.
install -m 644 README.md "$new/dev"
install -m 644 npm/dev-npm.md "$new/dev-npm/README.md"
for command in dev dev-npm; do
	mkdir "$new/$command-linux-x64" "$new/$command-linux-arm64"
	install -m 755 "$directory/linux-x64/$command" "$new/$command-linux-x64.program"
	install -m 755 "$directory/linux-arm64/$command" "$new/$command-linux-arm64.program"
	install -m 644 "$directory/linux-x64/THIRD-PARTY-NOTICES.txt" "$new/$command-linux-x64"
	install -m 644 "$directory/linux-arm64/THIRD-PARTY-NOTICES.txt" "$new/$command-linux-arm64"
done

case "$(uname -m)" in
	x86_64) own=x64 ;;
	aarch64) own=arm64 ;;
	*) echo "This machine runs none of the programs, so their version is unknown." >&2; exit 1 ;;
esac
printed="$("$new/dev-linux-$own.program" --version)"
version="${printed#dev }"
if ! [[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]]; then
	echo "Not a version: $printed" >&2
	exit 1
fi
if [ "${wanted:-$version}" != "$version" ]; then
	echo "The program has the version $version, not $wanted." >&2
	exit 1
fi
printed="$("$new/dev-npm-linux-$own.program" --version)"
if [ "$printed" != "dev-npm $version" ]; then
	echo "The program dev-npm has the version ${printed#dev-npm }, but dev has $version." >&2
	exit 1
fi

# programs CPU FOLDER MACHINE puts both programs into their packages. MACHINE is the processor in the
# header of a 64-bit ELF file, as two bytes. This machine cannot run those for another one. So VERSION
# holds what each printed where it was built, and the checksum of the program that printed it.
programs() {
	local command header package expected=""
	for command in dev dev-npm; do
		header="$(od -An -v -tx1 -N20 "$new/$command-linux-$1.program" | tr -d ' \n')"
		if [ "${header:0:12} ${header:36}" != "7f454c460201 $3" ]; then
			echo "$directory/$2/$command is not a program for $1." >&2
			exit 1
		fi
		expected+="$command $version"$'\n'"$(sha256sum <"$new/$command-linux-$1.program")"$'\n'
	done
	if [ "$(<"$directory/$2/VERSION")"$'\n' != "$expected" ]; then
		echo "$directory/$2/VERSION does not say that the programs beside it have the version $version. Build them again with scripts/build.sh." >&2
		exit 1
	fi
	for command in dev dev-npm; do
		package="$new/$command-linux-$1"
		# The launcher finds a program only below its own version.
		mkdir "$package/$version"
		mv "$package.program" "$package/$version/$command"
	done
}
programs x64 linux-x64 3e00
programs arm64 linux-arm64 b700

# launcher COMMAND OTHERWISE writes the launcher of COMMAND. OTHERWISE ends its advice for a missing program.
launcher() {
	sed "s/@VERSION@/$version/g; s/@COMMAND@/$1/g; s|@OTHERWISE@|$2|" npm/dev.sh >"$new/$1/$1.sh"
	chmod 755 "$new/$1/$1.sh"
}
launcher dev ", or download dev from https://github.com/convesoft/dev/releases"
launcher dev-npm ""
# `dev --help` names this folder only if VERSION holds what the program prints.
cp -R docs "$new/dev/docs"
chmod -R u+w "$new/dev/docs"
echo "dev $version" >"$new/dev/docs/VERSION"
chmod -R u=rwX,go=rX "$new/dev/docs"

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
# packages COMMAND DESCRIPTION writes the manifests of the three packages of COMMAND.
packages() {
	local cpu
	for cpu in x64 arm64; do
		manifest "$1-linux-$cpu" "@convesoft/$1-linux-$cpu" "The program of @convesoft/$1 for Linux on $cpu. Install @convesoft/$1 instead." \
			"\"os\": [\"linux\"], \"cpu\": [\"$cpu\"]"
	done
	# Windows has no /bin/sh for the launcher, so npm refuses there. Elsewhere the launcher explains.
	manifest "$1" "@convesoft/$1" "$2" \
		"\"bin\": { \"$1\": \"$1.sh\" }, \"os\": [\"!win32\"],
  \"optionalDependencies\": { \"@convesoft/$1-linux-x64\": \"$version\", \"@convesoft/$1-linux-arm64\": \"$version\" }"
}
packages dev "One command to set up, build, test, check and release any repository"
packages dev-npm "Publishes finished npm tarballs in the order of their dependencies"

names=(dev-linux-x64 dev-linux-arm64 dev dev-npm-linux-x64 dev-npm-linux-arm64 dev-npm)
# Bash can replace an `&` in "${names[@]/#/$new/}", so this does not use it.
folders=()
for name in "${names[@]}"; do
	folders+=("$new/$name")
done

scripts/npm.sh pack --dry-run=false --ignore-scripts --loglevel=error --pack-destination "$new/npm" "${folders[@]}"
for name in "${names[@]}"; do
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
