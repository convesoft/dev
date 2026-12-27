#!/usr/bin/env bash
# Fetches the grammars that .mara/config.toml pins, which `mara` needs to read the code. It keeps them in
# its cache, so only the first run on a machine downloads anything.
set -euo pipefail
CDPATH='' cd -- "$(dirname -- "$0")/.."

for grammar in blood python; do
	# GitHub sometimes answers a download with 503.
	for wait in 5 20 60 0; do
		if mara code add "$grammar"; then break; fi
		if [ "$wait" = 0 ]; then exit 1; fi
		sleep "$wait"
	done
done
