import QtQuick 2.0
import Sailfish.Silica 1.0
Page {
    id: page
    onStatusChanged: if (status === PageStatus.Deactivating) passBackend.clearDetail()
    SilicaFlickable {
        anchors.fill: parent
        contentHeight: content.height + Theme.paddingLarge
        Column {
            id: content
            width: parent.width
            spacing: Theme.paddingMedium
            PageHeader { title: "Login details" }
            Repeater {
                model: [
                    {title:"Title", value:passBackend.detail.title || ""},
                    {title:"Username", value:passBackend.detail.username || ""},
                    {title:"Email", value:passBackend.detail.email || ""},
                    {title:"Website", value:passBackend.detail.urls || ""}
                ]
                delegate: Column {
                    x: Theme.horizontalPageMargin
                    width: content.width-2*Theme.horizontalPageMargin
                    visible: modelData.value.length > 0
                    Label { text: modelData.title; color: Theme.secondaryHighlightColor; font.pixelSize: Theme.fontSizeSmall }
                    Label { width: parent.width; text: modelData.value; textFormat: Text.PlainText; wrapMode: Text.WrapAnywhere }
                }
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: passBackend.detail.isLogin === true
                enabled: !passBackend.busy
                text: passBackend.password.length ? "Hide password" : "Reveal for 15 seconds"
                onClicked: passBackend.password.length ? passBackend.hidePassword() : passBackend.revealPassword()
            }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width-2*Theme.horizontalPageMargin
                visible: passBackend.password.length>0
                text: passBackend.password
                textFormat: Text.PlainText
                wrapMode: Text.WrapAnywhere
            }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width-2*Theme.horizontalPageMargin
                text: passBackend.message || (passBackend.detail.title && !passBackend.detail.isLogin ? "This item type is not supported in this preview." : "")
                visible: text.length>0
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                color: Theme.secondaryColor
            }
        }
        VerticalScrollDecorator {}
    }
    Component.onDestruction: passBackend.clearDetail()
}
