#!/usr/bin/env bash
# Exercise the real QML timer and popup in Omarchy's preview shell.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -r manifest.json i18n "$work/"
cat > "$work/fleet.py" <<'PY'
from pathlib import Path
with Path(__file__).with_name("calls").open("a") as stream:
    stream.write("snapshot\n")
print('{"rows":[["node","local","live","",[1,2,[],3,4,50,[]]]],"warnings":[]}')
PY
# The preview captures after 1.4s. Toggle twice before the next scheduled tick.
sed '$d' BarWidget.qml > "$work/BarWidget.qml"
cat >> "$work/BarWidget.qml" <<'QML'
    Process {
        id: passed
        command: ["touch", Qt.resolvedUrl("retained").toString().slice(7)]
    }
    Timer {
        interval: 250
        repeat: true
        running: true
        property int step: 0
        onTriggered: {
            if (!root.updated || root.rows.length !== 1) {
                stop()
                return
            }
            root.popupOpen = !root.popupOpen
            if (++step === 4) { stop(); passed.running = true }
        }
    }
}
QML
omarchy agent look plugin "$work" --out "$work/preview.png"
test -f "$work/retained"
test "$(wc -l < "$work/calls")" -eq 1
echo "One background snapshot, no fetch on popup open"
