import QtQuick

Text {
    property int align: Text.AlignHCenter

    horizontalAlignment: align
    text: greeter.message
    opacity: greeter.message === "" ? 0 : 1
    color: "{{ colors.error | hex }}"
    font.family: "{{ font.ui }}"
    font.pixelSize: greeter.em * 0.8

    Behavior on opacity { NumberAnimation { duration: 150 } }
}
