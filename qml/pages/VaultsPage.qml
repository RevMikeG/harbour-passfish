import QtQuick 2.0
import Sailfish.Silica 1.0
Page {
    id: page
    SilicaListView {
        anchors.fill: parent
        model: passBackend.vaults
        header: Column {
            width: parent.width
            PageHeader { title: "Vaults" }
            Label {
                width: parent.width - 2 * Theme.horizontalPageMargin
                x: Theme.horizontalPageMargin
                text: passBackend.message || (passBackend.busy ? "Loading…" : "")
                visible: text.length > 0
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                color: Theme.secondaryColor
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Refresh"
                enabled: !passBackend.busy
                onClicked: passBackend.loadVaults()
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
            MenuItem { text: "Lock session"; enabled: !passBackend.busy; onClicked: passBackend.lockSession() }
            MenuItem { text: "Refresh"; enabled: !passBackend.busy; onClicked: passBackend.loadVaults() }
        }
        VerticalScrollDecorator {}
    }
}
