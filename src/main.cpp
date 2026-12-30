#include <sailfishapp.h>
#include <QGuiApplication>
#include <QClipboard>
#include <QDateTime>
#include <QQuickView>
#include <QQmlContext>
#include <QLocalSocket>
#include <QDesktopServices>
#include <QUrl>
#include <QByteArray>
#include <QStringList>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <poll.h>
#include <termios.h>
#include <signal.h>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <QJsonDocument>
#include <QJsonArray>
#include <QJsonObject>
#include <QTimer>
#include <QVariant>
#include <QCoreApplication>
#include <QScopedPointer>
#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusContext>
#include <QDBusMessage>
#include <QDBusReply>
#include <QElapsedTimer>
#include <QFile>
#include "keyboardcaller.h"
#ifdef PASSFISH_DEVELOPMENT_PROBES
#include "secureprobe.h"
#endif
#include "version.h"
#include "nativekey.h"
#include "quickidentity.h"
#include <sys/stat.h>
#include <sys/resource.h>

class PassBackend : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantList vaults READ vaults NOTIFY changed)
    Q_PROPERTY(QVariantList items READ items NOTIFY changed)
    Q_PROPERTY(QVariantMap detail READ detail NOTIFY changed)
    Q_PROPERTY(QString password READ password NOTIFY changed)
    Q_PROPERTY(QString note READ note NOTIFY changed)
    Q_PROPERTY(QString recentAlias READ recentAlias NOTIFY changed)
    Q_PROPERTY(bool noteVisible READ noteVisible NOTIFY changed)
    Q_PROPERTY(QString totp READ totp NOTIFY changed)
    Q_PROPERTY(bool totpVisible READ totpVisible NOTIFY changed)
    Q_PROPERTY(int totpRemaining READ totpRemaining NOTIFY changed)
    Q_PROPERTY(QString message READ message NOTIFY changed)
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
    Q_PROPERTY(bool writing READ writing NOTIFY changed)
    Q_PROPERTY(bool vaultSelected READ vaultSelected NOTIFY changed)
    Q_PROPERTY(bool authBusy READ authBusy NOTIFY changed)
    Q_PROPERTY(bool authCanOpen READ authCanOpen NOTIFY changed)
    Q_PROPERTY(QString authPrompt READ authPrompt NOTIFY changed)
    Q_PROPERTY(QString authMessage READ authMessage NOTIFY changed)
    Q_PROPERTY(bool nativeWaiting READ nativeWaiting NOTIFY changed)
    Q_PROPERTY(bool nativeSaved READ nativeSaved NOTIFY changed)
    Q_PROPERTY(bool nativeReady READ nativeReady NOTIFY changed)
    Q_PROPERTY(bool quickConfigured READ quickConfigured NOTIFY changed)
    Q_PROPERTY(bool quickAvailable READ quickAvailable NOTIFY changed)
    Q_PROPERTY(bool sessionUnlocked READ sessionUnlocked NOTIFY changed)
    Q_PROPERTY(bool hasSession READ hasSession NOTIFY changed)
    Q_PROPERTY(bool statusKnown READ statusKnown NOTIFY changed)
    Q_PROPERTY(bool keyboardEnabled READ keyboardEnabled NOTIFY changed)
    Q_PROPERTY(bool cliAvailable READ cliAvailable NOTIFY changed)
    Q_PROPERTY(QString appVersion READ appVersion CONSTANT)
