import QtQuick
import SddmComponents 2.0

Rectangle {
    id: greeter
    width: 1920
    height: 1080
    color: "{{ colors.bg | hex }}"

    // Every style measures in em, so the screen keeps its proportions from 1080p to 4K.
    readonly property real scale: Math.min(width / 1920, height / 1080)
    readonly property real em: {{ font.size }} * 1.6 * scale
    readonly property real rounding: {{ deco.rounding }} * scale
    readonly property real border: Math.max(1, Math.round({{ deco.border_size }} * scale))

    property int userIndex: Math.max(0, userModel.lastIndex)
    property int sessionIndex: Math.max(0, sessionModel.lastIndex)
    property string typedUser: ""
    readonly property int userCount: users.count
    readonly property int sessionCount: sessions.count
    readonly property var user: users.count > 0 ? users.objectAt(Math.min(userIndex, users.count - 1)) : null
    readonly property string userName: user ? user.name : typedUser
    readonly property var session: sessions.count > 0 ? sessions.objectAt(Math.min(sessionIndex, sessions.count - 1)) : null
    property string message: ""
    property bool busy: false
    signal failed()

    function login(password) {
        if (busy || userName === "")
            return
        busy = true
        message = ""
        sddm.login(userName, password, sessionIndex)
    }

    function nextUser() {
        if (users.count > 1)
            userIndex = (userIndex + 1) % users.count
    }

    function nextSession() {
        if (sessions.count > 1)
            sessionIndex = (sessionIndex + 1) % sessions.count
    }

    // The greeter's own translations of "Password", "Login failed" and the rest.
    TextConstants {
        id: textConstants
    }

    Instantiator {
        id: users
        model: userModel
        delegate: QtObject {
            property string name: model.name
            property string realName: model.realName || ""
            property string icon: model.icon || ""
        }
    }

    Instantiator {
        id: sessions
        model: sessionModel
        delegate: QtObject {
            property string name: model.name
        }
    }

    Connections {
        target: sddm
        function onLoginFailed() {
            greeter.busy = false
            greeter.message = textConstants.loginFailed
            greeter.failed()
        }
    }

    Layout {
        anchors.fill: parent
    }
}
