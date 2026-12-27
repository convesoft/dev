#!/bin/sh
# Checks the issues, the requirements and their links to code.
set -eu
cd "$(dirname "$0")/.."
zban check
mara schema validate
mara project validate
