import QtQuick 2.0
import Sailfish.Silica 1.0
Page {
    id: page
    property bool editing: false
    RemorsePopup { id: trashConfirmation }
    function clearEdit() {
        editing=false; editTitle.text=""; editUsername.text=""; editEmail.text=""
    }
    onStatusChanged: if (status === PageStatus.Deactivating) { clearEdit(); passBackend.clearDetail() }
    Connections {
        target: Qt.application
        onStateChanged: if(Qt.application.state!==Qt.ApplicationActive) page.clearEdit()
    }
    Connections {
        target: passBackend
        onChanged: if(!passBackend.detail.isLogin && page.editing) page.clearEdit()
        onMutationSucceeded: if((kind==="edit-login" || kind==="trash-login") && page.status===PageStatus.Active) pageStack.pop()
    }
    SilicaFlickable {
        anchors.fill: parent
        contentHeight: content.height + Theme.paddingLarge
        PullDownMenu {
            MenuItem {
                text: "Move to trash"
                enabled: passBackend.detail.isLogin===true && !passBackend.busy && !page.editing
                onClicked: trashConfirmation.execute("Moving login to trash", function() {
                    if(page.status===PageStatus.Active && Qt.application.state===Qt.ApplicationActive &&
                       passBackend.detail.isLogin===true && !passBackend.busy) passBackend.trashLogin()
                })
            }
            MenuItem {
                text: "Edit login"
                enabled: passBackend.detail.isLogin===true && !passBackend.busy && !page.editing
                onClicked: {
                    passBackend.hidePassword()
                    passBackend.hideTotp()
                    editTitle.text=passBackend.detail.title || ""
                    editUsername.text=passBackend.detail.username || ""
                    editEmail.text=passBackend.detail.email || ""
                    page.editing=true
                }
            }
        }
        Column {
            id: content
            width: parent.width
            spacing: Theme.paddingMedium
            PageHeader { title: passBackend.detail.isAlias ? "Email alias" : (passBackend.detail.isNote ? "Secure note" : (passBackend.detail.isLogin ? "Login details" : "Item details")) }
            Column {
                width: parent.width
                visible: page.editing
                TextField { id: editTitle; width: parent.width; label: "Title"; inputMethodHints: Qt.ImhNoPredictiveText }
                TextField { id: editUsername; width: parent.width; label: "Username"; inputMethodHints: Qt.ImhNoPredictiveText }
                TextField { id: editEmail; width: parent.width; label: "Email"; inputMethodHints: Qt.ImhEmailCharactersOnly | Qt.ImhNoPredictiveText }
                Label {
                    x: Theme.horizontalPageMargin
                    width: parent.width-2*Theme.horizontalPageMargin
                    text: "Only these fields can be edited. Their new values are passed as CLI arguments and may be visible to other processes. Do not enter secrets here."
                    wrapMode: Text.Wrap
                    color: Theme.secondaryColor
                }
                Button {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "Save changes"
                    enabled: !passBackend.busy && editTitle.text.trim().length>0 && editTitle.text.length<=128 && editUsername.text.length<=256 && editEmail.text.length<=256
                    onClicked: {
                        passBackend.editLogin(editTitle.text,editUsername.text,editEmail.text)
                        if(passBackend.writing) page.clearEdit()
                    }
                }
                Button { anchors.horizontalCenter: parent.horizontalCenter; text: "Cancel"; onClicked: page.clearEdit() }
            }
            Repeater {
                model: [
                    {title:"Title", value:passBackend.detail.title || ""},
                    {title:"Username", value:passBackend.detail.username || ""},
                    {title:"Email", value:passBackend.detail.email || ""},
                    {title:"Alias address", value:passBackend.detail.aliasEmail || ""},
                    {title:"Website", value:passBackend.detail.urls || ""}
                ]
                delegate: Column {
                    x: Theme.horizontalPageMargin
                    width: content.width-2*Theme.horizontalPageMargin
                    visible: !page.editing && modelData.value.length > 0
                    Label { text: modelData.title; color: Theme.secondaryHighlightColor; font.pixelSize: Theme.fontSizeSmall }
                    Label { width: parent.width; text: modelData.value; textFormat: Text.PlainText; wrapMode: Text.WrapAnywhere }
                }
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: passBackend.detail.isAlias===true && !!passBackend.detail.aliasEmail
                enabled: !passBackend.busy
                text: "Copy alias"
                onClicked: passBackend.copyField("alias")
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: passBackend.detail.isAlias===true && !!passBackend.detail.aliasEmail
                enabled: !passBackend.busy
                text: "Use in new login"
                onClicked: if(passBackend.useAliasForLogin()) pageStack.pop()
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: passBackend.detail.isAlias===true
                enabled: !passBackend.busy
                text: "Open SimpleLogin"
                onClicked: passBackend.openSimpleLogin()
            }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width-2*Theme.horizontalPageMargin
                visible: passBackend.detail.isAlias===true && !passBackend.detail.aliasEmail
                text: "Alias address unavailable. Check the official Proton client."
                wrapMode: Text.Wrap
                color: Theme.secondaryColor
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: !page.editing && !!passBackend.detail.username
                enabled: !passBackend.busy
                text: "Copy username"
                onClicked: passBackend.copyField("username")
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: !page.editing && !!passBackend.detail.email
                enabled: !passBackend.busy
                text: "Copy email"
                onClicked: passBackend.copyField("email")
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: !page.editing && passBackend.detail.isLogin === true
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
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: !page.editing && passBackend.password.length>0
                enabled: !passBackend.busy
                text: "Copy password"
                onClicked: passBackend.copyField("password")
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: !page.editing && passBackend.detail.hasTotp===true
                enabled: !passBackend.busy || passBackend.totpVisible
                text: passBackend.totpVisible ? "Hide authentication code" : "Show authentication code"
                onClicked: passBackend.totpVisible ? passBackend.hideTotp() : passBackend.revealTotp()
            }
            Label {
                width: parent.width
                visible: passBackend.totpVisible && !page.editing
                horizontalAlignment: Text.AlignHCenter
                font.pixelSize: Theme.fontSizeExtraLarge
                text: passBackend.totp || "…"
                textFormat: Text.PlainText
            }
            Label {
                width: parent.width
                visible: passBackend.totpVisible && passBackend.totpRemaining>0 && !page.editing
                horizontalAlignment: Text.AlignHCenter
                text: "Changes in " + passBackend.totpRemaining + " seconds"
                color: Theme.secondaryColor
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: passBackend.totpVisible && passBackend.totpRemaining>0 && !page.editing
                enabled: !passBackend.busy
                text: "Copy authentication code"
                onClicked: passBackend.copyField("totp")
            }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: passBackend.detail.isNote===true
                enabled: !passBackend.busy
                text: passBackend.noteVisible ? "Hide note" : "Reveal note for 30 seconds"
                onClicked: passBackend.noteVisible ? passBackend.hideNote() : passBackend.revealNote()
            }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width-2*Theme.horizontalPageMargin
                visible: passBackend.noteVisible
                text: passBackend.note
                textFormat: Text.PlainText
                wrapMode: Text.WrapAnywhere
            }
            Label {
                x: Theme.horizontalPageMargin
                width: parent.width-2*Theme.horizontalPageMargin
                text: passBackend.message || (passBackend.detail.title && !passBackend.detail.isLogin && !passBackend.detail.isNote && !passBackend.detail.isAlias ? "This item type is not supported in this preview." : "")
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
