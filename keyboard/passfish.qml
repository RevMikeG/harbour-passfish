// Passfish's own manual credential picker for the Sailfish Maliit layout API.
// Integration approach informed by solboki/keepass-kbd (GPL-3.0-or-later).
import QtQuick 2.0
import Sailfish.Silica 1.0
import com.meego.maliitquick 1.0
import Nemo.DBus 2.0
import ".."

KeyboardLayout {
    id: root
    splitSupported: false
    useTopItem: false
    capsLockSupported: false
    readonly property real unit: keyHeight > 0 ? keyHeight : Theme.itemSizeSmall
    readonly property bool layoutReady: MInputMethodQuick.active && canvas.activeIndex === layoutIndex
    readonly property bool passwordField: MInputMethodQuick.hiddenText || !!MInputMethodQuick.extensions.sensitiveInput
    property string mode: "offline"
    property string statusText: "Select Refresh to connect."
    property bool requestBusy: false
    property int generation: 0
    property int previousIndex: -1
    property var vaults: []
    property var entries: []
    property string shareId: ""
    property var chosen: null
    property string query: ""
    property string typedCode: ""
    property bool shifted: false
    property bool symbols: false
    property string pendingValue: ""
    property string pendingField: ""
    property double pendingDeadline: 0
    property var filtered: entries.filter(function(e) {
        return String(e.title || "").toLowerCase().indexOf(query.toLowerCase()) >= 0
    })
    readonly property string keyboardChars: symbols ? "!@#$%^&*()-_=+[]{};:'\",.<>/?\\|~`" :
                                                  (shifted ? "1234567890QWERTYUIOPASDFGHJKLZXCVBNM" : "1234567890qwertyuiopasdfghjklzxcvbnm")

    function clearPending() {
        pendingValue=""; pendingField=""; pendingDeadline=0
    }
    function resetPicker() {
        generation++; requestBusy=false
        clearPending(); typedCode=""; query=""; chosen=null; shareId=""
        vaults=[]; entries=[]; shifted=false; symbols=false
        mode="offline"; statusText="Select Refresh to connect."
    }
    function invalidateFill() {
        if(mode==="confirm" || (requestBusy && pendingField.length>0)) {
            generation++; requestBusy=false; clearPending(); mode="fields"
            statusText="Input changed. Choose a field again."
        }
    }
    function callBackend(req, callback) {
        if(!layoutReady || requestBusy) return
        requestBusy=true
        var ticket=++generation
        statusText="Contacting Passfish…"
        bridge.typedCall("Request", [{"type":"s","value":JSON.stringify(req)}], function(raw) {
            if(ticket!==root.generation || !root.layoutReady) return
            root.requestBusy=false
            var answer
            try { answer=JSON.parse(String(raw)) } catch(e) { answer={ok:false,error:"Invalid bridge response."} }
            if(!answer || answer.ok!==true) {
                root.clearPending()
                root.statusText=answer && answer.error ? String(answer.error) : "Request failed."
                if(root.statusText.indexOf("locked")>=0 || root.statusText.indexOf("lock code")>=0)
                    root.mode="locked"
                return
            }
            root.statusText=""
            callback(answer.data || {})
        }, function() {
            if(ticket!==root.generation || !root.layoutReady) return
            root.requestBusy=false; root.clearPending()
            root.statusText="Passfish bridge unavailable. Refresh or check Passfish."
        })
    }
    function refresh() {
        if(!layoutReady || requestBusy) return
        resetPicker()
        callBackend({"kind":"kbd-status"},function(d) {
            if(!d.enabled) { mode="disabled"; statusText="Enable keyboard access in Passfish first."; return }
            if(!d.unlocked) { mode="locked"; statusText="Enter your Passfish session code."; return }
            openVaults()
        })
    }
    function openVaults() {
        clearPending(); chosen=null; query=""; shareId=""; entries=[]; mode="vaults"
        callBackend({"kind":"kbd-vaults"},function(d) { vaults=d.vaults || []; if(!vaults.length) statusText="No vaults." })
    }
    function openEntries(v) {
        clearPending(); chosen=null; query=""; shareId=String(v.share_id); mode="entries"; entries=[]
        callBackend({"kind":"kbd-items","share":shareId},function(d) { entries=d.items || []; if(!entries.length) statusText="No logins in this vault." })
    }
    function unlock() {
        if(!typedCode.length || requestBusy) return
        var req={"kind":"kbd-unlock","code":typedCode}
        typedCode=""
        callBackend(req,function(d) { if(d.unlocked) openVaults(); else mode="locked" })
        req.code=""
    }
    function requestField(field) {
        if(!chosen || requestBusy || !layoutReady) return
        if(field==="password" && !passwordField) {
            statusText="Focus a masked password field first."; return
        }
        clearPending(); pendingField=field
        callBackend({"kind":"kbd-field","share":shareId,"item":String(chosen.id),"field":field},function(d) {
            if(typeof d.value!=="string" || !d.value.length) { clearPending(); statusText="Field is empty."; return }
            pendingValue=d.value
            pendingDeadline=Math.min(Date.now()+10000, d.expires_ms || Date.now()+10000)
            if(Date.now()>=pendingDeadline) { clearPending(); statusText="Code expired. Fetch again."; return }
            mode="confirm"; statusText="Confirm the focused field, then tap Insert."
        })
    }
    function insertPending() {
        if(!layoutReady || requestBusy || mode!=="confirm" || !pendingValue.length ||
           Date.now()>=pendingDeadline || (pendingField==="password" && !passwordField)) {
            clearPending(); mode="fields"; statusText="Field changed or value expired. Fetch again."; return
        }
        // Recheck opt-in and the server-side gate before the final commit.
        callBackend({"kind":"kbd-status"},function(d) {
            if(!d.enabled || !d.unlocked || !layoutReady || mode!=="confirm" ||
               !pendingValue.length || Date.now()>=pendingDeadline ||
               (pendingField==="password" && !passwordField)) {
                clearPending(); mode=d.enabled ? "locked" : "disabled"
                statusText="Access changed or value expired. Refresh and try again."
                return
            }
            var value=pendingValue
            clearPending(); mode="fields"; statusText="Inserted."
            MInputMethodQuick.sendCommit(value)
            value=""
        })
    }
    function backToKeyboard() {
        resetPicker()
        var layouts=canvas.layoutModel
        if(previousIndex>=0 && previousIndex<layouts.count && previousIndex!==layoutIndex &&
           layouts.get(previousIndex).enabled && layouts.get(previousIndex).layout!=="passfish.qml") {
            canvas.switchLayout(previousIndex); return
        }
        for(var i=0;i<layouts.count;i++){
            var layout=layouts.get(i)
            if(layout.enabled && layout.layout!=="passfish.qml" && layout.type!=="emojis") {
                canvas.switchLayout(i); return
            }
        }
        statusText="Enable another keyboard in Text input settings."
    }
    function typeChar(c) {
        if(requestBusy) return
        if(mode==="locked" && typedCode.length<128) typedCode+=c
        else if(mode==="search" && query.length<128) query+=c
    }
    function eraseChar() {
        if(mode==="locked") typedCode=typedCode.slice(0,-1)
        else if(mode==="search") query=query.slice(0,-1)
    }

    DBusInterface {
        id: bridge
        bus: DBus.SessionBus
        service: "org.passfish.Keyboard"
        path: "/org/passfish/Keyboard"
        iface: "org.passfish.Keyboard1"
    }
    Connections {
        target: canvas
        onActiveIndexChanged: {
            if(canvas.activeIndex===root.layoutIndex) { if(root.layoutReady) root.refresh() }
            else { root.previousIndex=canvas.activeIndex; root.resetPicker() }
        }
    }
    Connections {
        target: MInputMethodQuick
        ignoreUnknownSignals: true
        onActiveChanged: if(root.layoutReady) root.refresh(); else root.resetPicker()
        onSurroundingTextChanged: root.invalidateFill()
        onContentTypeChanged: root.invalidateFill()
        onHiddenTextChanged: root.invalidateFill()
    }
    Component.onCompleted: {
        if(canvas.activeIndex!==layoutIndex) previousIndex=canvas.activeIndex
        if(layoutReady) refresh()
    }
    Timer {
        interval: 200; repeat: true; running: root.mode==="confirm"
        onTriggered: if(Date.now()>=root.pendingDeadline) {
            root.generation++; root.requestBusy=false
            root.clearPending(); root.mode="fields"; root.statusText="Value expired. Fetch again."
        }
    }

    Item {
        width: root.width
        height: root.unit * 6
        Column {
            anchors.fill: parent
            anchors.margins: Theme.paddingSmall
            spacing: Theme.paddingSmall
            Row {
                id: header
                width: parent.width
                height: root.unit * 0.8
                spacing: Theme.paddingSmall
                PassfishKey { caption:"ABC"; width: root.unit; height:parent.height; onTapped:root.backToKeyboard() }
                Label {
                    width: Math.max(0,parent.width-root.unit*2.4-2*Theme.paddingSmall)
                    height: parent.height
                    text: "Passfish"
                    verticalAlignment: Text.AlignVCenter
                    truncationMode: TruncationMode.Fade
                    color: Theme.highlightColor
                }
                PassfishKey { caption:"Refresh"; width:root.unit*1.4; height:parent.height; available:!root.requestBusy; onTapped:root.refresh() }
            }
            Label {
                width:parent.width
                height:root.unit*0.7
                text:root.statusText
                textFormat:Text.PlainText
                font.pixelSize:Theme.fontSizeExtraSmall
                wrapMode:Text.Wrap
                truncationMode:TruncationMode.Fade
                color:Theme.secondaryColor
            }
            Item {
                width:parent.width
                height:Math.max(root.unit*3,parent.height-header.height-root.unit*0.7-2*Theme.paddingSmall)
                visible:root.mode==="vaults" || root.mode==="entries"
                Column {
                    anchors.fill:parent
                    spacing:Theme.paddingSmall
                    Row {
                        width:parent.width; height:root.unit*0.65; spacing:Theme.paddingSmall
                        PassfishKey { caption:"Vaults"; width:parent.width/3; height:parent.height; available:!root.requestBusy; onTapped:root.openVaults() }
                        PassfishKey { caption:"Search"; width:parent.width/3; height:parent.height; available:root.mode==="entries" && !root.requestBusy; onTapped:root.mode="search" }
                        PassfishKey { caption:"Clear"; width:parent.width/3-2*Theme.paddingSmall; height:parent.height; available:root.mode==="entries"; onTapped:root.query="" }
                    }
                    ListView {
                        id: picker
                        width:parent.width
                        height:Math.max(0,parent.height-root.unit*0.65-Theme.paddingSmall)
                        clip:true
                        model:root.mode==="vaults" ? root.vaults : root.filtered
                        delegate: PassfishKey {
                            width:picker.width
                            height:root.unit*0.8
                            caption:root.mode==="vaults" ? String(modelData.name || "") : String(modelData.title || "")
                            available:!root.requestBusy
                            onTapped: {
                                if(root.mode==="vaults") root.openEntries(modelData)
                                else { root.chosen=modelData; root.mode="fields"; root.statusText="Choose one field." }
                            }
                        }
                    }
                }
            }
            Column {
                width:parent.width
                visible:root.mode==="fields" || root.mode==="confirm"
                spacing:Theme.paddingSmall
                Label {
                    width:parent.width; height:root.unit*0.8
                    text:root.chosen ? String(root.chosen.title || "") : ""
                    textFormat:Text.PlainText; truncationMode:TruncationMode.Fade
                }
                Row {
                    width:parent.width; height:root.unit*0.9; spacing:Theme.paddingSmall
                    visible:root.mode==="fields"
                    Repeater {
                        model:[{label:"Username",field:"username"},{label:"Email",field:"email"},{label:"Password",field:"password"},{label:"TOTP",field:"totp"}]
                        delegate:PassfishKey {
                            width:(parent.width-3*Theme.paddingSmall)/4; height:parent.height
                            caption:modelData.label; available:!root.requestBusy
                            onTapped:root.requestField(modelData.field)
                        }
                    }
                }
                Row {
                    width:parent.width; height:root.unit; spacing:Theme.paddingSmall
                    visible:root.mode==="confirm"
                    PassfishKey { caption:"Insert "+root.pendingField; available:!root.requestBusy; width:(parent.width-Theme.paddingSmall)/2; height:parent.height; onTapped:root.insertPending() }
                    PassfishKey { caption:"Cancel"; width:(parent.width-Theme.paddingSmall)/2; height:parent.height; onTapped:{root.generation++;root.requestBusy=false;root.clearPending();root.mode="fields"} }
                }
                PassfishKey { caption:"Back to logins"; width:parent.width; height:root.unit*0.8; available:!root.requestBusy; onTapped:{root.clearPending();root.mode="entries"} }
            }
            Column {
                width:parent.width; spacing:Theme.paddingSmall
                visible:root.mode==="locked" || root.mode==="search"
                Label {
                    width:parent.width; height:root.unit*0.6
                    text:root.mode==="locked" ? (root.typedCode.length ? Array(root.typedCode.length+1).join("•") : "Session code") : (root.query || "Search logins")
                    textFormat:Text.PlainText; truncationMode:TruncationMode.Fade
                }
                Grid {
                    width:parent.width; columns:10; spacing:2
                    Repeater {
                        model:root.keyboardChars.split("")
                        delegate:PassfishKey {
                            width:(parent.width-18)/10
                            height:root.unit*0.62
                            caption:modelData; available:!root.requestBusy
                            onTapped:root.typeChar(modelData)
                        }
                    }
                }
                Row {
                    width:parent.width; height:root.unit*0.75; spacing:2
                    PassfishKey { caption:"Shift"; width:(parent.width-8)/5; height:parent.height; onTapped:root.shifted=!root.shifted }
                    PassfishKey { caption:"#+="; width:(parent.width-8)/5; height:parent.height; onTapped:root.symbols=!root.symbols }
                    PassfishKey { caption:"Space"; width:(parent.width-8)/5; height:parent.height; onTapped:root.typeChar(" ") }
                    PassfishKey { caption:"⌫"; width:(parent.width-8)/5; height:parent.height; onTapped:root.eraseChar() }
                    PassfishKey { caption:root.mode==="locked" ? "Unlock" : "Search"; width:(parent.width-8)/5; height:parent.height; available:!root.requestBusy; onTapped:root.mode==="locked" ? root.unlock() : root.mode="entries" }
                }
            }
        }
    }
}
