.pragma library

// Suggestions are only title heuristics, never proof of a destination.
function appHint(value) {
    var id=String(value || "").toLowerCase().trim()
    if(!id || id.length>180 || !/^[a-z0-9._-]+$/.test(id) ||
       /^[0-9a-f]+$/.test(id) ||
       /browser|firefox|fennec|chrome|chromium|brave|opera|vivaldi|duckduckgo|webview|sailfish-browser|edge|passfish/.test(id))
        return ""
    var parts=id.split(/[._-]+/)
    var tail=parts[parts.length-1]
    return tail.length>=3 && !/^(app|client|mobile|android|main|activity|release|debug|jolla|sailfish|desktop)$/.test(tail) ? tail : ""
}

function norm(value) { return String(value || "").toLowerCase().replace(/[^a-z0-9]/g,"") }

function suggested(entry,hint) {
    if(!hint) return false
    var title=String(entry.title || "").toLowerCase()
    // Match a whole title token, not arbitrary substring matches.
    return title.split(/[^a-z0-9]+/).indexOf(hint)>=0 || norm(title)===hint
}

function recentIndex(entry,recent) {
    for(var i=0;i<recent.length;i++)
        if(entry.id===recent[i].id && entry.share_id===recent[i].share_id) return i
    return 100000
}

function containsRef(items,entry) {
    return recentIndex(entry,items || [])<100000
}
function isNativeBrowser(id) {
    return /^(?:sailfish-browser|org\.sailfishos\.browser|org\.sailfishos\.browser\.ui)(?:\.desktop)?$/.test(String(id || ""))
}
function siteCandidates(entries,origin,checked) {
    var host=String(origin || "").replace(/^https?:\/\//,"").split(":")[0]
    var labels=host.split(".").filter(function(s){return s.length>=3 && !/^(www|com|org|net|gov|edu|app)$/.test(s)})
    function score(entry){
        var title=String(entry.title || "").toLowerCase()
        for(var i=0;i<labels.length;i++) if(title.indexOf(labels[i])>=0) return 1
        return 0
    }
    return entries.filter(function(e){return !containsRef(checked,e)}).sort(function(a,b){return score(b)-score(a)})
}
function results(entries, query, hint, recent, siteMatches) {
    var q=String(query || "").toLowerCase().trim()
    var terms=q.split(/\s+/)
    return entries.filter(function(e){
        var hay=String(e.title || "").toLowerCase()+" "+String(e.vault_name || "").toLowerCase()
        for(var i=0;i<terms.length;i++) if(hay.indexOf(terms[i])<0) return false
        return true
    }).sort(function(a,b){
        var am=containsRef(siteMatches,a)?1:0,bm=containsRef(siteMatches,b)?1:0
        if(am!==bm) return bm-am
        var aScore=suggested(a,hint)?1:0, bScore=suggested(b,hint)?1:0
        if(aScore!==bScore) return bScore-aScore
        var ar=recentIndex(a,recent), br=recentIndex(b,recent)
        if(ar!==br) return ar-br
        var at=String(a.title || "").toLowerCase(), bt=String(b.title || "").toLowerCase()
        return at<bt?-1:at>bt?1:0
    })
}
