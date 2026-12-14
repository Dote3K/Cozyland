import QtQuick

// A frosted card in the middle over a softened wallpaper; the clock sits large in the corner.
Item {
    Background {
        id: wallpaper
        anchors.fill: parent
        dim: 0.2
    }

    Clock {
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        anchors.margins: greeter.em * 3
        align: Text.AlignLeft
        size: 5
    }

    Frost {
        id: card
        source: wallpaper
        anchors.centerIn: parent
        width: greeter.em * 24
        height: content.implicitHeight + greeter.em * 4
        blur: 0.9
        tintOpacity: 0.55
        borderColor: "{{ colors.border_active_first | hex }}"
        borderWidth: greeter.border
    }

    Column {
        id: content
        anchors.centerIn: card
        width: card.width - greeter.em * 4
        spacing: greeter.em * 0.8

        Avatar {
            anchors.horizontalCenter: parent.horizontalCenter
            size: greeter.em * 4.5
        }

        UserName {
            anchors.horizontalCenter: parent.horizontalCenter
            size: 1.25
        }

        PasswordField {
            width: parent.width
            height: greeter.em * 2.2
            fill: 0.8
        }

        Message {
            width: parent.width
        }

        Item {
            width: parent.width
            height: power.height

            SessionButton {
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
            }

            PowerButtons {
                id: power
                anchors.right: parent.right
            }
        }
    }
}
