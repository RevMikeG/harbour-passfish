const assert = require("assert");
const fs = require("fs");
const vm = require("vm");
const path = require("path");
const context = {};
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(__dirname,"../keyboard/PassfishSearch.js"),"utf8").replace(/^\.pragma library\s*/,""),context);
const {appHint,suggested,results,isNativeBrowser,siteCandidates}=context;
assert.strictEqual(appHint("org.example.Spotify"),"spotify");
assert.strictEqual(appHint("org.sailfishos.browser"),"");
assert.strictEqual(appHint("com.android.chrome"),"");
assert.strictEqual(appHint("com.example.app"),"");
assert.strictEqual(appHint("abcd1234"),"");
assert.strictEqual(appHint("https://example.com"),"");
const entries=[
    {id:"same",share_id:"a",title:"Zebra",vault_name:"Work"},
    {id:"same",share_id:"b",title:"Alpha",vault_name:"Home"},
    {id:"other",share_id:"c",title:"Spotify",vault_name:"Personal"},
    {id:"another",share_id:"b",title:"Notspotify",vault_name:"Home"}
];
const recents=[{id:"same",share_id:"a"}];
assert.strictEqual(suggested(entries[2],"spotify"),true);
assert.strictEqual(suggested(entries[3],"spotify"),false);
assert.strictEqual(results(entries,"","spotify",recents)[0].share_id,"c");
assert.strictEqual(results(entries,"","",recents)[0].share_id,"a");
assert.strictEqual(results(entries,"home alpha","",recents)[0].share_id,"b");
assert.strictEqual(results(entries,"home alpha","",recents).length,1);
assert.strictEqual(results(entries,"no such title","",recents).length,0);
assert.strictEqual(entries[0].title,"Zebra");
assert.strictEqual(isNativeBrowser("org.sailfishos.browser"),true);
assert.strictEqual(isNativeBrowser("sailfish-browser.desktop"),true);
assert.strictEqual(isNativeBrowser("com.android.chrome"),false);
assert.strictEqual(results(entries,"","spotify",recents,[{id:"same",share_id:"b"}])[0].share_id,"b");
assert.strictEqual(siteCandidates(entries,"https://spotify.com",[])[0].title,"Spotify");
assert.strictEqual(siteCandidates(entries,"https://spotify.com",[{id:"other",share_id:"c"}]).length,3);
console.log("Keyboard search fixtures passed.");

/* Exercise the actual layout's commit function with disposable fixture values. */
const layout=fs.readFileSync(path.join(__dirname,"../keyboard/passfish.qml"),"utf8");
const commitSource=layout.slice(layout.indexOf("    function commitPending()"),layout.indexOf("    function backToKeyboard()"));
assert.ok(commitSource.includes("function commitPending()"));
assert.ok(!layout.includes("returnAfterInsert"));
assert.ok(layout.includes('onTapped:root.backToKeyboard()'));
function commitFixture(field, masked, expires) {
    const values=[];
    const state={layoutReady:true,mode:"confirm",pendingValue:"fixture-"+field,
        pendingField:field,pendingDeadline:Date.now()+expires,passwordField:masked,
        chosen:{id:"fixture",share_id:"test"},recent:[],statusText:"",
        clearPending(){state.pendingValue="";state.pendingField="";state.pendingDeadline=0},
        MInputMethodQuick:{sendCommit(value){values.push(value)}},
        backToKeyboard(){throw new Error("Insertion must not switch keyboard")}
    };
    vm.createContext(state);
    vm.runInContext(commitSource+"\ncommitPending();",state);
    assert.strictEqual(state.mode,"fields");
    assert.strictEqual(state.pendingValue,"");
    assert.strictEqual(state.pendingField,"");
    assert.strictEqual(state.chosen.id,"fixture");
    return values;
}
for (const field of ["username","email","password","totp"]) {
    assert.deepStrictEqual(commitFixture(field,true,10000),["fixture-"+field]);
}
assert.deepStrictEqual(commitFixture("password",false,10000),[]);
assert.deepStrictEqual(commitFixture("username",true,-1000),[]);
console.log("Keyboard insertion and manual-return fixtures passed.");
