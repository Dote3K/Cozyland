import QtQuick

// Like macOS: the clock near the top, the account and a small password field near the bottom.
Item {
    Background {
        anchors.fill: parent
        dim: 0.35
    }

    Clock {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: parent.top
        anchors.topMargin: parent.height * 0.08
        width: parent.width
        size: 4.2
    }

    Column {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: parent.height * 0.08
        spacing: greeter.em * 0.7

        Avatar {
            anchors.horizontalCenter: parent.horizontalCenter
            size: greeter.em * 4.2
        }

        UserName {
            anchors.horizontalCenter: parent.horizontalCenter
        }

        PasswordField {
            anchors.horizontalCenter: parent.horizontalCenter
            width: greeter.em * 12
            height: greeter.em * 2
            fill: 0.5
        }

        Message {
            anchors.horizontalCenter: parent.horizontalCenter
        }
    }

    SessionButton {
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        anchors.margins: greeter.em * 1.5
    }

    PowerButtons {
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: greeter.em * 1.5
    }
}
