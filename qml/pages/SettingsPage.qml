import QtQuick 2.0
import Sailfish.Silica 1.0

Page {
    id: page
    function leaveFor(action) {
        pageStack.pop()
        action()
    }
    RemorsePopup { id: forgetConfirmation }
    SilicaFlickable {
        anchors.fill: parent
        contentHeight: settingsColumn.height + Theme.paddingLarge
        PullDownMenu {
            MenuItem {
                text: "Remove previous backup"
                visible: !passBackend.nativeSaved
                enabled: !passBackend.busy
                onClicked: forgetConfirmation.execute("Removing backup", function() {
                    page.leaveFor(function() { passBackend.forgetSession() })
                })
            }
        }
        Column {
            id: settingsColumn
            width: parent.width
            spacing: Theme.paddingMedium
            PageHeader { title: "Settings" }
            SectionHeader { text: "Proton Pass CLI" }
            DetailItem {
                label: "Installation"
                value: !passBackend.statusKnown ? "Checking…" : (passBackend.cliAvailable ? "Verified 2.8.2" : "Missing or unverified")
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Install verified CLI"
                visible: passBackend.statusKnown && !passBackend.cliAvailable
                enabled: !passBackend.busy
                onClicked: page.leaveFor(function() { passBackend.installCli() })
            }
            SectionHeader { text: "Session" }
            DetailItem {
                label: "Remember session across reboots"
                value: passBackend.statusKnown ? (passBackend.nativeSaved ? "Enabled" : "Disabled") : "Checking…"
            }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2*Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                color: Theme.secondaryColor
                text: passBackend.nativeSaved
                      ? "Your Proton session key is protected by a separate Sailfish storage passphrase. Your Proton session lock is still required."
                      : "Keep the Proton session encrypted on this device using a separate Sailfish storage passphrase."
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Remember session"
                visible: !passBackend.nativeSaved
                enabled: !passBackend.busy && passBackend.statusKnown && passBackend.sessionUnlocked
                onClicked: page.leaveFor(function() { passBackend.rememberSession() })
            }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2*Theme.horizontalPageMargin
                visible: !passBackend.nativeSaved && !passBackend.sessionUnlocked
                text: "Unlock Passfish before enabling this setting."
                wrapMode: Text.Wrap
                color: Theme.secondaryColor
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Forget saved session"
                visible: passBackend.nativeSaved
                enabled: !passBackend.busy
                onClicked: forgetConfirmation.execute("Removing backup", function() {
                    page.leaveFor(function() { passBackend.forgetSession() })
                })
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Set session lock"
                enabled: !passBackend.busy && passBackend.hasSession
                onClicked: page.leaveFor(function() { passBackend.createLock() })
            }
            SectionHeader { text: "Quick access" }
            DetailItem {
                label: "Six-digit PIN"
                value: passBackend.quickConfigured ? (passBackend.quickAvailable ? "Available" : "Full session unlock required") : "Not configured"
            }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2*Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                color: Theme.secondaryColor
                font.pixelSize: Theme.fontSizeSmall
                text: "Quick access lasts eight hours after a full session unlock. After a backend restart, set it up again."
            }
            TextField {
                id: quickCode
                width: parent.width
                visible: !passBackend.quickConfigured && passBackend.sessionUnlocked
                label: "Existing session lock code"
                echoMode: TextInput.Password
                inputMethodHints: Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
            }
            TextField {
                id: quickPin
                width: parent.width
                visible: !passBackend.quickConfigured && passBackend.sessionUnlocked
                label: "Six-digit PIN"
                echoMode: TextInput.Password
                inputMethodHints: Qt.ImhDigitsOnly | Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                maximumLength: 6
            }
            TextField {
                id: quickConfirm
                width: parent.width
                visible: !passBackend.quickConfigured && passBackend.sessionUnlocked
                label: "Repeat PIN"
                echoMode: TextInput.Password
                inputMethodHints: Qt.ImhDigitsOnly | Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                maximumLength: 6
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: !passBackend.quickConfigured && passBackend.sessionUnlocked
                enabled: !passBackend.busy && quickCode.text.length > 0 && quickPin.text.length === 6 && quickPin.text === quickConfirm.text
                text: "Enable quick access"
                onClicked: {
                    passBackend.configureQuick(quickPin.text, quickCode.text)
                    quickCode.text = ""; quickPin.text = ""; quickConfirm.text = ""
                }
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: passBackend.quickConfigured
                enabled: !passBackend.busy
                text: "Disable quick access"
                onClicked: passBackend.disableQuick()
            }
            Connections {
                target: Qt.application
                onStateChanged: if (Qt.application.state !== Qt.ApplicationActive) {
                    quickCode.text = ""; quickPin.text = ""; quickConfirm.text = ""
                }
            }
            SectionHeader { text: "Keyboard" }
            DetailItem {
                label: "Passfish keyboard access"
                value: passBackend.keyboardEnabled ? "Enabled" : "Disabled"
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: passBackend.keyboardEnabled ? "Disable keyboard access" : "Enable keyboard access"
                enabled: !passBackend.busy && (passBackend.keyboardEnabled || passBackend.sessionUnlocked)
                onClicked: {
                    if (passBackend.keyboardEnabled)
                        page.leaveFor(function() { passBackend.disableKeyboard() })
                    else
                        page.leaveFor(function() { passBackend.enableKeyboard() })
                }
            }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2*Theme.horizontalPageMargin
                text: "Keyboard access must be enabled again after the backend restarts."
                wrapMode: Text.Wrap
                color: Theme.secondaryColor
            }
            SectionHeader { text: "Application" }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "About Passfish"
                onClicked: pageStack.push(Qt.resolvedUrl("AboutPage.qml"))
            }
        }
        VerticalScrollDecorator {}
    }
    Component.onCompleted: passBackend.checkSession()
}
