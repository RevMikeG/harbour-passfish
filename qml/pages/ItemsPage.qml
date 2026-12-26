import QtQuick 2.0
import Sailfish.Silica 1.0
Page {
    id: page
    property string vaultTitle
    property string share
    property string query: ""
    property bool creating: false
    property bool creatingNote: false
    property bool creatingAlias: false
    property bool aliasesOnly: false
    property bool aliasDirty: false
    property string prefillEmail: ""
    function validPrefix(value) {
        return /^[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?$/.test(value.trim().toLowerCase())
    }
    function clearCreate() {
        creating=false; creatingNote=false; creatingAlias=false; prefillEmail=""
    }
    function finishForm() {
        clearCreate()
        passBackend.clearRecentAlias()
        if(aliasDirty && passBackend.vaultSelected && !passBackend.busy) {
            aliasDirty=false
            passBackend.loadItems(share)
        }
    }
    function startLogin(address) {
        clearSearch()
        aliasesOnly=false
        creatingAlias=false
        prefillEmail=address
        creating=true
    }
    function clearSearch() {
        searchField.text=""
        searchDelay.stop()
        query=""
    }
    onStatusChanged: {
        if(status===PageStatus.Deactivating) clearCreate()
        if(status===PageStatus.Active && prefillEmail.length>0 && !creating)
            startLogin(prefillEmail)
    }
    Connections {
        target: Qt.application
        onStateChanged: if(Qt.application.state!==Qt.ApplicationActive) {
            page.clearCreate()
            page.clearSearch()
        }
    }
    Connections {
        target: passBackend
        onChanged: if(!passBackend.vaultSelected) {
            page.clearCreate()
            page.clearSearch()
        }
        onMutationSucceeded: {
            if(kind==="create-alias") page.aliasDirty=true
            if(kind==="create-login" || kind==="create-note") { page.aliasDirty=false; page.clearCreate() }
        }
        onAliasForLogin: if(shareId===page.share) page.prefillEmail=address
    }
    property var filtered: passBackend.items.filter(function(i) {
        return (!page.aliasesOnly || String(i.type).toLowerCase()==="alias") &&
               (i.title + " " + i.type).toLowerCase().indexOf(query.toLowerCase()) >= 0
    })
    // The search editor must outlive result-model resets. A ListView header
    // can be rebuilt as its model changes, which interrupts keyboard input.
    Timer {
        id: searchDelay
        interval: 250
        repeat: false
        onTriggered: page.query=searchField.text
    }
    Column {
        id: searchBar
        anchors.top: parent.top
        width: parent.width
        PageHeader { title: page.vaultTitle }
        SearchField {
            id: searchField
            width: parent.width
            visible: !page.creating && !page.creatingNote && !page.creatingAlias
            placeholderText: "Search items"
            inputMethodHints: Qt.ImhNoPredictiveText
            onTextChanged: searchDelay.restart()
        }
    }
    SilicaListView {
        anchors.top: searchBar.bottom
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        model: page.filtered
        header: Column {
            width: parent.width
            Column {
                width: parent.width
                visible: page.creating && passBackend.vaultSelected
                spacing: Theme.paddingSmall
                Connections {
                    target: page
                    onCreatingChanged: {
                        if(!page.creating) {
                            newTitle.text=""; newUsername.text=""; newEmail.text="";
                            newPassword.text=""; newWebsite.text=""; loginAliasPrefix.text=""
                            aliasForNewLogin.checked=false
                        } else newEmail.text=page.prefillEmail
                    }
                }
                Connections {
                    target: passBackend
                    onPasswordGenerated: if(page.creating && page.status===PageStatus.Active && Qt.application.state===Qt.ApplicationActive) newPassword.text=value
                    onAliasCreated: if(page.creating && page.status===PageStatus.Active && Qt.application.state===Qt.ApplicationActive) {
                        newEmail.text=address
                        loginAliasPrefix.text=""
                        aliasForNewLogin.checked=false
                    }
                }
                SectionHeader { text: "New login" }
                TextField { id: newTitle; width: parent.width; label: "Title"; placeholderText: label; inputMethodHints: Qt.ImhNoPredictiveText }
                TextField { id: newUsername; width: parent.width; label: "Username"; placeholderText: label; inputMethodHints: Qt.ImhNoPredictiveText }
                TextField { id: newEmail; width: parent.width; label: "Email"; placeholderText: label; text: page.prefillEmail; inputMethodHints: Qt.ImhEmailCharactersOnly | Qt.ImhNoPredictiveText }
                TextSwitch { id: aliasForNewLogin; text: "Create an email alias"; checked: false; enabled: !passBackend.busy && !page.aliasDirty }
                Column {
                    width: parent.width
                    visible: aliasForNewLogin.checked
                    TextField { id: loginAliasPrefix; width: parent.width; label: "Alias prefix"; placeholderText: "e.g. shopping"; inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhPreferLowercase }
                    Label {
                        x: Theme.horizontalPageMargin; width: parent.width-2*Theme.horizontalPageMargin
                        text: "Proton chooses the domain and forwarding mailbox. The alias is saved immediately as a separate item. Use a public prefix, not a secret."
                        wrapMode: Text.Wrap; color: Theme.secondaryColor
                    }
                    Button {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: "Create and use alias"
                        enabled: !passBackend.busy && !page.aliasDirty && page.validPrefix(loginAliasPrefix.text)
                        onClicked: passBackend.createAlias(loginAliasPrefix.text.trim().toLowerCase())
                    }
                }
                TextField { id: newPassword; width: parent.width; label: "Password"; placeholderText: label; echoMode: TextInput.Password; inputMethodHints: Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText }
                TextSwitch { id: phrase; text: "Generate a passphrase"; checked: false }
                Slider {
                    id: sizeSlider
                    width: parent.width
                    minimumValue: phrase.checked ? 4 : 16
                    maximumValue: phrase.checked ? 10 : 64
                    stepSize: 1
                    value: phrase.checked ? 5 : 24
                    label: phrase.checked ? "Words" : "Characters"
                    valueText: Math.round(value).toString()
                }
                TextSwitch { id: numbers; text: "Include numbers"; checked: true }
                TextSwitch { id: upper; text: "Include uppercase"; checked: true }
                TextSwitch { id: symbols; text: "Include symbols"; checked: true; visible: !phrase.checked }
                Button {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "Generate password"
                    enabled: !passBackend.busy
                    onClicked: passBackend.generatePassword(phrase.checked,Math.round(sizeSlider.value),numbers.checked,upper.checked,symbols.checked)
                }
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
                Button { anchors.horizontalCenter: parent.horizontalCenter; text: "Cancel"; enabled: !passBackend.busy; onClicked: page.finishForm() }
            }
            Column {
                width: parent.width
                visible: page.creatingNote && passBackend.vaultSelected
                spacing: Theme.paddingSmall
                Connections {
                    target: page
                    onCreatingNoteChanged: if(!page.creatingNote) { noteTitle.text=""; noteBody.text="" }
                }
                SectionHeader { text: "New secure note" }
                TextField { id: noteTitle; width: parent.width; label: "Title"; placeholderText: label; inputMethodHints: Qt.ImhNoPredictiveText }
                TextArea {
                    id: noteBody; width: parent.width; label: "Note"; placeholderText: label
                    inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                }
                Button {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "Save note"
                    enabled: !passBackend.busy && noteTitle.text.trim().length>0 && noteTitle.text.length<=128 && noteBody.text.length<=1500
                    onClicked: {
                        passBackend.createNote(noteTitle.text,noteBody.text)
                        if(passBackend.writing) page.clearCreate()
                    }
                }
                Button { anchors.horizontalCenter: parent.horizontalCenter; text: "Cancel"; enabled: !passBackend.busy; onClicked: page.finishForm() }
            }
            Column {
                width: parent.width
                visible: page.creatingAlias && passBackend.vaultSelected
                spacing: Theme.paddingSmall
                Connections {
                    target: page
                    onCreatingAliasChanged: if(!page.creatingAlias) aliasPrefix.text=""
                }
                SectionHeader { text: "New email alias" }
                TextField { id: aliasPrefix; width: parent.width; label: "Alias prefix"; placeholderText: "e.g. shopping"; inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhPreferLowercase; enabled: !passBackend.busy && !page.aliasDirty }
                Label {
                    x: Theme.horizontalPageMargin; width: parent.width-2*Theme.horizontalPageMargin
                    text: "Use 1–32 letters, numbers or hyphens, starting and ending with a letter or number. Proton chooses the domain and forwarding mailbox."
                    wrapMode: Text.Wrap; color: Theme.secondaryColor
                }
                Button {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "Create alias"
                    enabled: !passBackend.busy && !page.aliasDirty && page.validPrefix(aliasPrefix.text)
                    onClicked: passBackend.createAlias(aliasPrefix.text.trim().toLowerCase())
                }
                Label {
                    x: Theme.horizontalPageMargin; width: parent.width-2*Theme.horizontalPageMargin
                    visible: passBackend.recentAlias.length>0
                    text: passBackend.recentAlias
                    textFormat: Text.PlainText; wrapMode: Text.WrapAnywhere
                }
                Button {
                    anchors.horizontalCenter: parent.horizontalCenter
                    visible: passBackend.recentAlias.length>0
                    enabled: !passBackend.busy
                    text: "Copy alias"
                    onClicked: passBackend.copyField("new-alias")
                }
                Button {
                    anchors.horizontalCenter: parent.horizontalCenter
                    visible: passBackend.recentAlias.length>0
                    enabled: !passBackend.busy
                    text: "Use in new login"
                    onClicked: page.startLogin(passBackend.recentAlias)
                }
                Button {
                    anchors.horizontalCenter: parent.horizontalCenter
                    enabled: !passBackend.busy
                    text: page.aliasDirty ? "Done" : "Cancel"
                    onClicked: page.finishForm()
                }
            }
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
            enabled: !passBackend.busy && !page.creating && !page.creatingNote && !page.creatingAlias
            property string itemKind: String(modelData.type).toLowerCase()
            Image {
                id: itemIcon
                x: Theme.horizontalPageMargin
                width: Theme.iconSizeMedium
                height: Theme.iconSizeMedium
                anchors.verticalCenter: parent.verticalCenter
                source: "image://theme/" + (itemKind==="login" ? "icon-m-lock" : (itemKind==="alias" ? "icon-m-mail" : (itemKind==="note" ? "icon-m-document" : "icon-m-question")))
                visible: status===Image.Ready
            }
            Label {
                x: Theme.horizontalPageMargin
                width: Theme.iconSizeMedium
                anchors.verticalCenter: parent.verticalCenter
                horizontalAlignment: Text.AlignHCenter
                visible: !itemIcon.visible
                text: itemKind==="alias" ? "@" : (itemKind==="login" ? "•" : (itemKind==="note" ? "≡" : "?"))
                color: Theme.highlightColor
            }
            Column {
                x: Theme.horizontalPageMargin+Theme.iconSizeMedium+Theme.paddingMedium
                width: parent.width-x-Theme.horizontalPageMargin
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
            MenuItem { text: "New email alias"; enabled: !passBackend.busy && passBackend.vaultSelected && !page.creating && !page.creatingNote && !page.creatingAlias; onClicked: { page.aliasDirty=false; passBackend.clearRecentAlias(); page.creatingAlias=true } }
            MenuItem { text: "New secure note"; enabled: !passBackend.busy && passBackend.vaultSelected && !page.creating && !page.creatingNote && !page.creatingAlias; onClicked: page.creatingNote=true }
            MenuItem { text: "New login"; enabled: !passBackend.busy && passBackend.vaultSelected && !page.creating && !page.creatingNote && !page.creatingAlias; onClicked: page.startLogin("") }
            MenuItem { text: page.aliasesOnly ? "Show all items" : "Show aliases only"; enabled: !passBackend.busy && !page.creating && !page.creatingNote && !page.creatingAlias; onClicked: page.aliasesOnly=!page.aliasesOnly }
            MenuItem { text: "Refresh"; enabled: !passBackend.busy && !page.creating && !page.creatingNote && !page.creatingAlias; onClicked: { page.aliasDirty=false; passBackend.loadItems(page.share) } }
        }
        VerticalScrollDecorator {}
    }
}
