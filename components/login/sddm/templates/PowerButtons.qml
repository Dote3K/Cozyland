import QtQuick

Row {
    spacing: greeter.em * 1.2

    IconButton {
        visible: sddm.canSuspend
        text: "{{ icons.suspend }}"
        onClicked: sddm.suspend()
    }

    IconButton {
        visible: sddm.canReboot
        text: "{{ icons.reboot }}"
        onClicked: sddm.reboot()
    }

    IconButton {
        visible: sddm.canPowerOff
        text: "{{ icons.shutdown }}"
        onClicked: sddm.powerOff()
    }
}
