TEMPLATE = app
TARGET = harbour-passfish
QT += core gui qml quick network dbus
CONFIG += sailfishapp c++11 link_pkgconfig
PKGCONFIG += sailfishapp sailfishsecrets
SOURCES += src/main.cpp src/nativekey.cpp src/quickidentity.cpp
HEADERS += src/keyboardcaller.h src/nativekey.h src/version.h src/quickidentity.h
DISTFILES += src/secureprobe.cpp src/secureprobe.h backend/dev-probes.enabled
contains(CONFIG, passfish_development_probes) {
    DEFINES += PASSFISH_DEVELOPMENT_PROBES
    SOURCES += src/secureprobe.cpp
    HEADERS += src/secureprobe.h
    devprobe.path = /usr/share/harbour-passfish/backend
    devprobe.files = backend/dev-probes.enabled
    INSTALLS += devprobe
}
DISTFILES += tests/test_keyboardcaller.cpp tests/test_keyboard_search.js
DISTFILES += qml/harbour-passfish.qml qml/pages/VaultsPage.qml qml/pages/SettingsPage.qml qml/pages/AboutPage.qml qml/pages/ItemsPage.qml qml/pages/DetailPage.qml harbour-passfish.desktop rpm/harbour-passfish.spec README.md COPYING backend/service.py backend/cli_install.py backend/quick_access.py backend/passfish-backend.service tests/test_backend.py tests/test_ui_contract.py tests/test_cli_install.py SECURITY.md RELEASE_NOTES.md
appqml.path = /usr/share/harbour-passfish
appqml.files = qml
desktopfile.path = /usr/share/applications
desktopfile.files = harbour-passfish.desktop
INSTALLS += appqml desktopfile

backendfiles.path = /usr/share/harbour-passfish/backend
backendfiles.files = backend/service.py backend/cli_install.py backend/quick_access.py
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

# Launcher artwork: install the appropriate asset for each Sailfish display density.
DISTFILES += icons/harbour-passfish.svg icons/86x86/harbour-passfish.png icons/108x108/harbour-passfish.png icons/128x128/harbour-passfish.png icons/172x172/harbour-passfish.png
icon86.path = /usr/share/icons/hicolor/86x86/apps
icon86.files = icons/86x86/harbour-passfish.png
icon108.path = /usr/share/icons/hicolor/108x108/apps
icon108.files = icons/108x108/harbour-passfish.png
icon128.path = /usr/share/icons/hicolor/128x128/apps
icon128.files = icons/128x128/harbour-passfish.png
icon172.path = /usr/share/icons/hicolor/172x172/apps
icon172.files = icons/172x172/harbour-passfish.png
INSTALLS += icon86 icon108 icon128 icon172
