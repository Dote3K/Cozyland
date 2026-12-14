import QtQuick
import QtMultimedia

Video {
    loops: MediaPlayer.Infinite
    muted: true
    autoPlay: true
    fillMode: VideoOutput.PreserveAspectCrop
}
