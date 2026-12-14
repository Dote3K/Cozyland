import QtQuick

// Shows the remembered user; with several accounts a click steps to the next one, with none it asks for a name.
Item {
    id: name

    property int align: Text.AlignHCenter
    property real size: 1.1

    implicitWidth: greeter.user ? shown.implicitWidth : greeter.em * 10
    implicitHeight: shown.implicitHeight

    Text {
        id: shown
        anchors.fill: parent
        horizontalAlignment: name.align
        visible: greeter.user !== null
        text: greeter.user ? (greeter.user.realName || greeter.user.name) : ""
        color: area.containsMouse ? "{{ colors.primary | hex }}" : "{{ colors.fg | hex }}"
        font.family: "{{ font.ui }}"
        font.pixelSize: greeter.em * name.size
        font.weight: Font.DemiBold
    }

    MouseArea {
        id: area
        anchors.fill: parent
        enabled: greeter.user !== null
        hoverEnabled: greeter.userCount > 1
        cursorShape: greeter.userCount > 1 ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: greeter.nextUser()
    }

    TextInput {
        anchors.fill: parent
        visible: greeter.user === null
        horizontalAlignment: name.align
        color: "{{ colors.fg | hex }}"
        font: shown.font
        onTextChanged: greeter.typedUser = text

        Text {
            anchors.fill: parent
            horizontalAlignment: name.align
            visible: parent.text === ""
            text: textConstants.userName
            color: "{{ colors.fg_subtle | hex }}"
            font: shown.font
        }
    }
}
