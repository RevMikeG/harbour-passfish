#include "../src/quickidentity.h"
#include <QCoreApplication>
#include <QEventLoop>
#include <QLocalServer>
#include <QLocalSocket>
#include <QTemporaryDir>
#include <QTimer>
#include <cassert>
#include <iostream>

int main(int argc, char **argv) {
    QCoreApplication app(argc, argv);
    QTemporaryDir temp;
    assert(temp.isValid());
    QLocalServer impostor;
    assert(impostor.listen(temp.path() + "/fake.sock"));
    QLocalSocket socket;
    QEventLoop loop;
    bool rejected = false;
    QObject::connect(&socket, &QLocalSocket::connected, [&]() {
        rejected = !passfishTrustedQuickService(&socket);
        loop.quit();
    });
    QTimer::singleShot(5000, &loop, &QEventLoop::quit);
    socket.connectToServer(temp.path() + "/fake.sock");
    loop.exec();
    assert(rejected);
    std::cout << "Untrusted quick service rejected" << std::endl;
}
