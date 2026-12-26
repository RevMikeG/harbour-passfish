TEMPLATE = app
TARGET = harbour-passfish
QT += core gui qml quick network
CONFIG += sailfishapp c++11
SOURCES += src/main.cpp
DISTFILES += qml/harbour-passfish.qml qml/pages/VaultsPage.qml qml/pages/ItemsPage.qml qml/pages/DetailPage.qml harbour-passfish.desktop rpm/harbour-passfish.spec README.md COPYING backend/service.py backend/passfish-backend.service tests/test_backend.py
appqml.path = /usr/share/harbour-passfish
appqml.files = qml
desktopfile.path = /usr/share/applications
desktopfile.files = harbour-passfish.desktop
INSTALLS += appqml desktopfile

backendfiles.path = /usr/share/harbour-passfish/backend
backendfiles.files = backend/service.py
backendunit.path = /usr/lib/systemd/user
backendunit.files = backend/passfish-backend.service
INSTALLS += backendfiles backendunit
