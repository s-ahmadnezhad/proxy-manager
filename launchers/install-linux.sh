#!/bin/sh
set -eu
project=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
apps=${XDG_DATA_HOME:-"$HOME/.local/share"}/applications
mkdir -p "$apps"
desktop-file-install --dir="$apps" \
    --set-key=Exec --set-value="/usr/bin/python \"$project/src/main.py\"" \
    --set-key=Icon --set-value="$project/assets/proxy-icon.png" \
    "$project/launchers/proxy-manager.desktop"
