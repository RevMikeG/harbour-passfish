Name: harbour-passfish
Version: 0.8.1
Release: 1
Summary: Unofficial Proton Pass vault browser for Sailfish OS
License: GPL-3.0-or-later
URL: https://github.com/RevMikeG/harbour-passfish
Source0: %{name}-%{version}.tar.bz2
BuildRequires: pkgconfig(sailfishapp)
BuildRequires: pkgconfig(Qt5Core)
BuildRequires: pkgconfig(Qt5Gui)
BuildRequires: pkgconfig(Qt5Qml)
BuildRequires: pkgconfig(Qt5Quick)
BuildRequires: pkgconfig(Qt5Network)
BuildRequires: pkgconfig(Qt5DBus)
BuildRequires: pkgconfig(sailfishsecrets)
Requires: sailfishsilica-qt5
Requires: /usr/bin/python3
%description
Development preview of a native Proton Pass vault browser and login manager.
Requires a separately installed pass-cli and a user backend service.
%prep
%setup -q
%build
%qmake5
%make_build
%install
%qmake5_install
%files
%license COPYING
%{_bindir}/harbour-passfish
%{_datadir}/harbour-passfish
%{_datadir}/applications/harbour-passfish.desktop

/usr/lib/systemd/user/passfish-backend.service

/usr/share/maliit/plugins/com/jolla/layouts/passfish.qml
/usr/share/maliit/plugins/com/jolla/layouts/layouts_passfish.conf
/usr/share/maliit/plugins/com/jolla/handlers/PassfishInputHandler.qml
/usr/share/dbus-1/services/org.passfish.Keyboard.service
/usr/share/maliit/plugins/com/jolla/layouts/PassfishKey.qml
/usr/share/maliit/plugins/com/jolla/layouts/PassfishSearch.js
%{_datadir}/icons/hicolor/86x86/apps/harbour-passfish.png
%{_datadir}/icons/hicolor/108x108/apps/harbour-passfish.png
%{_datadir}/icons/hicolor/128x128/apps/harbour-passfish.png
%{_datadir}/icons/hicolor/172x172/apps/harbour-passfish.png
