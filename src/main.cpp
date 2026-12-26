#include <sailfishapp.h>
#include <QGuiApplication>
#include <QQuickView>
#include <QQmlContext>
#include <QProcess>
#include <QProcessEnvironment>
#include <QFileInfo>
#include <QDir>
#include <QJsonDocument>
#include <QJsonArray>
#include <QJsonObject>
#include <QTimer>
#include <QVariant>
#include <QCoreApplication>
#include <QScopedPointer>

class PassBackend : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantList vaults READ vaults NOTIFY changed)
    Q_PROPERTY(QVariantList items READ items NOTIFY changed)
    Q_PROPERTY(QVariantMap detail READ detail NOTIFY changed)
    Q_PROPERTY(QString password READ password NOTIFY changed)
    Q_PROPERTY(QString message READ message NOTIFY changed)
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
public:
    explicit PassBackend(QObject *parent=nullptr) : QObject(parent) {
        expiry.setSingleShot(true);
        connect(&expiry, &QTimer::timeout, this, &PassBackend::hidePassword);
    }
    QVariantList vaults() const { return vv; }
    QVariantList items() const { return ii; }
    QVariantMap detail() const { return dd; }
    QString password() const { return pw; }
    QString message() const { return msg; }
    bool busy() const { return active != nullptr; }

    Q_INVOKABLE void loadVaults() {
        cancel();
        vv.clear(); ii.clear(); dd.clear(); hidePassword();
        selectedShare.clear(); selectedItem.clear();
        run("vaults", {"vault","list","--output","json"});
    }
    Q_INVOKABLE void loadItems(const QString &share) {
        if (!contains(vv,"shareId",share)) return;
        cancel();
        ii.clear(); dd.clear(); hidePassword();
        selectedShare=share; selectedItem.clear();
        run("items", {"item","list","--share-id",share,"--filter-state","active","--output","json"});
    }
    Q_INVOKABLE void loadDetail(const QString &id) {
        if (!contains(ii,"id",id) || selectedShare.isEmpty()) return;
        cancel(); dd.clear(); hidePassword(); selectedItem=id;
        run("detail", detailArgs());
    }
    Q_INVOKABLE void revealPassword() {
        if (selectedShare.isEmpty() || selectedItem.isEmpty() || dd.isEmpty() || busy()) return;
        hidePassword();
        run("reveal", detailArgs());
    }
    Q_INVOKABLE void hidePassword() {
        expiry.stop(); pw.clear();
        if (active && task == "reveal") cancel();
        emit changed();
    }
    Q_INVOKABLE void clearDetail() {
        cancel(); hidePassword(); dd.clear(); selectedItem.clear(); emit changed();
    }
    Q_INVOKABLE void suspend() {
        cancel(); hidePassword(); dd.clear(); ii.clear(); vv.clear();
        selectedShare.clear(); selectedItem.clear();
        msg="For privacy, refresh the vault list when you return."; emit changed();
    }
    Q_INVOKABLE void lockSession() {
        suspend();
        run("lock", {"session","lock"});
    }

signals:
    void changed();

