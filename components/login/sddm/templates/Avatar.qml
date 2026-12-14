import QtQuick
import QtQuick.Effects

Item {
    id: avatar

    property real size: greeter.em * 4

    width: size
    height: size

    Rectangle {
        id: frame
        anchors.fill: parent
        // Always round, like a face on a login screen, whatever the theme's corners.
        radius: width / 2
        color: "{{ colors.surface | hex }}"
        border.color: "{{ colors.border_inactive | hex }}"
        border.width: greeter.border

        Text {
            anchors.centerIn: parent
            visible: photo.status !== Image.Ready
            text: "{{ icons.account }}"
            color: "{{ colors.fg_muted | hex }}"
            font.family: "{{ font.mono }}"
            font.pixelSize: avatar.size * 0.5
        }
    }

    Image {
        id: photo
        anchors.fill: parent
        anchors.margins: greeter.border
        source: greeter.user ? greeter.user.icon : ""
        fillMode: Image.PreserveAspectCrop
        sourceSize: Qt.size(width * 2, height * 2)
        visible: false
        asynchronous: true
    }

    Rectangle {
        id: mask
        anchors.fill: photo
        radius: Math.max(0, frame.radius - greeter.border)
        visible: false
        layer.enabled: true
    }

    MultiEffect {
        anchors.fill: photo
        source: photo
        visible: photo.status === Image.Ready
        maskEnabled: true
        maskSource: mask
    }
}
