import QtQuick
import QtQuick.Effects

// A panel of blurred wallpaper. It must share its parent with the Background it blurs.
Item {
    id: frost

    property Item source
    property real blur: 0.7
    property color tint: "{{ colors.bg | hex }}"
    property real tintOpacity: 0.6
    property real radius: greeter.rounding
    property color borderColor: "transparent"
    property real borderWidth: 0

    Item {
        id: panel
        anchors.fill: parent
        visible: false
        layer.enabled: true

        ShaderEffectSource {
            id: region
            readonly property real pad: 64
            anchors.fill: parent
            anchors.margins: -pad
            sourceItem: frost.source
            sourceRect: Qt.rect(frost.x - pad, frost.y - pad, frost.width + 2 * pad, frost.height + 2 * pad)
            visible: false
        }

        MultiEffect {
            anchors.fill: region
            source: region
            blurEnabled: frost.blur > 0
            blur: frost.blur
            blurMax: 64
            autoPaddingEnabled: false
        }

        Rectangle {
            anchors.fill: parent
            color: frost.tint
            opacity: frost.tintOpacity
        }
    }

    Rectangle {
        id: mask
        anchors.fill: parent
        radius: frost.radius
        visible: false
        layer.enabled: true
    }

    MultiEffect {
        anchors.fill: parent
        source: panel
        maskEnabled: true
        maskSource: mask
    }

    Rectangle {
        anchors.fill: parent
        radius: frost.radius
        color: "transparent"
        border.color: frost.borderColor
        border.width: frost.borderWidth
    }
}