public:
    explicit PassBackend(QObject *parent=nullptr) : QObject(parent) {
        idle.setSingleShot(true);
        connect(&idle, &QTimer::timeout, this, [this](){
            if(!auth) { clearClipboard(); suspend(); unlockedSession=false; msg="Passfish locked after inactivity. Unlock session to continue."; emit changed(); }
        });
        expiry.setSingleShot(true);
        connect(&expiry, &QTimer::timeout, this, &PassBackend::hidePassword);
        noteExpiry.setSingleShot(true);
        connect(&noteExpiry,&QTimer::timeout,this,&PassBackend::hideNote);
        clipboardExpiry.setSingleShot(true);
        connect(&clipboardExpiry,&QTimer::timeout,this,&PassBackend::clearClipboard);
        connect(QGuiApplication::clipboard(),&QClipboard::dataChanged,this,[this](){
            if(!copied.isEmpty() && QGuiApplication::clipboard()->text()!=copied) {
                clipboardExpiry.stop(); clipboardDeadline=0; copied.clear();
            }
        });
        totpTick.setInterval(1000);
        connect(&totpTick,&QTimer::timeout,this,[this](){
            if(!showTotp) return;
            if(QDateTime::currentMSecsSinceEpoch() >= totpDeadline) {
                code.clear(); emit changed();
                if(!busy() && QGuiApplication::applicationState()==Qt::ApplicationActive)
                    run("totp");
            } else emit changed();
        });
    }
    ~PassBackend() override { clearClipboard(); }
    QVariantList vaults() const { return vv; }
    QVariantList items() const { return ii; }
    QVariantMap detail() const { return dd; }
    QString password() const { return pw; }
    QString note() const { return noteText; }
    QString recentAlias() const { return lastAlias; }
    bool noteVisible() const { return showingNote; }
    QString totp() const { return totpRemaining()>0 ? code : QString(); }
    bool totpVisible() const { return showTotp; }
    int totpRemaining() const {
        if(code.isEmpty()) return 0;
        return int(qMax(qint64(0), (totpDeadline-QDateTime::currentMSecsSinceEpoch()+999)/1000));
    }
    QString message() const { return msg; }
    bool busy() const { return active != nullptr || auth != nullptr; }
    bool writing() const { return active && isMutation(task); }
    bool vaultSelected() const { return !selectedShare.isEmpty() && contains(vv,"shareId",selectedShare); }
    bool authBusy() const { return auth != nullptr; }
    bool authCanOpen() const { return !authUrl.isEmpty(); }
    QString authPrompt() const { return prompt; }
    QString authMessage() const { return authMsg; }
    bool nativeWaiting() const { return waitingNative; }
    bool nativeSaved() const { return savedNative; }
    bool nativeReady() const { return readyNative; }
    bool quickConfigured() const { return quickConfigured_; }
    bool quickAvailable() const { return quickAvailable_; }
    bool sessionUnlocked() const { return unlockedSession; }
    bool hasSession() const { return existingSession; }
    bool statusKnown() const { return knowStatus; }
    bool keyboardEnabled() const { return enabledKeyboard; }
    bool cliAvailable() const { return availableCli; }
    QString appVersion() const { return QString::fromLatin1(PASSFISH_VERSION); }
    Q_INVOKABLE void installCli() { if(knowStatus && !availableCli) startAuth("gui-cli-install"); }
    Q_INVOKABLE void rememberSession() { if(unlockedSession && !savedNative) startAuth("gui-native-backup"); }
    Q_INVOKABLE void forgetSession() { startAuth("gui-native-forget"); }
    Q_INVOKABLE void checkSession() { if(!busy()) { statusPending=true; resume(); } }

    Q_INVOKABLE void configureQuick(const QString &pin,const QString &code) {
        if(busy() || !unlockedSession || pin.size()!=6 || code.isEmpty()) return;
        run("quick-setup", QJsonObject{{"pin",pin},{"code",code}});
    }
    Q_INVOKABLE void unlockQuick(const QString &pin) {
        if(busy() || !quickAvailable_ || pin.size()!=6) return;
        run("quick-unlock", QJsonObject{{"pin",pin}});
    }
    Q_INVOKABLE void disableQuick() { if(!busy()) run("quick-disable"); }
    void backgrounded() {
        if(!quickConfigured_) return;
        needsQuickProtection=true;
        // Best-effort immediate protection; foreground also waits for protection.
        QLocalSocket *sock=new QLocalSocket(this);
        connect(sock,&QLocalSocket::connected,sock,[sock](){
            sock->write(QJsonDocument(QJsonObject{{"kind","quick-protect"}}).toJson(QJsonDocument::Compact) + '\n');
            sock->flush();
            sock->disconnectFromServer();
        });
        connect(sock,&QLocalSocket::disconnected,sock,&QObject::deleteLater);
        connect(sock,static_cast<void (QLocalSocket::*)(QLocalSocket::LocalSocketError)>(&QLocalSocket::error),sock,[sock](QLocalSocket::LocalSocketError){ sock->deleteLater(); });
        sock->connectToServer(socketPath());
    }
    Q_INVOKABLE void signIn() { startAuth("gui-login"); }
    Q_INVOKABLE void unlock() { startAuth("gui-unlock"); }
    Q_INVOKABLE void createLock() { startAuth("gui-create-lock"); }
    Q_INVOKABLE void signOut() { startAuth("gui-logout"); }
    Q_INVOKABLE void cancelAuth() {
        if(waitingNative) return; // Cancel the system-owned dialog itself.
        closeAuth(); statusPending=true; msg="Authentication cancelled."; emit changed(); resume();
    }
    Q_INVOKABLE void openProton() {
        if(auth && approvedAuthUrl(authUrl)){
            if(!QDesktopServices::openUrl(authUrl)) authMsg="Could not open browser. Try again.";
            else authMsg="Complete authentication in your browser, then return to Passfish.";
            emit changed();
        }
    }
    Q_INVOKABLE void submitAuth(const QString &value) {
        if(!auth || prompt.isEmpty() || value.isEmpty() || value.toUtf8().size()>1024 ||
           QGuiApplication::applicationState()!=Qt::ApplicationActive) return;
        for(const QChar ch : value) if(ch.unicode()<32 || ch.unicode()==127) return;
        QJsonObject input{{"kind","input"},{"value",value}};
        QByteArray bytes=QJsonDocument(input).toJson(QJsonDocument::Compact)+"\n";
        auth->write(bytes);
        bytes.fill(0); bytes.clear(); prompt.clear(); authMsg="Waiting for Proton Pass…"; emit changed();
    }
    void resume() {
        if(needsQuickProtection && quickConfigured_ && !busy() && QGuiApplication::applicationState()==Qt::ApplicationActive) {
            needsQuickProtection=false; unlockedSession=false; statusPending=true; run("quick-protect"); return;
        }
        if(clipboardDeadline && QDateTime::currentMSecsSinceEpoch()>=clipboardDeadline) clearClipboard();
        if(!busy() && (refreshPending || statusPending) &&
           QGuiApplication::applicationState()==Qt::ApplicationActive) {
            statusPending=false; run("native-status-ui");
        }
    }

    Q_INVOKABLE void loadVaults() {
        if(auth || writing()) return;
        refreshPending=false;
        cancel();
        lastAlias.clear(); vv.clear(); ii.clear(); dd.clear(); hidePassword(); hideNote(); hideTotp();
        selectedShare.clear(); selectedItem.clear();
        run("vaults");
    }
    Q_INVOKABLE void loadItems(const QString &share) {
        if (writing() || !contains(vv,"shareId",share)) return;
        cancel();
        if(selectedShare!=share) lastAlias.clear();
        ii.clear(); dd.clear(); hidePassword(); hideNote(); hideTotp();
        selectedShare=share; selectedItem.clear();
        run("items");
    }
    Q_INVOKABLE void loadDetail(const QString &id) {
        if (writing() || !contains(ii,"id",id) || selectedShare.isEmpty()) return;
        cancel(); lastAlias.clear(); dd.clear(); hidePassword(); hideNote(); hideTotp(); selectedItem=id;
        run("detail");
    }
    Q_INVOKABLE void createLogin(const QString &title, const QString &username,
                                 const QString &email, const QString &password,
                                 const QString &website) {
        if(busy() || !vaultSelected() || title.trimmed().isEmpty()) return;
        QStringList urls;
        if(!website.trimmed().isEmpty()) urls.append(website.trimmed());
        QJsonObject fields{{"title",title},{"username",username},{"email",email},
                           {"password",password},{"urls",QJsonArray::fromStringList(urls)}};
        run("create-login", fields);
    }
    Q_INVOKABLE void createAlias(const QString &prefix) {
        if(busy() || !vaultSelected() || prefix.isEmpty()) return;
        lastAlias.clear();
        run("create-alias",QJsonObject{{"prefix",prefix}});
    }
    Q_INVOKABLE void clearRecentAlias() {
        lastAlias.clear(); emit changed();
    }
    Q_INVOKABLE bool useAliasForLogin() {
        const QString address=dd.value("aliasEmail").toString();
        if(busy() || !vaultSelected() || !dd.value("isAlias").toBool() || address.isEmpty() ||
           QGuiApplication::applicationState()!=Qt::ApplicationActive) return false;
        emit aliasForLogin(selectedShare,address);
        return true;
    }
    Q_INVOKABLE void openSimpleLogin() {
        if(QGuiApplication::applicationState()==Qt::ApplicationActive)
            QDesktopServices::openUrl(QUrl("https://app.simplelogin.io/dashboard/"));
    }
    Q_INVOKABLE void createNote(const QString &title,const QString &body) {
        if(busy() || !vaultSelected() || title.trimmed().isEmpty()) return;
        run("create-note",QJsonObject{{"title",title},{"note",body}});
    }
    Q_INVOKABLE void generatePassword(bool passphrase,int length,bool numbers,bool uppercase,bool symbols) {
        if(busy() || !vaultSelected()) return;
        run("generate",QJsonObject{{"mode",passphrase?"passphrase":"random"},{"length",length},
                                  {"numbers",numbers},{"uppercase",uppercase},{"symbols",symbols}});
    }
    Q_INVOKABLE void editLogin(const QString &title, const QString &username, const QString &email) {
        if(busy() || !vaultSelected() || selectedItem.isEmpty() ||
           !dd.value("isLogin").toBool() || title.trimmed().isEmpty()) return;
        QJsonObject fields;
        if(title!=dd.value("title").toString()) fields.insert("title",title);
        if(username!=dd.value("username").toString()) fields.insert("username",username);
        if(email!=dd.value("email").toString()) fields.insert("email",email);
        if(fields.isEmpty()){ msg="No changes to save."; emit changed(); return; }
        hidePassword(); run("edit-login",fields);
    }
    Q_INVOKABLE void trashLogin() {
        if(busy() || !vaultSelected() || selectedItem.isEmpty() || !dd.value("isLogin").toBool()) return;
        hidePassword(); run("trash-login");
    }
    Q_INVOKABLE void revealNote() {
        if(busy() || !dd.value("isNote").toBool() || selectedItem.isEmpty()) return;
        hideNote(); run("reveal-note");
    }
    Q_INVOKABLE void hideNote() {
        noteExpiry.stop(); noteText.clear(); showingNote=false;
        if(active && task=="reveal-note") cancel();
        emit changed();
    }
    Q_INVOKABLE void revealTotp() {
        if(busy() || !dd.value("hasTotp").toBool() || selectedItem.isEmpty()) return;
        showTotp=true; code.clear(); totpDeadline=0; totpTick.start(); run("totp");
    }
    Q_INVOKABLE void hideTotp() {
        totpTick.stop(); showTotp=false; code.clear(); totpDeadline=0;
        if(active && task=="totp") cancel();
        emit changed();
    }
    Q_INVOKABLE void copyField(const QString &field) {
        if(busy() || !vaultSelected() || QGuiApplication::applicationState()!=Qt::ApplicationActive) return;
        QString value;
        int duration=30000;
        if(field=="password") value=pw;
        else if(field=="username" || field=="email") value=dd.value(field).toString();
        else if(field=="alias" && dd.value("isAlias").toBool()) value=dd.value("aliasEmail").toString();
        else if(field=="new-alias") value=lastAlias;
        else if(field=="totp") { value=totp(); duration=int(qMin(qint64(30000),totpDeadline-QDateTime::currentMSecsSinceEpoch())); }
        if(value.isEmpty() || duration<=0) return;
        clearClipboard();
        copied=value; clipboardDeadline=QDateTime::currentMSecsSinceEpoch()+duration;
        QGuiApplication::clipboard()->setText(value);
        clipboardExpiry.start(duration);
        msg="Copied temporarily."; emit changed();
    }
    Q_INVOKABLE void clearClipboard() {
        clipboardExpiry.stop(); clipboardDeadline=0;
        const bool same=!copied.isEmpty() && QGuiApplication::clipboard()->text()==copied;
        copied.clear();
        if(same) QGuiApplication::clipboard()->clear();
    }
    Q_INVOKABLE void revealPassword() {
        if (selectedShare.isEmpty() || selectedItem.isEmpty() || dd.isEmpty() || busy()) return;
        hidePassword();
        run("reveal");
    }
    Q_INVOKABLE void hidePassword() {
        expiry.stop(); pw.clear();
        if (active && task == "reveal") cancel();
        emit changed();
    }
    Q_INVOKABLE void clearDetail() {
        if(active && (task=="detail" || task=="reveal" || task=="reveal-note" || task=="totp")) cancel();
        hidePassword(); hideNote(); hideTotp(); dd.clear(); selectedItem.clear(); emit changed();
    }
    Q_INVOKABLE void suspend() {
        // Do not cancel an explicit lock just because the app loses focus.
        if(!active || (task!="lock" && !writing())) cancel();
        statusPending=true;
        hidePassword(); hideNote(); hideTotp(); lastAlias.clear(); dd.clear(); ii.clear(); vv.clear();
        selectedShare.clear(); selectedItem.clear();
        msg="For privacy, refresh the vault list when you return."; emit changed();
    }
    Q_INVOKABLE void enableKeyboard() {
        if(busy()) return;
        clearClipboard();
        run("kbd-enable");
    }
    Q_INVOKABLE void disableKeyboard() {
        if(busy()) return;
        run("kbd-disable");
    }
    Q_INVOKABLE void lockSession() {
        if(auth || writing()) return;
        idle.stop();
        clearClipboard();
        refreshPending=false;
        unlockedSession=false;
        suspend();
        run("lock");
    }

