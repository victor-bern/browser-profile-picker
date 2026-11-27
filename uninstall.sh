#!/bin/sh
set -eu

project_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$project_dir"

if ! command -v python3 >/dev/null 2>&1; then
    echo "erro: python3 não encontrado." >&2
    exit 1
fi

exec python3 -m edge_profile_picker.installer uninstall "$@"
