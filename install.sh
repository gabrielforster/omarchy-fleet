#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
id=io.github.gabrielforster.fleet
dest="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/plugins/$id"
omarchy plugin validate "$PWD"
mkdir -p "$dest/i18n"
install -m644 BarWidget.qml manifest.json fleet.py sample.py "$dest/"
install -m644 i18n/*.json "$dest/i18n/"
omarchy plugin validate "$dest"
omarchy-shell shell reloadPlugins
omarchy bar put "$id" "$@"