signals:
    void changed();
    void mutationSucceeded(const QString &kind);
    void passwordGenerated(const QString &value);
    void aliasCreated(const QString &address);
    void aliasForLogin(const QString &shareId,const QString &address);

private:
    QVariantList vv,ii;
    QVariantMap dd;
    QString pw,msg,selectedShare,selectedItem,task,noteText,code,copied,lastAlias;
    bool showingNote=false,showTotp=false;
    qint64 totpDeadline=0,clipboardDeadline=0;
    QLocalSocket *active=nullptr;
    QByteArray buffer;
    QTimer expiry, idle, noteExpiry, clipboardExpiry, totpTick;
    QLocalSocket *auth=nullptr;
    QByteArray authBuffer;
    QUrl authUrl;
    QString prompt,authMsg,authKind;
    bool refreshPending=true,statusPending=true;
    bool waitingNative=false,savedNative=false,readyNative=false,unlockedSession=false;
    bool existingSession=false,knowStatus=false,enabledKeyboard=false,availableCli=false;
    bool quickConfigured_=false,quickAvailable_=false,needsQuickProtection=false;

    void applyStatus(const QJsonObject &status) {
        if(!status.value("saved").isBool() || !status.value("ready").isBool() ||
           !status.value("unlocked").isBool() || !status.value("has_session").isBool() ||
           !status.value("keyboard_enabled").isBool() || !status.value("cli_available").isBool()) return;
        savedNative=status.value("saved").toBool();
        readyNative=status.value("ready").toBool();
        unlockedSession=status.value("unlocked").toBool();
        existingSession=status.value("has_session").toBool();
        enabledKeyboard=status.value("keyboard_enabled").toBool();
        availableCli=status.value("cli_available").toBool();
        quickConfigured_=status.value("quick_configured").toBool();
        quickAvailable_=status.value("quick_available").toBool();
        knowStatus=true;
    }

    static bool isMutation(const QString &kind) {
        return kind=="create-login" || kind=="create-note" || kind=="create-alias" || kind=="edit-login" || kind=="trash-login";
    }
    static QString socketPath() {
        return QString("/run/user/%1/passfish/backend.sock").arg(static_cast<unsigned long>(getuid()));
    }
    static bool approvedAuthUrl(const QUrl &url) {
        return url.isValid() && url.scheme()=="https" && url.host()=="account.proton.me" &&
               url.port(-1)==-1 && url.userInfo().isEmpty() && url.path()=="/desktop/login" &&
               url.query()=="app=pass" && url.fragment().startsWith("payload=") && url.fragment().size()>8;
    }
    void closeAuth() {
        authUrl.clear(); prompt.clear(); authMsg.clear(); waitingNative=false;
        authBuffer.fill(0); authBuffer.clear();
        if(!auth) return;
        QLocalSocket *p=auth; auth=nullptr;
        disconnect(p,nullptr,this,nullptr); p->abort(); p->deleteLater();
    }
    void authFailed(const QString &message) {
        closeAuth(); statusPending=true; unlockedSession=false; msg=message; emit changed();
    }
    void startAuth(const QString &kind) {
        if(busy() || QGuiApplication::applicationState()!=Qt::ApplicationActive) return;
        idle.stop();
        clearClipboard();
        suspend();
        refreshPending=false;
        authKind=kind;
        QLocalSocket *p=new QLocalSocket(this); auth=p;
        authMsg="Connecting to Passfish backend…"; msg.clear(); emit changed();
        connect(p,&QLocalSocket::connected,this,[this,p,kind](){
            if(auth!=p) return;
            const QJsonObject req{{"kind",kind}};
            p->write(QJsonDocument(req).toJson(QJsonDocument::Compact)+"\n");
            authMsg="Waiting for Proton Pass…"; emit changed();
        });
        connect(p,static_cast<void (QLocalSocket::*)(QLocalSocket::LocalSocketError)>(&QLocalSocket::error),this,
                [this,p](QLocalSocket::LocalSocketError error){
            if(auth==p && error!=QLocalSocket::PeerClosedError)
                authFailed("Backend unavailable. Start passfish-backend.service in the terminal.");
        });
        connect(p,&QLocalSocket::disconnected,this,[this,p](){
            if(auth==p) authFailed("Authentication ended unexpectedly. Try again or use the terminal recovery command.");
        });
        connect(p,&QLocalSocket::readyRead,this,[this,p,kind](){
            if(auth!=p) return;
            authBuffer.append(p->readAll());
            if(authBuffer.size()>65536){ authFailed("Unexpected authentication response."); return; }
            while(auth==p && authBuffer.contains('\n')){
                const int end=authBuffer.indexOf('\n');
                QByteArray line=authBuffer.left(end);
                authBuffer.remove(0,end+1);
                QJsonParseError err;
                const QJsonDocument doc=QJsonDocument::fromJson(line,&err);
                line.fill(0);
                if(err.error!=QJsonParseError::NoError || !doc.isObject()){
                    authFailed("Unexpected authentication response."); return;
                }
                const QJsonObject obj=doc.object();
                const QString event=obj.value("event").toString();
                if(event=="install" && kind=="gui-cli-install"){
                    waitingNative=true;
                    authMsg="Downloading and verifying Proton Pass CLI…";
                } else if(event=="native" && (kind=="gui-unlock" || kind=="gui-logout" ||
                   kind=="gui-native-backup" || kind=="gui-native-forget")) {
                    const QString operation=obj.value("value").toString();
                    if(operation!="restore" && operation!="backup" && operation!="forget"){
                        authFailed("Unexpected native security operation."); return;
                    }
                    prompt.clear(); authUrl.clear(); waitingNative=true;
                    authMsg=operation=="restore" ? "Restore session in the Sailfish security dialogue…" :
                        operation=="backup" ? "Choose and confirm a separate storage passphrase…" :
                        "Remove the saved key in the Sailfish security dialogue…";
                } else if(event=="native-end" && waitingNative){
                    waitingNative=false; authMsg="Continuing…";
                } else if(event=="url" && kind=="gui-login"){
                    const QUrl url=QUrl::fromEncoded(obj.value("value").toString().toUtf8(),QUrl::StrictMode);
                    if(!approvedAuthUrl(url)){ authFailed("Unexpected sign-in URL."); return; }
                    authUrl=url; authMsg="Open Proton sign-in to continue.";
                } else if(event=="prompt"){
                    const QString id=obj.value("value").toString();
                    authUrl.clear();
                    if(id=="extra-password" && kind=="gui-login") prompt="Proton Pass extra password";
                    else if(id=="lock-code" && (kind=="gui-unlock" || kind=="gui-create-lock")) prompt="Session lock code";
                    else if(id=="confirm-lock-code" && kind=="gui-create-lock") prompt="Confirm session lock code";
                    else { authFailed("Unexpected authentication prompt."); return; }
                    authMsg="Enter the requested code below.";
                } else if(event=="done"){
                    const bool ok=obj.value("ok").toBool();
                    applyStatus(obj.value("status").toObject());
                    closeAuth();
                    statusPending=true;
                    if(!ok){ msg=obj.value("error").toString("Authentication operation failed. Try again or use terminal recovery."); emit changed(); resume(); return; }
                    if(kind=="gui-cli-install"){ msg="Proton Pass CLI installed and verified."; }
                    else if(kind=="gui-logout"){ msg="Signed out."; }
                    else if(kind=="gui-create-lock"){ msg="Session lock created. Unlock to continue."; }
                    else if(kind=="gui-native-backup"){ msg="Session will be remembered across reboots."; refreshPending=true; }
                    else if(kind=="gui-native-forget"){ msg="Saved session backup removed."; refreshPending=true; }
                    else { msg="Authenticated."; refreshPending=true; }
                    emit changed(); resume(); return;
                } else { authFailed("Unexpected authentication response."); return; }
                emit changed();
            }
        });
        QTimer::singleShot(1400000,p,[this,p](){ if(auth==p) authFailed("Authentication timed out."); });
        p->connectToServer(socketPath());
    }

    static bool contains(const QVariantList &list,const QString &key,const QString &val) {
        if(val.isEmpty()) return false;
        for (const QVariant &entry : list)
            if(entry.toMap().value(key).toString()==val) return true;
        return false;
    }
    void resetBuffer() { buffer.fill(0); buffer.clear(); }
    void cancel() {
        resetBuffer();
        if(!active) return;
        QLocalSocket *p=active; active=nullptr;
        disconnect(p,nullptr,this,nullptr);
        p->abort(); p->deleteLater();
    }
    void fail(QLocalSocket *p, const QString &message) {
        if(active!=p) return;
        cancel(); idle.stop(); clearClipboard(); suspend(); msg=message; emit changed();
    }
    void run(const QString &kind, const QJsonObject &fields=QJsonObject()) {
        cancel();
        if(QGuiApplication::applicationState()!=Qt::ApplicationActive) {
            msg="Return to Passfish and refresh."; emit changed(); return;
        }
        QJsonObject req{{"kind",kind}};
        if(kind=="quick-setup") { req.insert("pin",fields.value("pin")); req.insert("code",fields.value("code")); }
        if(kind=="quick-unlock") req.insert("pin",fields.value("pin"));
        if(kind=="items" || kind=="detail" || kind=="reveal" || kind=="reveal-note" || kind=="totp" || isMutation(kind)) req.insert("share",selectedShare);
        if(kind=="detail" || kind=="reveal" || kind=="reveal-note" || kind=="totp" || kind=="edit-login" || kind=="trash-login") req.insert("item",selectedItem);
        if(kind=="create-login" || kind=="create-note" || kind=="create-alias" || kind=="edit-login" || kind=="generate") req.insert("fields",fields);
        QByteArray request=QJsonDocument(req).toJson(QJsonDocument::Compact)+"\n";
        if(request.size()>32768){ request.fill(0); msg="Login data is too large."; emit changed(); return; }
        QLocalSocket *p=new QLocalSocket(this);
        active=p; task=kind;
        if(kind!="native-status-ui") msg="Contacting Passfish backend…";
        emit changed();
        connect(p,&QLocalSocket::connected,this,[this,p,request,kind]() mutable {
            if(active==p && (kind=="quick-setup" || kind=="quick-unlock") && !passfishTrustedQuickService(p)) {
                request.fill(0); request.clear();
                fail(p,"Quick access service could not be verified. Use the session lock code.");
                return;
            }
            if(active==p) p->write(request);
            request.fill(0); request.clear();
        });
        connect(p,static_cast<void (QLocalSocket::*)(QLocalSocket::LocalSocketError)>(&QLocalSocket::error),this,
                [this,p](QLocalSocket::LocalSocketError){
            fail(p,"Backend unavailable. Start passfish-backend.service and sign in from the terminal.");
        });
        connect(p,&QLocalSocket::disconnected,this,[this,p](){
            if(active==p) fail(p,writing() ? "Write outcome unknown. Refresh before retrying." : "Backend disconnected before replying.");
        });
        connect(p,&QLocalSocket::readyRead,this,[this,p,kind](){
            if(active!=p) return;
            buffer.append(p->readAll());
            if(buffer.size()>8*1024*1024){ fail(p,"Backend response too large."); return; }
            if(!buffer.contains('\n')) return;
            QJsonParseError err;
            const QJsonDocument doc=QJsonDocument::fromJson(buffer,&err);
            cancel();
            if(err.error!=QJsonParseError::NoError || !doc.isObject()) {
                msg="Unexpected backend response."; emit changed(); return;
            }
            const QJsonObject envelope=doc.object();
            if(!envelope.value("ok").toBool()){
                unlockedSession=false; idle.stop(); clearClipboard(); suspend(); msg=envelope.value("error").toString("Backend request failed."); emit changed(); return;
            }
            if(kind=="quick-setup" || kind=="quick-unlock" || kind=="quick-disable" || kind=="quick-protect") {
                if(kind=="quick-unlock" || kind=="quick-setup") { unlockedSession=true; needsQuickProtection=false; refreshPending=true; }
                if(kind=="quick-disable") { quickConfigured_=false; quickAvailable_=false; needsQuickProtection=false; }
                statusPending=true; msg=kind=="quick-setup" ? "Quick access enabled for this session." : QString();
                emit changed(); resume(); return;
            }
            if(kind=="native-status-ui"){
                applyStatus(envelope.value("data").toObject());
                const bool refresh=refreshPending; refreshPending=false; statusPending=false;
                emit changed();
                if(refresh && unlockedSession && QGuiApplication::applicationState()==Qt::ApplicationActive)
                    loadVaults();
                return;
            }
            if(kind=="lock"){ unlockedSession=false; msg="Session locked. Select Unlock session to continue."; emit changed(); return; }
            if(kind=="kbd-enable"){
                enabledKeyboard=true; unlockedSession=false;
                idle.stop(); clearClipboard(); suspend();
                msg="Keyboard access enabled for this backend session. Unlock with your existing session code.";
                emit changed(); return;
            }
            if(kind=="kbd-disable"){
                enabledKeyboard=false;
                msg="Keyboard access disabled."; emit changed(); return;
            }
            if(kind=="create-alias"){
                // Keep the current form (including any unsaved login) intact.
                // Refresh the item list only when leaving the alias/login form.
                const QString address=envelope.value("data").toObject().value("alias").toString();
                if(vaultSelected() && QGuiApplication::applicationState()==Qt::ApplicationActive)
                    lastAlias=address;
                msg=address.isEmpty() ? "Alias request completed; refresh the vault before retrying." : "Alias created. It is saved separately in this vault.";
                idle.start(300000);
                emit changed();
                if(!lastAlias.isEmpty()) emit aliasCreated(lastAlias);
                emit mutationSucceeded(kind);
                return;
            }
            if(isMutation(kind)){
                const QString share=selectedShare;
                lastAlias.clear();
                dd.clear(); ii.clear(); selectedItem.clear(); hidePassword(); hideNote(); hideTotp();
                msg=kind=="trash-login" ? "Login moved to trash." : (kind=="create-note" ? "Note saved." : "Login saved.");
                emit changed();
                emit mutationSucceeded(kind);
                if(!share.isEmpty() && QGuiApplication::applicationState()==Qt::ApplicationActive)
                    loadItems(share);
                return;
            }
            const QJsonObject root=envelope.value("data").toObject();
            bool ok=true;
            if(kind=="generate"){
                QString value=root.value("value").toString();
                ok=!value.isEmpty() && value.size()<=512;
                if(ok && QGuiApplication::applicationState()==Qt::ApplicationActive) emit passwordGenerated(value);
                value.clear();
            } else if(kind=="vaults"){
                if(!root.value("vaults").isArray()) ok=false;
                else for(const QJsonValue &v : root.value("vaults").toArray()) {
                    auto o=v.toObject(); QString id=o.value("share_id").toString();
                    if(!id.isEmpty()) vv.append(QVariantMap{{"name",o.value("name").toString()},{"shareId",id}});
                }
            } else if(kind=="items"){
                if(!root.value("items").isArray()) ok=false;
                else for(const QJsonValue &v : root.value("items").toArray()) {
                    auto o=v.toObject(); QString id=o.value("id").toString();
                    if(!id.isEmpty() && o.value("share_id").toString()==selectedShare)
                        ii.append(QVariantMap{{"id",id},{"title",o.value("title").toString()},{"type",o.value("item_type").toString()}});
                }
            } else {
                auto item=root.value("item").toObject();
                auto outer=item.value("content").toObject();
                auto login=outer.value("content").toObject().value("Login").toObject();
                if(item.value("id").toString()!=selectedItem ||
                   item.value("share_id").toString()!=selectedShare || outer.isEmpty()) ok=false;
                else if(kind=="detail"){
                    QStringList urls;
                    for(const QJsonValue &u : login.value("urls").toArray()) if(u.isString()) urls.append(u.toString());
                    dd={{"title",outer.value("title").toString()},{"username",login.value("username").toString()},
                        {"email",login.value("email").toString()},{"urls",urls.join("\n")},
                        {"isLogin",outer.value("is_login").toBool()},{"isNote",outer.value("is_note").toBool()},
                        {"isAlias",outer.value("is_alias").toBool()},{"aliasEmail",outer.value("alias_email").toString()},
                        {"hasTotp",outer.value("has_totp").toBool()}};
                } else if(kind=="reveal"){
                    pw=login.value("password").toString();
                    if(pw.isEmpty()) ok=false; else expiry.start(15000);
                } else if(kind=="reveal-note"){
                    ok=outer.value("note").isString();
                    if(ok){ noteText=outer.value("note").toString(); showingNote=true; noteExpiry.start(30000); }
                } else if(kind=="totp"){
                    const QJsonObject value=outer.value("totp").toObject();
                    code=value.value("code").toString();
                    totpDeadline=qint64(value.value("expires_ms").toDouble());
                    ok=showTotp && (code.size()==6 || code.size()==8) && totpDeadline>0;
                    if(ok && totpRemaining()==0) code.clear();
                }
            }
            if(ok && kind!="totp") { unlockedSession=true; idle.start(300000); }
            else if(!ok) { clearClipboard(); suspend(); }
            msg=ok?QString():QString("Unexpected or unsupported item response."); emit changed();
        });
        QTimer::singleShot(isMutation(kind) ? 60000 : 30000,p,[this,p](){ if(active==p) fail(p,writing() ? "Write outcome unknown. Refresh before retrying." : "Request timed out."); });
        p->connectToServer(socketPath());
    }
};

