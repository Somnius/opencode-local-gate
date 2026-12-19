import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "local.oc"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  readonly property string home: Quickshell.env("HOME") || ""
  property var st: null
  property bool popupOpen: false
  function close() { popupOpen = false }

  readonly property string model: st && st.model ? String(st.model) : ""
  readonly property bool loaded: model !== ""
  readonly property bool ready: loaded && st.model_state === "ready"
  readonly property bool starting: loaded && st.model_state === "starting"
  // Status could not be read; keep the last good data and say so.
  property bool statusError: false
  // Bumped by every action; a status read started before it is thrown away.
  property int generation: 0
  property int readGeneration: 0
  property bool rerun: false
  readonly property var gate: st ? st.gate : null
  readonly property bool servicesUp: !!st && (st.services || !!st.gate)
  readonly property bool busy: !!gate && (gate.in_flight || (gate.waiting && gate.waiting.length > 0))

  function refresh() {
    if (statusProc.running) { rerun = true; return }
    readGeneration = generation
    statusProc.running = true
  }
  function shq(s) { return "'" + String(s).replace(/'/g, "'\\''") + "'" }
  // Unload/Stop run in our own Process: the action row stays hidden until it exits
  // (including while its zenity confirm is open), then the status is read again.
  function act(verb) {
    if (pending) return
    generation++
    popupOpen = false   // the card holds input focus; the zenity confirm needs it
    actionProc.command = ["env", "OC_GUI=1", "oc", verb]
    actionStart.restart()   // a moment for the card's input grab to drop before zenity maps
  }
  Timer { id: actionStart; interval: 300; onTriggered: actionProc.running = true }
  readonly property bool pending: actionProc.running || actionStart.running
  function openClient(args) {
    popupOpen = false
    if (openDebounce.running) return
    openDebounce.restart()
    // folder: ~/.config/oc/workdir if it names one, else home
    if (root.bar) root.bar.run("omarchy-launch-terminal --dir=\"$(d=$(head -n1 ~/.config/oc/workdir 2>/dev/null); [ -d \"$d\" ] && echo \"$d\" || echo ~)\" oc" + args)
    refreshSoon.restart()
  }

  Process {
    id: statusProc
    command: ["timeout", "8", "oc", "status", "--json"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        if (statusProc.startGeneration === root.generation) {
          var d = null
          try { d = JSON.parse(String(text || "")) } catch (e) { d = null }
          if (d && typeof d === "object") { root.st = d; root.statusError = false }
          else root.statusError = true
        }
      }
    }
    property int startGeneration: 0
    onRunningChanged: if (running) startGeneration = root.readGeneration
    onExited: if (root.rerun) { root.rerun = false; Qt.callLater(root.refresh) }
  }

  // Slow poll for the bar icon, fast while the card is open.
  Timer {
    interval: root.popupOpen ? 2000 : 10000
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: root.refresh()
  }
  Timer { id: openDebounce; interval: 2000 }
  Timer { id: refreshSoon; interval: 1500; onTriggered: root.refresh() }
  Process {
    id: actionProc
    // runningChanged also fires when the command fails to start, where exited does not.
    onRunningChanged: if (!running) { root.generation++; root.refresh() }
  }

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    // The label is drawn below (opencode's mark plus the model name), not by the button.
    text: root.loaded ? root.model : "oc"
    labelVisible: false
    hasVisualContent: true
    fixedWidth: content.implicitWidth + Style.spaceReal(8.5) * 2
    dimmed: !root.loaded
    active: root.busy
    tooltipText: root.loaded ? strings.t("tooltip.model").arg(root.model) : strings.t("tooltip.none")
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.RightButton) root.openClient("")
      else { root.popupOpen = !root.popupOpen; root.refresh() }
    }

    Row {
      id: content
      anchors.centerIn: parent
      spacing: root.loaded ? Style.space(6) : 0
      scale: button.pressScale
      readonly property color ink: button.active && button.useActiveColor ? button.activeColor : button.foreground

      OcMark {
        anchors.verticalCenter: parent.verticalCenter
        unit: Math.max(2, Math.round(Style.bar.iconCanvas / 5))
        color: content.ink
      }
      Text {
        visible: root.loaded
        anchors.verticalCenter: parent.verticalCenter
        textFormat: Text.PlainText
        text: root.model
        color: content.ink
        font.family: button.fontFamily
        font.pixelSize: button.fontSize
        renderType: Text.NativeRendering
      }
    }
  }

  component Row2: Item {
    property string label
    property string value
    width: parent.width
    implicitHeight: lab.implicitHeight
    Text {
      id: lab
      textFormat: Text.PlainText
      text: parent.label
      color: Commons.Color.popups.text
      opacity: 0.6
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
    Text {
      anchors.right: parent.right
      width: parent.width - lab.implicitWidth - Style.space(12)
      horizontalAlignment: Text.AlignRight
      elide: Text.ElideLeft
      textFormat: Text.PlainText
      text: parent.value
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
    }
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(300))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    Column {
      id: column
      width: parent.width
      spacing: Style.space(8)

      Text {
        textFormat: Text.PlainText
        text: strings.t("title")
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.subtitle
        font.bold: true
      }

      Text {
        visible: root.statusError
        textFormat: Text.PlainText
        text: root.st ? strings.t("stale") : strings.t("unavailable")
        color: Commons.Color.popups.text
        opacity: 0.6
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
      }
      Row2 {
        label: strings.t("model")
        value: !root.loaded ? strings.t("none") : root.ready ? root.model
             : root.model + " (" + (root.starting ? strings.t("loading") : String(root.st.model_state || "")) + ")"
      }
      Row2 {
        label: strings.t("gate")
        value: !root.gate ? (root.st && root.st.gate_service ? strings.t("gate.noanswer") : strings.t("gate.down"))
             : root.gate.waiting && root.gate.waiting.length > 0 ? strings.t("gate.waiting").arg(root.gate.waiting.length)
             : root.gate.in_flight ? strings.t("gate.busy") : strings.t("gate.idle")
      }
      Row2 { label: strings.t("sessions"); value: root.st ? Commons.I18n.formatNumber(root.st.sessions) : "–" }
      Row2 {
        label: strings.t("vram")
        value: root.st && root.st.vram_total_mib
               ? Commons.I18n.formatNumber(root.st.vram_used_mib / 1024, 1) + " / " + Commons.I18n.formatNumber(root.st.vram_total_mib / 1024, 0) + " GB" : "–"
      }
      Row2 {
        label: strings.t("ram")
        value: root.st && root.st.ram_total_mib
               ? Commons.I18n.formatNumber(root.st.ram_avail_mib / 1024, 0) + " / " + Commons.I18n.formatNumber(root.st.ram_total_mib / 1024, 0) + " GB" : "–"
      }

      Item { width: 1; height: Style.space(2) }

      Row {
        spacing: Style.space(6)
        Button { iconText: "\u{F018D}"; text: strings.t("open"); onClicked: root.openClient("") }
        Button { text: strings.t("native"); onClicked: root.openClient(" --native") }
      }
      Row {
        spacing: Style.space(6)
        visible: !root.pending && (root.loaded || root.servicesUp)
        // Unload only when a model is in memory; Stop only when the services run.
        Button { visible: root.loaded; iconText: "\u{F0156}"; text: strings.t("unload"); onClicked: root.act("unload") }
        Button { visible: root.servicesUp; iconText: "\u{F04DB}"; text: strings.t("stop"); onClicked: root.act("stop") }
      }
    }
  }
}
