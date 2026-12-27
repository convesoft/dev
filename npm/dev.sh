#!/bin/sh --
# The command `dev` or `dev-npm` of its npm package. It becomes the program in the package for this
# platform, so that nothing stands between the caller and the program. The `--` above lets its own
# path start with `-`.

# This runs in a subshell. A variable set outside it could change one that the caller exported.
program() {
	platform="$(uname -s) $(uname -m)"
	case "$platform" in
		"Linux x86_64") name=@convesoft/@COMMAND@-linux-x64 ;;
		"Linux aarch64") name=@convesoft/@COMMAND@-linux-arm64 ;;
		*)
			echo "@COMMAND@: runs only on Linux with x86-64 or ARM64, and this is $platform. Use it in a virtual machine or a container." >&2
			return
			;;
	esac
	# Package managers put a dependency below the package or beside it, so this looks where Node does.
	# scripts/pack-npm.sh writes the command and the version here, and the version into the path of the
	# program. So this passes by a package of another version.
	folder=$(readlink -f -- "$0")
	while [ -n "$folder" ]; do
		folder=${folder%/*}
		file=$folder/node_modules/$name/@VERSION@/@COMMAND@
		if [ -f "$file" ]; then
			printf '%s\n' "$file"
			return
		fi
	done
	echo "@COMMAND@: the package $name@@VERSION@ is missing. Install it with \`npm install -g --include=optional @convesoft/@COMMAND@\`@OTHERWISE@." >&2
}

set -- "$(program)" "$@"
[ -n "$1" ] || exit 127
exec "$@"