// Terminal-only bootstrap to the same backend. The official CLI retains
// interactive control through its PTY; nothing is passed as a credential argument.
static volatile sig_atomic_t interrupted=0;
static void onInterrupt(int) { interrupted=1; }
static bool writeAll(int fd,const char *b, size_t size,bool socketOutput) {
    while(size>0){
        ssize_t n=socketOutput ? send(fd,b,size,MSG_NOSIGNAL) : write(fd,b,size);
        if(n<0 && errno==EINTR && !interrupted) continue;
        if(n<=0) return false;
        b+=n; size-=size_t(n);
    }
    return true;
}
static int terminalCommand(const char *kind) {
    if(!isatty(STDIN_FILENO) || !isatty(STDOUT_FILENO)){
        std::fputs("Use an interactive terminal.\n",stderr); return 1;
    }
    int fd=socket(AF_UNIX,SOCK_STREAM,0);
    if(fd<0) return 1;
    sockaddr_un addr; std::memset(&addr,0,sizeof(addr)); addr.sun_family=AF_UNIX;
    std::snprintf(addr.sun_path,sizeof(addr.sun_path),"/run/user/%lu/passfish/backend.sock",
                  static_cast<unsigned long>(getuid()));
    if(::connect(fd,reinterpret_cast<sockaddr *>(&addr),sizeof(addr))<0){
        std::fputs("Start passfish-backend.service first.\n",stderr); close(fd); return 1;
    }
    char request[96];
    const int requestSize=std::snprintf(request,sizeof(request),"{\"kind\":\"%s\"}\n",kind);
    if(requestSize<0 || requestSize>=int(sizeof(request)) ||
        !writeAll(fd,request,size_t(requestSize),true)){ close(fd); return 1; }
    struct termios previous,hidden;
    if(tcgetattr(STDIN_FILENO,&previous)!=0){ close(fd); return 1; }
    hidden=previous; hidden.c_lflag &= ~ECHO;
    if(tcsetattr(STDIN_FILENO,TCSANOW,&hidden)!=0){ close(fd); return 1; }
    struct sigaction sa; std::memset(&sa,0,sizeof(sa)); sa.sa_handler=onInterrupt;
    sigemptyset(&sa.sa_mask);
    sigaction(SIGINT,&sa,nullptr); sigaction(SIGTERM,&sa,nullptr); sigaction(SIGHUP,&sa,nullptr);
    char buf[4096];
    while(!interrupted){
        pollfd fds[2]={{fd,POLLIN,0},{STDIN_FILENO,POLLIN,0}};
        int ret=poll(fds,2,-1);
        if(ret<0){ if(errno==EINTR && !interrupted) continue; break; }
        if(fds[0].revents&POLLIN){
            ssize_t n=read(fd,buf,sizeof(buf));
            if(n<=0 || !writeAll(STDOUT_FILENO,buf,size_t(n),false)) break;
        } else if(fds[0].revents&(POLLHUP|POLLERR|POLLNVAL)) break;
        if(fds[1].revents&POLLIN){
            ssize_t n=read(STDIN_FILENO,buf,sizeof(buf));
            if(n<=0 || !writeAll(fd,buf,size_t(n),true)) break;
            std::memset(buf,0,sizeof(buf));
        } else if(fds[1].revents&(POLLHUP|POLLERR|POLLNVAL)) break;
    }
    std::memset(buf,0,sizeof(buf));
    tcsetattr(STDIN_FILENO,TCSANOW,&previous);
    close(fd);
    return interrupted?1:0;
}

