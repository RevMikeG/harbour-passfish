#include "quickidentity.h"
#include <QByteArray>
#include <QDBusConnection>
#include <QDBusArgument>
#include <QDBusMetaType>
#include <QDBusMessage>
#include <QDBusObjectPath>
#include <QDBusVariant>
#include <QFile>
#include <QLocalSocket>
#include <QStringList>
#include <QVariant>
#include <fcntl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

namespace {
const char unitPath[] = "/usr/lib/systemd/user/passfish-backend.service";
const char unitExpected[] =
    "[Unit]\n"
    "Description=Passfish background service\n"
    "[Service]\n"
    "Type=simple\n"
    "ExecStart=/usr/bin/python3 -I /usr/share/harbour-passfish/backend/service.py\n"
    "UnsetEnvironment=LD_PRELOAD LD_LIBRARY_PATH LD_AUDIT LD_DEBUG PYTHONPATH PYTHONHOME PYTHONSTARTUP PYTHONINSPECT QT_PLUGIN_PATH QT_QPA_PLATFORM_PLUGIN_PATH QT_QPA_PLATFORMTHEME QT_QPA_GENERIC_PLUGINS QML2_IMPORT_PATH QML_IMPORT_PATH\n"
    "Restart=no\n"
    "UMask=0077\n"
    "LimitCORE=0\n"
    "[Install]\n"
    "WantedBy=default.target\n";
bool trustedUnitFile() {
    const int fd = ::open(unitPath, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return false;
    struct stat st;
    if (::fstat(fd, &st) != 0 || !S_ISREG(st.st_mode) || st.st_uid != 0 ||
        (st.st_mode & 0022) || st.st_size != static_cast<off_t>(sizeof(unitExpected) - 1)) {
        ::close(fd); return false;
    }
    QFile file;
    if (!file.open(fd, QIODevice::ReadOnly, QFileDevice::AutoCloseHandle)) { ::close(fd); return false; }
    const QByteArray data = file.readAll();
    return file.error() == QFileDevice::NoError && data == QByteArray(unitExpected, sizeof(unitExpected) - 1);
}
QString trustedManagerOwner(const QDBusConnection &bus) {
    QDBusMessage request = QDBusMessage::createMethodCall(
        "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetNameOwner");
    request << QStringLiteral("org.freedesktop.systemd1");
    QDBusMessage response = bus.call(request, QDBus::Block, 2000);
    if (response.type() != QDBusMessage::ReplyMessage || response.arguments().size() != 1) return QString();
    const QString owner = response.arguments().at(0).toString();
    if (!owner.startsWith(QLatin1Char(':'))) return QString();
    request = QDBusMessage::createMethodCall(
        "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetConnectionUnixProcessID");
    request << owner;
    response = bus.call(request, QDBus::Block, 2000);
    if (response.type() != QDBusMessage::ReplyMessage || response.arguments().size() != 1) return QString();
    const uint pid = response.arguments().at(0).toUInt();
    if (!pid) return QString();
    request = QDBusMessage::createMethodCall(
        "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetConnectionUnixUser");
    request << owner;
    response = bus.call(request, QDBus::Block, 2000);
    if (response.type() != QDBusMessage::ReplyMessage || response.arguments().size() != 1 ||
        response.arguments().at(0).toUInt() != getuid()) return QString();
    const QByteArray proc = QByteArray("/proc/") + QByteArray::number(pid) + "/exe";
    struct stat running;
    if (::stat(proc.constData(), &running) != 0) return QString();
    const char *const candidates[] = {"/usr/lib/systemd/systemd", "/usr/bin/systemd", "/lib/systemd/systemd"};
    for (const char *candidate : candidates) {
        struct stat installed;
        if (::stat(candidate, &installed) == 0 && S_ISREG(installed.st_mode) && installed.st_uid == 0 &&
            !(installed.st_mode & 0022) && installed.st_dev == running.st_dev && installed.st_ino == running.st_ino)
            return owner;
    }
    return QString();
}
QVariant property(const QDBusConnection &bus, const QString &owner, const QString &path, const QString &interface, const QString &name) {
    QDBusMessage req = QDBusMessage::createMethodCall(owner, path,
                                                      "org.freedesktop.DBus.Properties", "Get");
    req << interface << name;
    const QDBusMessage response = bus.call(req, QDBus::Block, 2000);
    if (response.type() != QDBusMessage::ReplyMessage || response.arguments().size() != 1) return QVariant();
    return response.arguments().at(0).value<QDBusVariant>().variant();
}
}
bool passfishTrustedQuickService(QLocalSocket *socket) {
    if (!socket || !trustedUnitFile()) return false;
    struct ucred peer;
    socklen_t len = sizeof(peer);
    if (::getsockopt(int(socket->socketDescriptor()), SOL_SOCKET, SO_PEERCRED, &peer, &len) != 0 ||
        len != sizeof(peer) || peer.uid != getuid() || peer.pid <= 0) return false;
    QDBusConnection bus = QDBusConnection::sessionBus();
    if (!bus.isConnected()) return false;
    const QString owner = trustedManagerOwner(bus);
    if (owner.isEmpty()) return false;
    QDBusMessage req = QDBusMessage::createMethodCall(owner, "/org/freedesktop/systemd1",
                                                      "org.freedesktop.systemd1.Manager", "GetUnit");
    req << QStringLiteral("passfish-backend.service");
    const QDBusMessage response = bus.call(req, QDBus::Block, 2000);
    if (response.type() != QDBusMessage::ReplyMessage || response.arguments().size() != 1 ||
        !response.arguments().at(0).canConvert<QDBusObjectPath>()) return false;
    const QString path = response.arguments().at(0).value<QDBusObjectPath>().path();
    if (path.isEmpty()) return false;
    const QString unit = QStringLiteral("org.freedesktop.systemd1.Unit");
    const QString service = QStringLiteral("org.freedesktop.systemd1.Service");
    const QVariant mainPid = property(bus, owner, path, service, QStringLiteral("MainPID"));
    const QVariant fragment = property(bus, owner, path, unit, QStringLiteral("FragmentPath"));
    const QVariant load = property(bus, owner, path, unit, QStringLiteral("LoadState"));
    const QVariant active = property(bus, owner, path, unit, QStringLiteral("ActiveState"));
    const QVariant reload = property(bus, owner, path, unit, QStringLiteral("NeedDaemonReload"));
    const QVariant dropins = property(bus, owner, path, unit, QStringLiteral("DropInPaths"));
    if (!mainPid.isValid() || !fragment.isValid() || !load.isValid() || !active.isValid() ||
        !reload.isValid() || !dropins.isValid()) return false;
    QStringList overrides;
    if (dropins.userType() == qMetaTypeId<QDBusArgument>())
        overrides = qdbus_cast<QStringList>(dropins.value<QDBusArgument>());
    else if (dropins.canConvert<QStringList>())
        overrides = dropins.toStringList();
    else
        return false;
    return mainPid.toUInt() == static_cast<uint>(peer.pid) && fragment.toString() == QString::fromLatin1(unitPath) &&
        load.toString() == QStringLiteral("loaded") && active.toString() == QStringLiteral("active") &&
        !reload.toBool() && overrides.isEmpty();
}
