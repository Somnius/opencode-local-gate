import QtQuick

// opencode's mark (packages/identity/mark.svg in the opencode repo), on a 4 x 5 grid:
// a frame one unit thick, with a dimmer block filling the lower half of its opening.
Item {
  id: mark
  property color color: "white"
  property real unit: 3
  implicitWidth: unit * 4
  implicitHeight: unit * 5

  Rectangle {
    anchors.fill: parent
    color: "transparent"
    border.color: mark.color
    border.width: mark.unit
    antialiasing: false
  }
  Rectangle {
    x: mark.unit; y: mark.unit * 2
    width: mark.unit * 2; height: mark.unit * 2
    color: mark.color
    opacity: 0.4
    antialiasing: false
  }
}
