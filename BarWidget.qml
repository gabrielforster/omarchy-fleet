import QtQuick
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
    id: root
    moduleName: "io.github.gabrielforster.fleet"
    implicitWidth: button.implicitWidth
    implicitHeight: button.implicitHeight
    readonly property string gpuMode: setting("gpu", "on") === "off" ? "off" : "on"
    readonly property string diskMode: ["none","root","all"].includes(setting("disk","root")) ? setting("disk","root") : "root"
    readonly property int openInterval: boundedInterval("intervalSeconds", 8)
    readonly property int closedInterval: boundedInterval("closedIntervalSeconds", 60)
    // The first live widget polls for every monitor. A popup on any screen
    // switches the shared clock to the open interval.
    readonly property var instances: bar && typeof bar.moduleWidgets === "function"
        ? bar.moduleWidgets(moduleName) : [root]
    readonly property var collector: instances[0] || null
    readonly property bool anyOpen: instances.some(widget => widget && widget.popupOpen)
    function boundedInterval(key, fallback) {
        return Math.max(5, Math.min(3600, Number(setting(key, fallback)) || fallback))
    }
    property bool pollingPaused: false
    readonly property bool paused: collector ? collector.pollingPaused : false
    property var snapshot: ({ rows: [], warnings: [], updated: null })
    property bool popupOpen: false
    property bool expanded: false
    readonly property var rows: collector ? collector.snapshot.rows : []
    readonly property var warnings: collector ? collector.snapshot.warnings : []
    readonly property var updated: collector ? collector.snapshot.updated : null
    readonly property var monitored: rows.filter(r => r.length === 5)
    readonly property var others: rows.filter(r => r.length === 4)
    readonly property color ink: Commons.Color.popups.text
    readonly property color accent: Qt.tint(root.ink, Qt.alpha(Commons.Color.accent, 0.45))

    function close() { popupOpen = false }
    function refresh() {
        if (collector === root && !paused && !reader.running) reader.running = true
    }
    function temp(n) {
        return n == null ? "—" : Commons.I18n.formatNumber(n) + " °C"
    }
    function rate(n) {
        let i = 0
        while (n >= 1024 && i < 4) { n /= 1024; ++i }
        return Commons.I18n.formatNumber(n, i && n < 10 ? 1 : 0) + " " + ["B","KiB","MiB","GiB","TiB"][i] + "/s"
    }
    Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }
    Timer {
        id: pollTimer
        interval: (root.anyOpen ? root.openInterval : root.closedInterval) * 1000
        running: root.collector === root && !root.paused
        // Only startup and resume fetch immediately. Changing the interval
        // resets the countdown without starting a request.
        onRunningChanged: if (running) Qt.callLater(root.refresh)
        repeat: true
        onTriggered: root.refresh()
    }
    Process {
        id: reader
        command: ["python3", "-I", decodeURIComponent(Qt.resolvedUrl("fleet.py").toString().replace(/^file:\/\//, "")), "--gpu", root.gpuMode, "--disk", root.diskMode]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const result = JSON.parse(text)
                    root.snapshot = { rows: result.rows, warnings: result.warnings, updated: new Date() }
                } catch (_) {
                    root.snapshot = { rows: root.snapshot.rows, warnings: ["error"], updated: root.snapshot.updated }
                }
            }
        }
    }
    WidgetButton {
        id: button
        anchors.fill: parent
        bar: root.bar
        text: "󰒋"
        tooltipText: strings.t("tooltip")
        onPressed: root.popupOpen = !root.popupOpen
    }

    component LabelText: Text {
        textFormat: Text.PlainText
        color: root.ink
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        elide: Text.ElideRight
    }
    component Rule: Rectangle {
        width: parent.width
        height: 1
        color: root.ink
        opacity: 0.18
    }
    PopupCard {
        id: popup
        anchorItem: root
        bar: root.bar
        owner: root
        open: root.popupOpen
        contentWidth: fittedContentWidth(Style.space(570))
        contentHeight: fittedContentHeight(body.implicitHeight, Style.space(620))

        Flickable {
            anchors.fill: parent
            contentHeight: body.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            Column {
                id: body
                width: parent.width
                spacing: Style.space(12)
                Row {
                    width: parent.width
                    LabelText {
                        width: parent.width * 0.32
                        text: strings.t("title")
                        font.bold: true
                        font.pixelSize: Style.font.subtitle
                    }
                    LabelText {
                        width: parent.width * 0.48
                        opacity: 0.75
                        text: root.paused ? strings.t("paused") : root.updated ?
                            strings.t("live").arg(Commons.I18n.formatNumber(root.monitored.filter(r => r[4]).length)).arg(Commons.I18n.formatNumber(root.monitored.length)) :
                            root.warnings.length ? "" : strings.t("busy")
                    }
                    LabelText {
                        width: parent.width * 0.2
                        horizontalAlignment: Text.AlignRight
                        color: root.accent
                        text: strings.t(root.paused ? "resume" : "pause")
                        TapHandler { onTapped: { if (root.collector) root.collector.pollingPaused = !root.paused } }
                    }
                }
                Repeater {
                    model: root.warnings
                    LabelText { required property string modelData; text: strings.t(modelData); color: Commons.Color.warning }
                }
                Repeater {
                    model: root.monitored
                    Column {
                        id: host
                        required property var modelData
                        readonly property var values: modelData[4]
                        width: body.width
                        spacing: Style.space(8)
                        Rule {}
                        Row {
                            width: parent.width
                            Row {
                                width: parent.width * 0.45
                                spacing: Style.space(8)
                                LabelText {
                                    width: Math.max(0, Math.min(implicitWidth, parent.width - (badge.visible ? badge.width : 0) - parent.spacing))
                                    font.bold: true
                                    text: host.modelData[0]
                                }
                                Rectangle {
                                    id: badge
                                    visible: !!host.values
                                    width: routeText.implicitWidth + Style.space(12)
                                    height: routeText.implicitHeight + Style.space(2)
                                    radius: Style.space(4)
                                    color: Qt.alpha(root.accent, 0.15)
                                    LabelText {
                                        id: routeText
                                        anchors.centerIn: parent
                                        font.pixelSize: Math.max(10, Style.font.body - Style.space(1))
                                        text: strings.t(host.modelData[1])
                                    }
                                }
                            }
                            LabelText {
                                width: parent.width * 0.55
                                horizontalAlignment: Text.AlignRight
                                color: host.values ? root.ink : Commons.Color.warning
                                opacity: host.values ? 0.8 : 1
                                text: host.values ? "↓ " + root.rate(host.values[3]) + "   ↑ " + root.rate(host.values[4]) : strings.t("failed")
                            }
                        }
                        Grid {
                            id: gauges
                            width: parent.width
                            columnSpacing: Style.space(18)
                            rowSpacing: Style.space(7)
                            visible: !!host.values
                            readonly property var entries: host.values ? [["CPU",host.values[0]], ["RAM",host.values[1]]].concat(host.values[2]) : []
                            columns: entries.length === 3 ? 3 : 2
                            Repeater {
                                model: gauges.entries
                                Column {
                                    required property var modelData
                                    readonly property int value: modelData[1]
                                    width: (host.width - gauges.columnSpacing * (gauges.columns - 1)) / gauges.columns
                                    spacing: Style.space(5)
                                    Row {
                                        width: parent.width
                                        LabelText {
                                            width: parent.width * 0.6
                                            opacity: 0.75
                                            text: modelData[0] === "/" ? strings.t("disk") : modelData[0]
                                        }
                                        LabelText {
                                            width: parent.width * 0.4
                                            horizontalAlignment: Text.AlignRight
                                            text: Commons.I18n.formatNumber(value) + "%"
                                        }
                                    }
                                    Rectangle {
                                        width: parent.width
                                        height: Style.space(4)
                                        radius: height/2
                                        color: Qt.alpha(root.ink, 0.14)
                                        Rectangle {
                                            width: parent.width * value/100
                                            height: parent.height
                                            radius: parent.radius
                                            color: value >= 90 ? Commons.Color.urgent : root.accent
                                        }
                                    }
                                }
                            }
                        }
                        Row {
                            width: parent.width
                            visible: !!host.values
                            LabelText {
                                width: parent.width * 0.32
                                text: "CPU  " + root.temp(host.values ? host.values[5] : null)
                                color: host.values && host.values[5] >= 90 ? Commons.Color.urgent : root.ink
                            }
                            Column {
                                width: parent.width * 0.68
                                spacing: Style.space(4)
                                Repeater {
                                    model: host.values && root.gpuMode === "on" ? host.values[6] : []
                                    LabelText {
                                        required property var modelData
                                        width: parent.width
                                        horizontalAlignment: Text.AlignRight
                                        readonly property string load: modelData[1] == null ? "—" : Commons.I18n.formatNumber(modelData[1]) + "%"
                                        text: modelData[0] === "Intel" ? strings.t("awake").arg(load) :
                                            modelData[0] + " GPU  " + load + "  ·  " + root.temp(modelData[2])
                                        color: modelData[2] >= 90 ? Commons.Color.urgent : root.ink
                                    }
                                }
                            }
                        }
                    }
                }
                Rule {}
                LabelText {
                    width: parent.width
                    visible: root.others.length > 0
                    text: (root.expanded ? "▾  " : "▸  ") + strings.t("devices").arg(Commons.I18n.formatNumber(root.others.length))
                    color: root.accent
                    TapHandler { onTapped: root.expanded = !root.expanded }
                }
                Repeater {
                    model: root.expanded ? root.others : []
                    Row {
                        id: peer
                        required property var modelData
                        width: body.width
                        LabelText { width: parent.width*0.4; text: peer.modelData[0] }
                        LabelText { width: parent.width*0.36; opacity: 0.65; text: peer.modelData[1] === "lan" ? "LAN · " + peer.modelData[3] : "Tailscale" }
                        LabelText { width: parent.width*0.24; horizontalAlignment: Text.AlignRight; text: strings.t(peer.modelData[2]) }
                    }
                }
                LabelText {
                    visible: !!root.updated
                    opacity: 0.6
                    text: root.updated ? strings.t("updated").arg(root.updated.toLocaleTimeString(Qt.locale(Commons.I18n.formatLocale), "HH:mm:ss")) : ""
                }
            }
        }
    }
}
