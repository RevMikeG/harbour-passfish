import QtQuick 2.0
import Sailfish.Silica 1.0
Page {
    id: page
    property string vaultTitle
    property string share
    property string query: ""
    property bool creating: false
    function clearCreate() { creating=false }
    onStatusChanged: if(status===PageStatus.Deactivating) clearCreate()
    Connections {
        target: Qt.application
        onStateChanged: if(Qt.application.state!==Qt.ApplicationActive) page.clearCreate()
    }
    Connections {
        target: passBackend
        onChanged: if(!passBackend.vaultSelected) page.clearCreate()
        onMutationSucceeded: if(kind==="create-login") page.clearCreate()
    }
    property var filtered: passBackend.items.filter(function(i) {
        return (i.title + " " + i.type).toLowerCase().indexOf(query.toLowerCase()) >= 0
    })
    SilicaListView {
        anchors.fill: parent
        model: page.filtered
        header: Column {
            width: parent.width
            PageHeader { title: page.vaultTitle }
            Column {
                width: parent.width
                visible: page.creating && passBackend.vaultSelected
                spacing: Theme.paddingSmall
                Connections {
                    target: page
                    onCreatingChanged: if(!page.creating) {
                        newTitle.text=""; newUsername.text=""; newEmail.text="";
                        newPassword.text=""; newWebsite.text=""
                    }
                }
                SectionHeader { text: "New login" }
                TextField { id: newTitle; width: parent.width; label: "Title"; placeholderText: label; inputMethodHints: Qt.ImhNoPredictiveText }
                TextField { id: newUsername; width: parent.width; label: "Username"; placeholderText: label; inputMethodHints: Qt.ImhNoPredictiveText }
                TextField { id: newEmail; width: parent.width; label: "Email"; placeholderText: label; inputMethodHints: Qt.ImhEmailCharactersOnly | Qt.ImhNoPredictiveText }
                TextField { id: newPassword; width: parent.width; label: "Password"; placeholderText: label; echoMode: TextInput.Password; inputMethodHints: Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText }
                TextField { id: newWebsite; width: parent.width; label: "Website"; placeholderText: label; inputMethodHints: Qt.ImhUrlCharactersOnly | Qt.ImhNoPredictiveText }
                Button {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "Save login"
                    enabled: !passBackend.busy && newTitle.text.trim().length>0 && newTitle.text.length<=128 && newUsername.text.length<=256 && newEmail.text.length<=256 && newPassword.text.length<=1024 && newWebsite.text.length<=512
                    onClicked: {
                        passBackend.createLogin(newTitle.text,newUsername.text,newEmail.text,newPassword.text,newWebsite.text)
                        newPassword.text=""
                        if(passBackend.writing) page.clearCreate()
                    }
                }
                Button { anchors.horizontalCenter: parent.horizontalCenter; text: "Cancel"; onClicked: page.clearCreate() }
            }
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
            enabled: !passBackend.busy && !page.creating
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
            MenuItem { text: "New login"; enabled: !passBackend.busy && passBackend.vaultSelected && !page.creating; onClicked: page.creating=true }
            MenuItem { text: "Refresh"; enabled: !passBackend.busy; onClicked: passBackend.loadItems(page.share) }
        }
        VerticalScrollDecorator {}
    }
}