private:
    QVariantList vv,ii;
    QVariantMap dd;
    QString pw,msg,selectedShare,selectedItem,task;
    QProcess *active=nullptr;
    QTimer expiry;

    static bool contains(const QVariantList &list,const QString &key,const QString &val) {
        if(val.isEmpty()) return false;
        for (const QVariant &entry : list)
            if(entry.toMap().value(key).toString()==val) return true;
        return false;
    }
    QStringList detailArgs() const {
        return {"item","view","--share-id",selectedShare,"--item-id",selectedItem,"--output","json"};
    }
    void cancel() {
        if(!active) return;
        QProcess *p=active; active=nullptr;
        disconnect(p,nullptr,this,nullptr);
        p->kill(); p->deleteLater();
    }
    void fail(QProcess *p, const QString &message) {
        if(active!=p) return;
        active=nullptr;
        disconnect(p,nullptr,this,nullptr);
        if(p->state()!=QProcess::NotRunning) p->kill();
        p->deleteLater(); msg=message; emit changed();
    }
    void run(const QString &kind,const QStringList &args) {
        cancel();
        const QString base=QDir::homePath()+"/protonpass-test";
        const QString binary=base+"/bin/pass-cli";
        if(!QFileInfo(binary).isExecutable() || !QFileInfo(base+"/session").isDir()) {
            msg="Verified CLI or development session is missing. Complete terminal setup first."; emit changed(); return;
        }
        if(QGuiApplication::applicationState()!=Qt::ApplicationActive) {
            msg="Return to Passfish and refresh."; emit changed(); return;
        }
        QProcessEnvironment env=QProcessEnvironment::systemEnvironment();
        for(const QString &key : env.keys()) if(key.startsWith("PROTON_PASS_")) env.remove(key);
        env.insert("PROTON_PASS_SESSION_DIR",base+"/session");
        env.insert("PROTON_PASS_KEY_PROVIDER","keyring");
        env.insert("PROTON_PASS_LINUX_KEYRING","kernel");
        env.insert("PROTON_PASS_NO_UPDATE_CHECK","1");
        QProcess *p=new QProcess(this);
        active=p; task=kind;
        p->setProcessEnvironment(env);
        p->setWorkingDirectory(base);
        p->setProgram(binary);
        p->setArguments(args);
        p->setStandardInputFile(QProcess::nullDevice());
        msg="Contacting Proton Pass…"; emit changed();
        connect(p,&QProcess::errorOccurred,this,[this,p](QProcess::ProcessError){
            fail(p,"Could not execute Pass CLI. Check the terminal session.");
        });
        connect(p,static_cast<void (QProcess::*)(int, QProcess::ExitStatus)>(&QProcess::finished),this,
                [this,p,kind](int code,QProcess::ExitStatus status){
            if(active!=p) return;
            if(code!=0 || status!=QProcess::NormalExit) {
                fail(p,"Request failed. Check whether your development session is locked or expired.");
                return;
            }
            QByteArray bytes=p->readAllStandardOutput();
            active=nullptr; p->deleteLater();
            if(kind=="lock"){ msg="Session locked. Unlock in the terminal, then refresh."; emit changed(); return; }
            QJsonParseError err;
            const QJsonDocument doc=QJsonDocument::fromJson(bytes,&err);
            bytes.fill(0); bytes.clear();
            if(err.error!=QJsonParseError::NoError || !doc.isObject()) {
                msg="Unexpected CLI response. No data was displayed."; emit changed(); return;
            }
            const QJsonObject root=doc.object();
            bool ok=true;
            if(kind=="vaults"){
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
                        {"email",login.value("email").toString()},{"urls",urls.join("\n")},{"isLogin",!login.isEmpty()}};
                } else if(kind=="reveal"){
                    pw=login.value("password").toString();
                    if(pw.isEmpty()) ok=false; else expiry.start(15000);
                }
            }
            msg=ok?QString():QString("Unexpected or unsupported item response."); emit changed();
        });
        QTimer::singleShot(30000,p,[this,p](){ if(active==p) fail(p,"Request timed out."); });
        p->start();
    }
};

int main(int argc,char *argv[]) {
    QScopedPointer<QGuiApplication> app(SailfishApp::application(argc,argv));
    QCoreApplication::setApplicationName("harbour-passfish");
    QScopedPointer<QQuickView> view(SailfishApp::createView());
    PassBackend backend;
    QObject::connect(app.data(),&QGuiApplication::applicationStateChanged,&backend,
                     [&backend](Qt::ApplicationState state){ if(state!=Qt::ApplicationActive) backend.suspend(); });
    view->rootContext()->setContextProperty("passBackend",&backend);
    view->setSource(SailfishApp::pathTo("qml/harbour-passfish.qml"));
    view->show();
    return app->exec();
}
#include "main.moc"
