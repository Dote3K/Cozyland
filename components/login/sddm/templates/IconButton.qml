import QtQuick

Text {
    id: button

    property string label: ""
    signal clicked()

    color: area.containsMouse ? "{{ colors.primary | hex }}" : "{{ colors.fg_muted | hex }}"
    font.family: "{{ font.mono }}"
    font.pixelSize: greeter.em * 1.2

    Behavior on color { ColorAnimation { duration: 150 } }

    MouseArea {
        id: area
        anchors.fill: parent
        anchors.margins: -greeter.em * 0.4
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: button.clicked()
    }
}
