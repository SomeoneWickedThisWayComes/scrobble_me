# RPM-пакет ScrobbleMe для Fedora. Збирається скриптом build-rpm.sh (він же підставляє версію).
# Чистий Python + Qt із репозиторіїв Fedora, тож пакет noarch і не тягне нічого стороннього.
# Чому так — docs/decisions.md, D-7.

Name:           scrobbleme
Version:        %{?app_version}%{!?app_version:0.2.0}
Release:        1%{?dist}
Summary:        Scrobble Apple Music from Sidra to last.fm
License:        LicenseRef-Unspecified
URL:            https://github.com/SomeoneWickedThisWayComes/scrobble_me
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  python3
BuildRequires:  desktop-file-utils

Requires:       python3
Requires:       python3-pyside6
Requires:       python3-dbus
Requires:       hicolor-icon-theme

%description
ScrobbleMe sits in the system tray, reads what Sidra (an Apple Music client)
is playing over MPRIS and scrobbles it to last.fm by the last.fm rules.
Offline scrobbles are kept in an on-disk queue; secrets live in KWallet or
GNOME Keyring via the Secret Service API.

%prep
%autosetup

%build
# Збирати нічого: байт-код створюємо під час встановлення.

%install
install -d %{buildroot}%{_datadir}/%{name}
cp -r scrobbleme %{buildroot}%{_datadir}/%{name}/
find %{buildroot}%{_datadir}/%{name} -name '__pycache__' -prune -exec rm -rf {} +
# Права задаємо явно: вихідні коди можуть лежати на диску без Unix-прав (NTFS/exFAT → усе 777).
find %{buildroot}%{_datadir}/%{name} -type d -exec chmod 755 {} +
find %{buildroot}%{_datadir}/%{name} -type f -exec chmod 644 {} +
/usr/bin/python3 -m compileall -q -s %{buildroot} -p / %{buildroot}%{_datadir}/%{name}
/usr/bin/python3 -O -m compileall -q -s %{buildroot} -p / %{buildroot}%{_datadir}/%{name}
install -Dm755 packaging/scrobbleme %{buildroot}%{_bindir}/%{name}
install -Dm644 packaging/scrobbleme.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg
desktop-file-install --dir=%{buildroot}%{_datadir}/applications packaging/scrobbleme.desktop

%check
/usr/bin/python3 -m unittest discover -s tests -v
desktop-file-validate %{buildroot}%{_datadir}/applications/%{name}.desktop

%files
%{_bindir}/%{name}
%{_datadir}/%{name}/
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg

%changelog
* Sat Nov 28 2026 ScrobbleMe <noreply@localhost> - 0.2.0-1
- Autostart mode "when Sidra starts": a light background watcher launches the app.

* Sat Nov 28 2026 ScrobbleMe <noreply@localhost> - 0.1.0-1
- First Linux release: Sidra (MPRIS) → last.fm, tray, offline queue, Secret Service.
