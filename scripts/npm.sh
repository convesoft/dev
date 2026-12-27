#!/usr/bin/env bash
# Runs npm without the settings in the environment that change what a command does, such as
# npm_config_dry_run and npm_config_tag. Those that say how to reach npm and log in to it stay.
# Usage: scripts/npm.sh ARGUMENT...
set -euo pipefail
drop=()
while IFS= read -r -d '' entry; do
	name="${entry%%=*}"
	# npm ignores the case, and reads `_` as `-`.
	setting="${name,,}"
	case "${setting//_/-}" in
		npm-config-//* | npm-config-otp | npm-config-userconfig | npm-config-globalconfig) ;;
		npm-config-cache | npm-config-ca | npm-config-cafile | npm-config-*proxy) ;;
		npm-config-*) drop+=(-u "$name") ;;
	esac
done < <(env -0)
exec env "${drop[@]}" npm "$@"
