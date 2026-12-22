#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
id=io.github.gabrielforster.fleet
dest="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/plugins/$id"
omarchy plugin validate "$PWD"
restart=false
if [[ -f "$dest/BarWidget.qml" ]] && ! cmp -s BarWidget.qml "$dest/BarWidget.qml"; then
  restart=true
fi
mkdir -p "$dest/i18n"
install -m644 BarWidget.qml manifest.json fleet.py sample.py "$dest/"
install -m644 i18n/*.json "$dest/i18n/"
omarchy plugin validate "$dest"
# A plugin reload alone can leave the previous QML cached.
if [[ $restart == true ]]; then
  omarchy restart shell
else
  omarchy-shell shell reloadPlugins
fi
omarchy bar put "$id" "$@"
