import QtQuick

Column {
    id: clock

    property real size: 4
    property int align: Text.AlignHCenter
    property date now: new Date()

    spacing: greeter.em * 0.1

    Timer {
        interval: 1000
        running: true
        repeat: true
        onTriggered: clock.now = new Date()
    }

    Text {
        x: clock.align === Text.AlignLeft ? 0 : (clock.width - width) / 2
        text: Qt.formatDate(clock.now, "dddd, d MMMM")
        color: "{{ (colors.fg if gtk.scheme == "light" else colors.fg_muted) | hex }}"
        font.family: "{{ font.ui }}"
        font.pixelSize: greeter.em * clock.size * 0.22
    }

    Text {
        x: clock.align === Text.AlignLeft ? 0 : (clock.width - width) / 2
        text: Qt.formatTime(clock.now, "HH:mm")
        color: "{{ colors.fg | hex }}"
        font.family: "{{ font.mono }}"
        font.pixelSize: greeter.em * clock.size
        font.weight: Font.Medium
    }
}
