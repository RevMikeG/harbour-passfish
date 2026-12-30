import QtQuick 2.0
import Sailfish.Silica 1.0
Page {
    id: page
    RemorsePopup { id: signOutConfirmation }
    SilicaListView {
        anchors.fill: parent
        model: passBackend.vaults
        header: Column {
            width: parent.width
            PageHeader { title: "Vaults" }
            Label {
                width: parent.width - 2 * Theme.horizontalPageMargin
                x: Theme.horizontalPageMargin
                text: passBackend.authBusy ? passBackend.authMessage : (passBackend.message || (passBackend.busy ? "Loading…" : ""))
                visible: text.length > 0
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                color: Theme.secondaryColor
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Refresh"
                visible: !passBackend.authBusy && passBackend.sessionUnlocked && passBackend.cliAvailable
                enabled: !passBackend.busy
                onClicked: passBackend.loadVaults()
            }
            TextField {
                id: quickPinInput
                width: parent.width
                visible: passBackend.statusKnown && passBackend.quickAvailable && !passBackend.sessionUnlocked && !passBackend.authBusy
                label: "Six-digit PIN"
                echoMode: TextInput.Password
                inputMethodHints: Qt.ImhDigitsOnly | Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                maximumLength: 6
                onVisibleChanged: if (!visible) text = ""
                Connections {
                    target: Qt.application
                    onStateChanged: if (Qt.application.state !== Qt.ApplicationActive) quickPinInput.text = ""
                }
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: quickPinInput.visible
                enabled: !passBackend.busy && quickPinInput.text.length === 6
                text: "Unlock with PIN"
                onClicked: {
                    passBackend.unlockQuick(quickPinInput.text)
                    quickPinInput.text = ""
                    quickPinInput.focus = false
                }
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: passBackend.nativeSaved && !passBackend.nativeReady
                      ? "Restore saved session" : "Unlock session"
                visible: passBackend.statusKnown && passBackend.cliAvailable && !passBackend.sessionUnlocked &&
                         (passBackend.hasSession || passBackend.nativeSaved) && !passBackend.authBusy
                enabled: !passBackend.busy
                onClicked: passBackend.unlock()
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Sign in"
                visible: passBackend.statusKnown && passBackend.cliAvailable && !passBackend.hasSession &&
                         !passBackend.nativeSaved && !passBackend.authBusy
                enabled: !passBackend.busy
                onClicked: passBackend.signIn()
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Install Proton Pass CLI"
                visible: passBackend.statusKnown && !passBackend.cliAvailable && !passBackend.authBusy
                enabled: !passBackend.busy
                onClicked: passBackend.installCli()
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Open Proton sign-in"
                visible: passBackend.authCanOpen
                onClicked: passBackend.openProton()
            }
            TextField {
                id: secretInput
                width: parent.width
                visible: passBackend.authPrompt.length > 0
                label: passBackend.authPrompt
                placeholderText: passBackend.authPrompt
                echoMode: TextInput.Password
                inputMethodHints: Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                onVisibleChanged: if (!visible) text = ""
                Connections {
                    target: Qt.application
                    onStateChanged: if (Qt.application.state !== Qt.ApplicationActive) secretInput.text = ""
                }
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Continue"
                visible: passBackend.authPrompt.length > 0
                enabled: secretInput.text.length > 0
                onClicked: {
                    passBackend.submitAuth(secretInput.text)
                    secretInput.text = ""
                    secretInput.focus = false
                }
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Cancel"
                visible: passBackend.authBusy && !passBackend.nativeWaiting
                onClicked: { secretInput.text = ""; passBackend.cancelAuth() }
            }
        }
        delegate: ListItem {
            contentHeight: Theme.itemSizeMedium
            enabled: !passBackend.busy
            Label {
                anchors.verticalCenter: parent.verticalCenter
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                text: modelData.name
                textFormat: Text.PlainText
                truncationMode: TruncationMode.Fade
            }
            onClicked: {
                var share = modelData.shareId
                var title = modelData.name
                passBackend.loadItems(share)
                pageStack.push(Qt.resolvedUrl("ItemsPage.qml"), {"vaultTitle":title, "share":share})
            }
        }
        PullDownMenu {
            MenuItem { text: "Settings"; enabled: !passBackend.busy; onClicked: pageStack.push(Qt.resolvedUrl("SettingsPage.qml")) }
            MenuItem { text: "Sign out"; enabled: !passBackend.busy && passBackend.cliAvailable && (passBackend.hasSession || passBackend.nativeSaved); onClicked: signOutConfirmation.execute("Signing out", function() { passBackend.signOut() }) }
            MenuItem { text: "Sign in"; enabled: !passBackend.busy && passBackend.cliAvailable && !passBackend.nativeSaved; onClicked: passBackend.signIn() }
            MenuItem { text: "Lock session"; enabled: !passBackend.busy && passBackend.sessionUnlocked; onClicked: passBackend.lockSession() }
        }
        VerticalScrollDecorator {}
    }
}