// Session-bus bridge. The only client allowed to request data is the
// root-owned stock Maliit server running as the same normal user.
class KeyboardBridge : public QObject, protected QDBusContext {
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface","org.passfish.Keyboard1")
public:
    explicit KeyboardBridge(QObject *parent=nullptr):QObject(parent){}
public slots:
    Q_SCRIPTABLE QString Request(const QString &request) {
        if(!trustedCaller()) return error("Keyboard caller was not authorised.");
        QByteArray bytes=request.toUtf8();
        if(bytes.size()>4096) return error("Invalid keyboard request.");
        QJsonParseError parse;
        const QJsonDocument doc=QJsonDocument::fromJson(bytes,&parse);
        bytes.fill(0); bytes.clear();
        if(parse.error!=QJsonParseError::NoError || !doc.isObject()) return error("Invalid keyboard request.");
        const QJsonObject obj=doc.object();
        const QString kind=obj.value("kind").toString();
        // The bridge cannot enable itself, launch authentication, edit or export.
        if(kind!="kbd-status" && kind!="kbd-vaults" && kind!="kbd-items" &&
           kind!="kbd-field" && kind!="kbd-unlock" && kind!="kbd-recent" && kind!="kbd-site" && kind!="kbd-match-site") return error("Unsupported keyboard request.");
        QLocalSocket socket;
        socket.connectToServer(QString("/run/user/%1/passfish/backend.sock").arg(static_cast<unsigned long>(getuid())));
        if(!socket.waitForConnected(2000)) return error("Start Passfish backend first.");
        QByteArray wire=QJsonDocument(obj).toJson(QJsonDocument::Compact)+"\n";
        const qint64 written=socket.write(wire);
        const bool all=written==wire.size();
        wire.fill(0); wire.clear();
        if(!all || (socket.bytesToWrite()>0 && !socket.waitForBytesWritten(2000)))
            return error("Keyboard request failed.");
        QElapsedTimer timer; timer.start();
        QByteArray reply;
        while(timer.elapsed()<56000){
            if(socket.bytesAvailable()>0) reply.append(socket.readAll());
            if(reply.size()>8*1024*1024){ reply.fill(0); return error("Keyboard reply too large."); }
            if(reply.contains('\n')){
                QString result=QString::fromUtf8(reply.left(reply.indexOf('\n')));
                reply.fill(0); reply.clear(); return result;
            }
            if(socket.state()==QLocalSocket::UnconnectedState) break;
            socket.waitForReadyRead(250);
        }
        reply.fill(0); return error("Keyboard request timed out or was interrupted.");
    }
private:
    static QString error(const char *message) {
        return QString::fromUtf8(QJsonDocument(QJsonObject{{"ok",false},{"error",QString::fromUtf8(message)}}).toJson(QJsonDocument::Compact));
    }
    bool trustedCaller() const {
        if(!calledFromDBus()) return false;
        const QString sender=message().service();
        if(!sender.startsWith(":")) return false;
        QDBusConnectionInterface *iface=QDBusConnection::sessionBus().interface();
        if(!iface) return false;
        const QDBusReply<uint> uid=iface->serviceUid(sender);
        const QDBusReply<uint> pid=iface->servicePid(sender);
        if(!uid.isValid() || !pid.isValid() || uid.value()!=getuid() || pid.value()==0) return false;
        const QByteArray proc=QByteArray("/proc/")+QByteArray::number(pid.value())+"/exe";
        char path[4096]; ssize_t n=readlink(proc.constData(),path,sizeof(path)-1);
        if(n<=0 || n>=ssize_t(sizeof(path)-1)) return false;
        path[n]=0;
        // Sailfish can run /usr/bin/maliit-server inside the Qt5 booster.
        // Do not trust invoker, a generic booster, or the process title alone.
        const bool direct=std::strcmp(path,"/usr/bin/maliit-server")==0 ||
            std::strcmp(path,"/usr/libexec/maliit-server")==0 ||
            std::strcmp(path,"/usr/lib64/maliit/maliit-server")==0;
        const bool boosted=std::strcmp(path,"/usr/libexec/mapplauncherd/booster-qt5")==0;
        if(!direct && !boosted) return false;
        struct stat installed,actual;
        if(stat(path,&installed)!=0 || stat(proc.constData(),&actual)!=0 ||
           !KeyboardCaller::trustedFile(installed) ||
           installed.st_dev!=actual.st_dev || installed.st_ino!=actual.st_ino)
            return false;
        if(direct) return true;
        const QByteArray procDir=QByteArray("/proc/")+QByteArray::number(pid.value());
        QFile cmd(QString::fromLatin1(procDir+"/cmdline"));
        if(!cmd.open(QIODevice::ReadOnly)) return false;
        const QByteArray title=cmd.read(4097);
        if(title.size()>4096 || !KeyboardCaller::isMaliitCommand(
                std::string(title.constData(),static_cast<size_t>(title.size())))) return false;
        struct stat server;
        if(stat("/usr/bin/maliit-server",&server)!=0 || !KeyboardCaller::trustedFile(server))
            return false;
        QFile maps(QString::fromLatin1(procDir+"/maps"));
        if(!maps.open(QIODevice::ReadOnly)) return false;
        // Bounded read; no credentials, process maps or argument text are logged.
        qint64 total=0;
        while(total<2*1024*1024) {
            const QByteArray line=maps.readLine(8192);
            if(line.isEmpty() || !line.endsWith('\n')) break;
            total+=line.size();
            if(KeyboardCaller::isMaliitMapping(
                    std::string(line.constData(),static_cast<size_t>(line.size()-1)),server))
                return true;
        }
        return false;
    }
};

