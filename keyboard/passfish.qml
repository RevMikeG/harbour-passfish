// Passfish's own manual credential picker for the Sailfish Maliit layout API.
// Integration approach informed by solboki/keepass-kbd (GPL-3.0-or-later).
import QtQuick 2.0
import Sailfish.Silica 1.0
import com.meego.maliitquick 1.0
import Nemo.DBus 2.0
import ".."
import "PassfishSearch.js" as Search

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
    property var recent: []
    property string foregroundId: ""
    property string suggestionHint: Search.appHint(foregroundId)
    property bool allVaults: false
    property bool returnAfterInsert: true
    property int contextGeneration: 0
    property int vaultLoadIndex: 0
    property bool stopLoading: false
    property bool loadingAll: false
    property int vaultLimit: 40
    property string captureApp: ""
    property string captureSite: ""
    property string siteOrigin: ""
    property var siteMatches: []
    property var siteChecked: []
    property var siteQueue: []
    property bool scanningSite: false
    property bool stopSite: false
    property int siteScanIndex: 0
    property string query: ""
    property string typedCode: ""
    property bool shifted: false
    property bool symbols: false
    property string pendingValue: ""
    property string pendingField: ""
    property double pendingDeadline: 0
    property var filtered: Search.results(entries,query,suggestionHint,recent,siteMatches)
    readonly property string keyboardChars: symbols ? "!@#$%^&*()-_=+[]{};:'\",.<>/?\\|~`" :
                                                  (shifted ? "1234567890QWERTYUIOPASDFGHJKLZXCVBNM" : "1234567890qwertyuiopasdfghjklzxcvbnm")

    function clearPending() {
        pendingValue=""; pendingField=""; pendingDeadline=0; captureApp=""; captureSite=""
    }
    function resetPicker() {
        generation++; requestBusy=false
        clearPending(); typedCode=""; query=""; chosen=null; shareId=""
        contextGeneration++; vaults=[]; entries=[]; recent=[]; foregroundId=""
        allVaults=false; vaultLoadIndex=0; stopLoading=false; loadingAll=false; shifted=false
        clearSite(); symbols=false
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
                if(root.loadingAll) root.loadingAll=false
                if(root.scanningSite) { root.scanningSite=false; root.siteQueue=[] }
                if(req.kind==="kbd-match-site") root.clearSite()
                root.statusText=answer && answer.error ? String(answer.error) : "Request failed."
                if(root.statusText.indexOf("locked")>=0 || root.statusText.indexOf("lock code")>=0 ||
                   root.statusText.indexOf("Enable keyboard access")>=0) {
                    var disabled=root.statusText.indexOf("Enable keyboard access")>=0
                    var message=root.statusText
                    root.resetPicker()
                    root.mode=disabled ? "disabled" : "locked"
                    root.statusText=message
                }
                if(req.kind==="kbd-items" && root.allVaults && root.mode==="entries")
                    root.statusText+=" Only loaded vaults shown."
                if(req.kind==="kbd-status" && root.mode!=="locked" && root.mode!=="disabled") {
                    var failure=root.statusText
                    root.resetPicker(); root.statusText=failure
                }
                return
            }
            root.statusText=""
            callback(answer.data || {})
        }, function() {
            if(ticket!==root.generation || !root.layoutReady) return
            root.requestBusy=false; root.clearPending(); root.loadingAll=false
            if(root.scanningSite || req.kind==="kbd-site" || req.kind==="kbd-match-site") root.clearSite()
            if(req.kind==="kbd-status") root.resetPicker()
            root.statusText="Passfish bridge unavailable. Refresh or check Passfish."
        })
    }
    function resolveApp(callback) {
        compositor.typedCall("privateTopmostWindowPolicyApplicationId",[],function(raw){
            var id=String(raw || "").toLowerCase().trim()
            callback(/^[a-z0-9._-]{1,180}$/.test(id) && !/^[0-9a-f]+$/.test(id) ? id : "")
        },function(){callback("")})
    }
    function refreshContext() {
        var ticket=++contextGeneration
        resolveApp(function(id){
            if(ticket===contextGeneration && layoutReady) {
                foregroundId=id
                if(mode==="entries" && entries.length && !requestBusy && !siteOrigin.length) detectNativeSite()
            }
        })
    }
    function refresh() {
        if(!layoutReady || requestBusy) return
        resetPicker()
        refreshContext()
        callBackend({"kind":"kbd-status"},function(d) {
            if(!d.enabled) { mode="disabled"; statusText="Enable keyboard access in Passfish first."; return }
            if(!d.unlocked) { mode="locked"; statusText="Enter your Passfish session code."; return }
            openVaults()
        })
    }
    function clearSite() {
        siteOrigin=""; siteMatches=[]; siteChecked=[]; siteQueue=[]
        scanningSite=false; stopSite=false; siteScanIndex=0
    }
    function detectSite(callback) {
        callBackend({"kind":"kbd-site"},function(d){
            var origin=String(d.origin || "")
            if(origin!==siteOrigin) { clearSite(); siteOrigin=origin }
            if(callback) callback()
        })
    }
    function detectNativeSite() {
        if(Search.isNativeBrowser(foregroundId) && !requestBusy) {
            var old=statusText
            detectSite(function(){statusText=old})
        }
    }
    function checkSite() {
        if(requestBusy || mode!=="entries") return
        detectSite(function(){
            if(!siteOrigin.length) { statusText="No saved website. Search manually."; return }
            siteQueue=Search.siteCandidates(filtered,siteOrigin,siteChecked).slice(0,60)
            if(!siteQueue.length) { statusText="No unchecked logins. Change search or refresh."; return }
            scanningSite=true; stopSite=false; siteScanIndex=0
            checkNextSite()
        })
    }
    function checkNextSite() {
        if(!layoutReady || !scanningSite || mode!=="entries") return
        if(stopSite || siteScanIndex>=siteQueue.length) {
            scanningSite=false; siteQueue=[]
            statusText=siteMatches.length+" URL matches; "+siteChecked.length+" checked. Check URLs for more."
            return
        }
        var e=siteQueue[siteScanIndex]
        callBackend({"kind":"kbd-match-site","share":String(e.share_id),"item":String(e.id),"origin":siteOrigin},function(d){
            siteChecked=siteChecked.concat([{id:e.id,share_id:e.share_id}])
            if(d.match===true) siteMatches=siteMatches.concat([{id:e.id,share_id:e.share_id}])
            siteScanIndex++
            checkNextSite()
        })
        statusText="Checking URL "+(siteScanIndex+1)+" of "+siteQueue.length+"…"
    }
    function openVaults() {
        clearSite()
        clearPending(); chosen=null; query=""; shareId=""; entries=[]; allVaults=false; mode="vaults"
        callBackend({"kind":"kbd-vaults"},function(d) {
            vaults=d.vaults || []
            if(!vaults.length) { statusText="No vaults."; return }
            callBackend({"kind":"kbd-recent"},function(r){ recent=r.items || [] })
        })
    }
    function addEntries(items,v) {
        var added=[]
        for(var i=0;i<items.length;i++){
            var item=items[i]
            if(item.share_id===v.share_id) added.push({id:item.id,share_id:item.share_id,title:item.title,vault_name:v.name})
        }
        entries=entries.concat(added).slice(0,10000)
    }
    function openEntries(v) {
        clearSite(); clearPending(); chosen=null; query=""; shareId=String(v.share_id); mode="entries"; entries=[]; allVaults=false
        callBackend({"kind":"kbd-items","share":shareId},function(d) {
            addEntries(d.items || [],v)
            if(!entries.length) statusText="No logins in this vault."
            else detectNativeSite()
        })
    }
    function openAll() {
        clearSite(); clearPending(); chosen=null; query=""; shareId=""; mode="entries"; entries=[]
        allVaults=true; vaultLoadIndex=0; stopLoading=false; loadingAll=true
        loadNextVault()
    }
    function loadNextVault() {
        if(!layoutReady || !allVaults || mode!=="entries") return
        if(stopLoading) { loadingAll=false; statusText="Search loaded vaults, or select All logins again."; return }
        if(vaultLoadIndex>=Math.min(vaults.length,vaultLimit) || entries.length>=10000) {
            loadingAll=false
            statusText=(vaultLoadIndex<vaults.length || entries.length>=10000) ?
                "Result limit reached. Search or choose a vault." : (entries.length ? "" : "No logins.")
            if(entries.length) detectNativeSite()
            return
        }
        var v=vaults[vaultLoadIndex]
        callBackend({"kind":"kbd-items","share":String(v.share_id)},function(d) {
            addEntries(d.items || [],v)
            vaultLoadIndex++
            loadNextVault()
        })
        statusText="Loading vault "+(vaultLoadIndex+1)+" of "+Math.min(vaults.length,vaultLimit)+"…"
    }
    function unlock() {
        if(!typedCode.length || requestBusy) return
        var req={"kind":"kbd-unlock","code":typedCode}
        typedCode=""
        callBackend(req,function(d) { if(d.unlocked) { refreshContext(); openVaults() } else mode="locked" })
        req.code=""
    }
    function requestField(field) {
        if(!chosen || requestBusy || !layoutReady) return
        if(field==="password" && !passwordField) {
            statusText="Focus a masked password field first."; return
        }
        clearPending(); pendingField=field; captureApp=foregroundId
        if(Search.isNativeBrowser(foregroundId) || Search.containsRef(siteMatches,chosen)) captureSite=siteOrigin
        callBackend({"kind":"kbd-field","share":String(chosen.share_id),"item":String(chosen.id),"field":field},function(d) {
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
                if(!d.enabled || !d.unlocked) { resetPicker(); mode=d.enabled ? "locked" : "disabled" }
                else { clearPending(); mode="fields" }
                statusText="Access changed or value expired. Refresh and try again."
                return
            }
            // If a foreground app was identified, recheck it before inserting.
            if(captureApp.length) {
                requestBusy=true
                var ticket=++generation
                resolveApp(function(id){
                    if(ticket!==generation || !layoutReady) return
                    requestBusy=false
                    if(id!==captureApp) {
                        clearPending(); mode="fields"; statusText="Foreground app changed or is unknown. Fetch again."
                        return
                    }
                    confirmSite()
                })
            } else confirmSite()
        })
    }
    function confirmSite() {
        if(!captureSite.length) { commitPending(); return }
        callBackend({"kind":"kbd-site"},function(d){
            if(d.origin!==captureSite) {
                clearPending(); clearSite(); mode="fields"; statusText="Saved tab changed. Check destination again."
                return
            }
            commitPending()
        })
    }
    function commitPending() {
        if(!layoutReady || mode!=="confirm" || !pendingValue.length || Date.now()>=pendingDeadline ||
           (pendingField==="password" && !passwordField)) {
            clearPending(); mode="fields"; statusText="Field changed or expired. Fetch again."; return
        }
        var value=pendingValue
        var item={id:chosen.id,share_id:chosen.share_id}
        recent=[item].concat(recent.filter(function(e){return e.id!==item.id || e.share_id!==item.share_id})).slice(0,20)
        clearPending(); mode="fields"; statusText="Inserted."
        MInputMethodQuick.sendCommit(value)
        value=""
        if(returnAfterInsert) backToKeyboard()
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
    DBusInterface {
        id: compositor
        bus: DBus.SessionBus
        service: "org.nemomobile.lipstick"
        path: "/"
        iface: "org.nemomobile.compositor"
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
    // A visible idle picker must not retain login titles after the gate closes.
    Timer {
        interval: 15000; repeat: true
        running: root.layoutReady && (root.mode==="vaults" || root.mode==="entries" || root.mode==="search" || root.mode==="fields")
        onTriggered: {
            if(root.requestBusy) return
            var old=root.statusText
            root.callBackend({"kind":"kbd-status"},function(d){
                if(!d.enabled || !d.unlocked){
                    root.resetPicker(); root.mode=d.enabled ? "locked" : "disabled"
                    root.statusText=d.enabled ? "Session locked. Enter your code." : "Keyboard access disabled."
                } else root.statusText=old
            })
        }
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
                        PassfishKey { caption:"Vaults"; width:(parent.width-2*Theme.paddingSmall)/3; height:parent.height; available:!root.requestBusy; onTapped:root.openVaults() }
                        PassfishKey { caption:root.loadingAll ? "Stop" : "All logins"; width:(parent.width-2*Theme.paddingSmall)/3; height:parent.height; available:root.vaults.length>0 && (!root.requestBusy || root.loadingAll); onTapped:if(root.loadingAll) root.stopLoading=true; else root.openAll() }
                        PassfishKey { caption:root.query.length ? "Search: "+root.query : "Search"; width:(parent.width-2*Theme.paddingSmall)/3; height:parent.height; available:!root.requestBusy && root.mode==="entries"; onTapped:root.mode="search" }
                    }
                    Row {
                        width:parent.width; height:root.unit*0.65
                        spacing:Theme.paddingSmall
                        visible:root.mode==="entries"
                        Label {
                            width:parent.width*0.62-Theme.paddingSmall; height:parent.height
                            text:root.siteOrigin.length ? "Saved tab: "+root.siteOrigin : "Website hint (not verified)"
                            font.pixelSize:Theme.fontSizeExtraSmall
                            textFormat:Text.PlainText; truncationMode:TruncationMode.Fade
                            verticalAlignment:Text.AlignVCenter
                        }
                        PassfishKey {
                            caption:root.scanningSite ? "Stop" : "Check URLs"
                            width:parent.width*0.38; height:parent.height
                            available:root.entries.length>0 && (!root.requestBusy || root.scanningSite)
                            onTapped:if(root.scanningSite) root.stopSite=true; else root.checkSite()
                        }
                    }
                    ListView {
                        id: picker
                        width:parent.width
                        height:Math.max(0,parent.height-root.unit*0.65-Theme.paddingSmall-(root.mode==="entries" ? root.unit*0.65+Theme.paddingSmall : 0))
                        clip:true
                        model:root.mode==="vaults" ? root.vaults : root.filtered
                        delegate: PassfishKey {
                            width:picker.width
                            height:root.unit*0.8
                            caption:root.mode==="vaults" ? String(modelData.name || "") :
                                (Search.containsRef(root.siteMatches,modelData) ? "URL match: " :
                                 Search.suggested(modelData,root.suggestionHint) ? "Suggested: " :
                                 (Search.recentIndex(modelData,root.recent)<100000 ? "Recent: " : "")) +
                                String(modelData.title || "") + (root.allVaults ? " · "+String(modelData.vault_name || "") : "")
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
                Row {
                    width:parent.width; height:root.unit*0.8; spacing:Theme.paddingSmall
                    PassfishKey { caption:"Back to logins"; width:(parent.width-Theme.paddingSmall)/2; height:parent.height; available:!root.requestBusy; onTapped:{root.clearPending();root.mode="entries"} }
                    PassfishKey { caption:root.returnAfterInsert ? "Return to ABC: on" : "Return to ABC: off"; width:(parent.width-Theme.paddingSmall)/2; height:parent.height; available:!root.requestBusy && root.mode==="fields"; onTapped:root.returnAfterInsert=!root.returnAfterInsert }
                }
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
                    PassfishKey { caption:"Shift"; width:(parent.width-10)/6; height:parent.height; onTapped:root.shifted=!root.shifted }
                    PassfishKey { caption:"#+="; width:(parent.width-10)/6; height:parent.height; onTapped:root.symbols=!root.symbols }
                    PassfishKey { caption:"Space"; width:(parent.width-10)/6; height:parent.height; onTapped:root.typeChar(" ") }
                    PassfishKey { caption:"Clear"; width:(parent.width-10)/6; height:parent.height; available:!root.requestBusy; onTapped:if(root.mode==="locked") root.typedCode=""; else root.query="" }
                    PassfishKey { caption:"⌫"; width:(parent.width-10)/6; height:parent.height; onTapped:root.eraseChar() }
                    PassfishKey { caption:root.mode==="locked" ? "Unlock" : "Search"; width:(parent.width-10)/6; height:parent.height; available:!root.requestBusy; onTapped:root.mode==="locked" ? root.unlock() : root.mode="entries" }
                }
            }
        }
    }
}
