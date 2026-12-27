#!/usr/bin/env bash
# Builds `dev` and installs it as DIRECTORY/dev, by default in ~/.local/bin.
# Usage: scripts/install.sh [DIRECTORY]
set -euo pipefail
PATH="$HOME/.blood/bin:$PATH"
directory="$(realpath -m -- "${1:-$HOME/.local/bin}")"
CDPATH='' cd -- "$(dirname -- "$0")/.."

mkdir -p "$directory"
new="$(mktemp "$directory/.dev.XXXXXXXX")"
trap 'rm -f "$new"' EXIT
blood pkg fetch
blood build dev.main --release -o "$new"
chmod 755 "$new"
"$new" --version
# A rename replaces the file in one step, also while the old `dev` runs. A directory with that
# name is an error.
mv -fT "$new" "$directory/dev"
echo "installed $directory/dev"
