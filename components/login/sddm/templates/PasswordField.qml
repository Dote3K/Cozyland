import QtQuick

Rectangle {
    id: field

    property real fill: 0.7

    implicitWidth: greeter.em * 13
    implicitHeight: greeter.em * 2.1
    radius: greeter.rounding
    color: Qt.alpha("{{ colors.surface | hex }}", fill)
    border.width: greeter.border
    border.color: input.activeFocus ? "{{ colors.border_active_first | hex }}" : "{{ colors.border_inactive | hex }}"

    Behavior on border.color { ColorAnimation { duration: 150 } }

    TextInput {
        id: input
        anchors.fill: parent
        anchors.leftMargin: greeter.em * 0.8
        anchors.rightMargin: greeter.em * 2
        verticalAlignment: TextInput.AlignVCenter
        echoMode: TextInput.Password
        passwordCharacter: "•"
        passwordMaskDelay: 0
        color: "{{ colors.fg | hex }}"
        selectionColor: "{{ colors.selection | hex }}"
        font.family: "{{ font.ui }}"
        font.pixelSize: greeter.em * 0.9
        clip: true
        focus: true
        enabled: !greeter.busy
        Component.onCompleted: forceActiveFocus()
        onAccepted: greeter.login(text)

        Text {
            anchors.fill: parent
            verticalAlignment: Text.AlignVCenter
            visible: input.text === ""
            text: textConstants.password
            color: "{{ (colors.fg_muted if gtk.scheme == "light" else colors.fg_subtle) | hex }}"
            font: input.font
        }
    }

    Text {
        anchors.right: parent.right
        anchors.rightMargin: greeter.em * 0.7
        anchors.verticalCenter: parent.verticalCenter
        visible: keyboard.capsLock
        text: "{{ icons.caps_lock }}"
        color: "{{ colors.warning | hex }}"
        font.family: "{{ font.mono }}"
        font.pixelSize: greeter.em
    }

    transform: Translate { id: shift }

    SequentialAnimation {
        id: shake
        readonly property real d: greeter.em * 0.5
        NumberAnimation { target: shift; property: "x"; to: -shake.d; duration: 50 }
        NumberAnimation { target: shift; property: "x"; to: shake.d; duration: 80 }
        NumberAnimation { target: shift; property: "x"; to: -shake.d / 2; duration: 80 }
        NumberAnimation { target: shift; property: "x"; to: 0; duration: 50 }
    }

    Connections {
        target: greeter
        function onFailed() {
            input.clear()
            input.forceActiveFocus()
            shake.start()
        }
    }
}
