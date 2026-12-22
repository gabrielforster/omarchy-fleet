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
            if (pollTimer.interval !== (root.popupOpen ? 8000 : 60000)) {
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
echo "Open and closed intervals verified, no extra fetch on toggle"

# Stand in for a second display. Its open popup must keep the fast interval
# even after the local popup closes. Use non-default settings for this case.
sed '$d' BarWidget.qml > "$work/BarWidget.qml"
cat >> "$work/BarWidget.qml" <<'QML'
    QtObject { id: other; property bool popupOpen: false }
    Component.onCompleted: {
        root.settings = { intervalSeconds: 12, closedIntervalSeconds: 90 }
    }
    Process {
        id: verified
        command: ["touch", Qt.resolvedUrl("shared").toString().slice(7)]
    }
    Timer {
        interval: 200
        running: true
        repeat: true
        property int step: 0
        onTriggered: {
            if (pollTimer.interval !== [90000,12000,12000,12000,90000][step]) {
                stop()
                return
            }
            if (step === 0) other.popupOpen = true
            if (step === 1) root.popupOpen = true
            if (step === 2) root.popupOpen = false
            if (step === 3) other.popupOpen = false
            if (++step === 5) { stop(); verified.running = true }
        }
    }
}
QML
sed -i 's/: \[root\]$/: [root, other]/' "$work/BarWidget.qml"
omarchy agent look plugin "$work" --out "$work/preview.png"
test -f "$work/shared"
test "$(wc -l < "$work/calls")" -eq 2
echo "Both monitors share configured open and closed intervals"
