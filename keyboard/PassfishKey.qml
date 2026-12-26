import QtQuick 2.0
import Sailfish.Silica 1.0

Rectangle {
    id: key
    property string caption: ""
    property bool available: true
    signal tapped()
    radius: Theme.paddingSmall
    color: hit.pressed && available ? Theme.highlightBackgroundColor : Theme.rgba(Theme.primaryColor, 0.10)
    opacity: available ? 1.0 : 0.35
    Label {
        anchors.fill: parent
        anchors.margins: Theme.paddingSmall
        text: key.caption
        textFormat: Text.PlainText
        color: Theme.primaryColor
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        font.pixelSize: Theme.fontSizeSmall
        truncationMode: TruncationMode.Fade
    }
    MouseArea { id: hit; anchors.fill: parent; enabled: key.available; onClicked: key.tapped() }
}
