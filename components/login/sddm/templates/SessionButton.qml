import QtQuick

// Clicking steps to the next session; a short list never needs a menu.
Item {
    id: button

    readonly property color color: area.containsMouse ? "{{ colors.primary | hex }}" : "{{ colors.fg_muted | hex }}"

    implicitWidth: row.implicitWidth
    implicitHeight: row.implicitHeight

    Row {
        id: row
        spacing: greeter.em * 0.5

        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: "{{ icons.apps }}"
            color: button.color
            font.family: "{{ font.mono }}"
            font.pixelSize: greeter.em * 1.1
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: greeter.session ? greeter.session.name : ""
            color: button.color
            font.family: "{{ font.ui }}"
            font.pixelSize: greeter.em * 0.85
        }
    }

    MouseArea {
        id: area
        anchors.fill: parent
        anchors.margins: -greeter.em * 0.4
        hoverEnabled: true
        cursorShape: greeter.sessionCount > 1 ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: greeter.nextSession()
    }
}
