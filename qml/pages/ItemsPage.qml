import QtQuick 2.0
import Sailfish.Silica 1.0
Page {
    id: page
    property string vaultTitle
    property string share
    property string query: ""
    property var filtered: passBackend.items.filter(function(i) {
        return (i.title + " " + i.type).toLowerCase().indexOf(query.toLowerCase()) >= 0
    })
    SilicaListView {
        anchors.fill: parent
        model: page.filtered
        header: Column {
            width: parent.width
            PageHeader { title: page.vaultTitle }
            SearchField { width: parent.width; placeholderText: "Search items"; onTextChanged: page.query=text }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2*Theme.horizontalPageMargin
                text: passBackend.message
                visible: text.length>0
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                color: Theme.secondaryColor
            }
        }
        delegate: ListItem {
            contentHeight: Theme.itemSizeMedium
            enabled: !passBackend.busy
            Column {
                x: Theme.horizontalPageMargin
                width: parent.width-2*Theme.horizontalPageMargin
                anchors.verticalCenter: parent.verticalCenter
                Label { width: parent.width; text: modelData.title; textFormat: Text.PlainText; truncationMode: TruncationMode.Fade }
                Label { width: parent.width; text: modelData.type; textFormat: Text.PlainText; color: Theme.secondaryColor; font.pixelSize: Theme.fontSizeSmall }
            }
            onClicked: {
                var itemId=modelData.id
                passBackend.loadDetail(itemId)
                pageStack.push(Qt.resolvedUrl("DetailPage.qml"))
            }
        }
        PullDownMenu {
            MenuItem { text: "Refresh"; enabled: !passBackend.busy; onClicked: passBackend.loadItems(page.share) }
        }
        VerticalScrollDecorator {}
    }
}
