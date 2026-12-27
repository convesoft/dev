#!/bin/sh
# Checks and lints the Blood code, then lints the workflows and the shell scripts. Advice counts as
# a failure too.
set -eu
CDPATH='' cd -- "$(dirname -- "$0")/.."
PATH="$HOME/.blood/bin:$PATH"
blood pkg fetch
blood check
findings=$(blood lint 2>&1) || { echo "$findings"; exit 1; }
echo "$findings"
case "$findings" in *"ok: 0 lint findings"*) ;; *) exit 1 ;; esac
scripts/lint-workflows.sh
