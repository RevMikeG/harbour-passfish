import QtQuick 2.0
import Sailfish.Silica 1.0

Page {
    SilicaFlickable {
        anchors.fill: parent
        contentHeight: aboutColumn.height + Theme.paddingLarge
        Column {
            id: aboutColumn
            width: parent.width
            spacing: Theme.paddingMedium
            PageHeader { title: "About Passfish" }
            Image {
                anchors.horizontalCenter: parent.horizontalCenter
                width: Theme.iconSizeLarge
                height: width
                source: "file:///usr/share/icons/hicolor/172x172/apps/harbour-passfish.png"
                fillMode: Image.PreserveAspectFit
            }
            Label {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: passBackend.appVersion
                color: Theme.secondaryHighlightColor
            }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width-2*Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                text: "An unofficial native Sailfish OS client for Proton Pass, using the official Proton Pass CLI. Not affiliated with Proton."
            }
            DetailItem { label: "Licence"; value: "GPL-3.0-or-later" }
            DetailItem { label: "Supported CLI"; value: "2.8.2 (aarch64)" }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Proton CLI documentation"
                onClicked: Qt.openUrlExternally("https://protonpass.github.io/pass-cli/")
            }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width-2*Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                color: Theme.secondaryColor
                text: "Passfish has not undergone an independent security audit. Keep access to an official Proton client and your account recovery information."
            }
        }
        VerticalScrollDecorator {}
    }
}
