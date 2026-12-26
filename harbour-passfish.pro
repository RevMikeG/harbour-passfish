TEMPLATE = app
TARGET = harbour-passfish
QT += core gui qml quick network dbus
CONFIG += sailfishapp c++11
SOURCES += src/main.cpp
HEADERS += src/keyboardcaller.h
DISTFILES += tests/test_keyboardcaller.cpp tests/test_keyboard_search.js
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

DISTFILES += keyboard/passfish.qml keyboard/PassfishSearch.js keyboard/PassfishKey.qml keyboard/layouts_passfish.conf keyboard/PassfishInputHandler.qml keyboard/org.passfish.Keyboard.service
keyboardlayout.path = /usr/share/maliit/plugins/com/jolla/layouts
keyboardlayout.files = keyboard/passfish.qml keyboard/PassfishSearch.js keyboard/PassfishKey.qml keyboard/layouts_passfish.conf
keyboardhandler.path = /usr/share/maliit/plugins/com/jolla/handlers
keyboardhandler.files = keyboard/PassfishInputHandler.qml
keyboardbus.path = /usr/share/dbus-1/services
keyboardbus.files = keyboard/org.passfish.Keyboard.service
INSTALLS += keyboardlayout keyboardhandler keyboardbus
