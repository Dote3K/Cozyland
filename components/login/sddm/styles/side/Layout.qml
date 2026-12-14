import QtQuick

// A frosted column on the left holds everything, like the side lock style.
Item {
    Background {
        id: wallpaper
        anchors.fill: parent
        dim: 0.15
    }

    Frost {
        id: column
        source: wallpaper
        x: 0
        y: 0
        width: parent.width * 0.26
        height: parent.height
        radius: 0
        blur: 0.8
        tintOpacity: 0.55
    }

    Rectangle {
        anchors.left: column.right
        width: greeter.border
        height: parent.height
        color: "{{ colors.border_inactive | hex }}"
    }

    Clock {
        anchors.horizontalCenter: column.horizontalCenter
        anchors.top: parent.top
        anchors.topMargin: parent.height * 0.09
        width: column.width
        size: 3.4
    }

    Column {
        anchors.horizontalCenter: column.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: parent.height * 0.12
        width: column.width * 0.75
        spacing: greeter.em * 0.7

        Avatar {
            anchors.horizontalCenter: parent.horizontalCenter
            size: greeter.em * 3.6
        }

        UserName {
            anchors.horizontalCenter: parent.horizontalCenter
        }

        PasswordField {
            width: parent.width
            height: greeter.em * 2.1
            fill: 0.8
        }

        Message {
            width: parent.width
        }
    }

    Row {
        anchors.horizontalCenter: column.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: greeter.em * 1.5
        spacing: greeter.em * 2

        SessionButton {}
        PowerButtons {}
    }
}
