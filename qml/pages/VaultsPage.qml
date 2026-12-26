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
                visible: !passBackend.authBusy
                enabled: !passBackend.busy
                onClicked: passBackend.loadVaults()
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
                visible: passBackend.authBusy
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
            MenuItem { text: "Disable keyboard access"; enabled: !passBackend.busy; onClicked: passBackend.disableKeyboard() }
            MenuItem { text: "Enable keyboard access"; enabled: !passBackend.busy && passBackend.vaults.length>0; onClicked: passBackend.enableKeyboard() }
            MenuItem { text: "Sign out"; enabled: !passBackend.busy; onClicked: signOutConfirmation.execute("Signing out", function() { passBackend.signOut() }) }
            MenuItem { text: "Set session lock"; enabled: !passBackend.busy; onClicked: passBackend.createLock() }
            MenuItem { text: "Unlock session"; enabled: !passBackend.busy; onClicked: passBackend.unlock() }
            MenuItem { text: "Sign in"; enabled: !passBackend.busy; onClicked: passBackend.signIn() }
            MenuItem { text: "Lock session"; enabled: !passBackend.busy; onClicked: passBackend.lockSession() }
            MenuItem { text: "Refresh"; enabled: !passBackend.busy; onClicked: passBackend.loadVaults() }
        }
        VerticalScrollDecorator {}
    }
}