static int keyboardBridgeMain(int argc,char *argv[]) {
    QCoreApplication app(argc,argv);
    struct rlimit limit={0,0};
    if(setrlimit(RLIMIT_CORE,&limit)!=0 || getuid()==0) return 1;
    KeyboardBridge bridge;
    QDBusConnection bus=QDBusConnection::sessionBus();
    if(!bus.isConnected() ||
       !bus.registerObject("/org/passfish/Keyboard",&bridge,QDBusConnection::ExportScriptableSlots) ||
       !bus.registerService("org.passfish.Keyboard")) return 1;
    return app.exec();
}

int main(int argc,char *argv[]) {
    if(argc==2){
        if(std::strcmp(argv[1],"--native-proton-key-helper")==0) return nativeKeyMain(argc,argv);
        if(std::strcmp(argv[1],"--service-native-key-status")==0) return terminalCommand("native-key-status");
        if(std::strcmp(argv[1],"--service-native-key-backup")==0) return terminalCommand("native-key-backup");
        if(std::strcmp(argv[1],"--service-native-key-restore")==0) return terminalCommand("native-key-restore");
        if(std::strcmp(argv[1],"--service-native-key-forget")==0) return terminalCommand("native-key-forget");
#ifdef PASSFISH_DEVELOPMENT_PROBES
        if(std::strcmp(argv[1],"--native-service-collection-probe")==0) return secureStableProbeMain(argc,argv,true);
        if(std::strcmp(argv[1],"--service-keyring-check")==0) return terminalCommand("keyring-check");
        if(std::strcmp(argv[1],"--service-storage-probe-write")==0) return terminalCommand("storage-probe-write");
        if(std::strcmp(argv[1],"--service-storage-probe-read")==0) return terminalCommand("storage-probe-read");
        if(std::strcmp(argv[1],"--service-storage-probe-delete")==0) return terminalCommand("storage-probe-delete");
        if(std::strcmp(argv[1],"--native-collection-probe")==0) return secureStableProbeMain(argc,argv);
        if(std::strcmp(argv[1],"--native-storage-probe-write")==0) return secureProbeMain(argc,argv,"write");
        if(std::strcmp(argv[1],"--native-storage-probe-read")==0) return secureProbeMain(argc,argv,"read");
        if(std::strcmp(argv[1],"--native-storage-probe-delete")==0) return secureProbeMain(argc,argv,"delete");
        if(std::strcmp(argv[1],"--native-collection-probe-write")==0) return secureProbeMain(argc,argv,"write",true);
        if(std::strcmp(argv[1],"--native-collection-probe-read")==0) return secureProbeMain(argc,argv,"read",true);
        if(std::strcmp(argv[1],"--native-collection-probe-delete")==0) return secureProbeMain(argc,argv,"delete",true);
#endif
        if(std::strcmp(argv[1],"--keyboard-bridge")==0) return keyboardBridgeMain(argc,argv);
        if(std::strcmp(argv[1],"--service-login")==0) return terminalCommand("login");
        if(std::strcmp(argv[1],"--service-unlock")==0) return terminalCommand("unlock");
        if(std::strcmp(argv[1],"--service-create-lock")==0) return terminalCommand("create-lock");
        if(std::strcmp(argv[1],"--service-logout")==0) return terminalCommand("logout");
    }
    QScopedPointer<QGuiApplication> app(SailfishApp::application(argc,argv));
    QCoreApplication::setApplicationName("harbour-passfish");
    QCoreApplication::setApplicationVersion(QString::fromLatin1(PASSFISH_VERSION));
    QScopedPointer<QQuickView> view(SailfishApp::createView());
    PassBackend backend;
    QObject::connect(app.data(),&QGuiApplication::applicationStateChanged,&backend,
                     [&backend](Qt::ApplicationState state){ if(state!=Qt::ApplicationActive) { backend.suspend(); backend.backgrounded(); } else backend.resume(); });
    view->rootContext()->setContextProperty("passBackend",&backend);
    view->setSource(SailfishApp::pathTo("qml/harbour-passfish.qml"));
    view->show();
    QTimer::singleShot(250,&backend,[&backend](){ backend.resume(); });
    return app->exec();
}
#include "main.moc"
