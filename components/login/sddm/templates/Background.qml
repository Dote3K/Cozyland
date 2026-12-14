import QtQuick
import QtQuick.Effects

Item {
    id: background

    property real blur: 0
    property real dim: 0

    readonly property string kind: config.kind || ""
    readonly property url source: config.background ? Qt.resolvedUrl(config.background) : ""
    readonly property url still: config.still ? Qt.resolvedUrl(config.still) : source

    Item {
        id: picture
        anchors.fill: parent
        visible: background.blur === 0

        Image {
            anchors.fill: parent
            source: background.kind === "" ? "" : background.still
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
        }

        AnimatedImage {
            anchors.fill: parent
            source: background.kind === "animated" ? background.source : ""
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
            playing: true
        }

        // QtMultimedia is optional: when it is missing the loader fails and the still frame stays.
        Loader {
            id: video
            anchors.fill: parent
            Component.onCompleted: if (background.kind === "video") setSource("Video.qml", { "source": background.source })
        }
    }

    MultiEffect {
        // Past the screen edge, so the blur does not fade the borders.
        anchors.fill: parent
        anchors.margins: -64
        source: picture
        visible: background.blur > 0
        blurEnabled: true
        blur: background.blur
        blurMax: 64
        autoPaddingEnabled: false
    }

    Rectangle {
        anchors.fill: parent
        color: "{{ colors.bg_alt | hex }}"
        opacity: background.dim
    }
}
