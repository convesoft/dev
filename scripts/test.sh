#!/bin/sh
# Runs every test and checks that Mara finds a pass for each, or runs only the named ones of those
# that use the built program. Writes the reports to `reports/`.
set -eu
CDPATH='' cd -- "$(dirname -- "$0")/.."
PATH="$HOME/.blood/bin:$PATH"
rm -rf reports
mkdir reports
blood pkg fetch
[ $# -eq 0 ] || exec python3 dev/tests/run.py "$@"
if ! blood test --json >reports/blood.json; then
	# The report is hard to read, so this shows the failure again as text.
	blood test || true
	exit 1
fi
python3 dev/tests/run.py
exec python3 scripts/check-results.py
