<div align="center">

# ♪ ScrobbleMe

**Scrobble Apple Music to [last.fm](https://www.last.fm) — on Windows and on Fedora Linux (via [Sidra](#-linux-fedora--sidra)).**
Sits quietly in the system tray and logs everything you listen to.

[![build](https://github.com/SomeoneWickedThisWayComes/scrobble_me/actions/workflows/build.yml/badge.svg)](https://github.com/SomeoneWickedThisWayComes/scrobble_me/actions/workflows/build.yml)
![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?logo=windows&logoColor=white)
![Fedora](https://img.shields.io/badge/Fedora-RPM-51A2DA?logo=fedora&logoColor=white)
![.NET 8](https://img.shields.io/badge/.NET-8-512BD4?logo=dotnet&logoColor=white)
![last.fm](https://img.shields.io/badge/last.fm-scrobbler-D51007?logo=lastdotfm&logoColor=white)

<img src="docs/images/now-playing.png" width="460" alt="Now Playing window above the system tray">

</div>

> [!NOTE]
> The images in this README are mockups rendered from the window layouts. On real Windows the font
> and window frames are the system ones; layout and text are the same. The app's interface is in Ukrainian.

---

## ✨ Features

| | |
|---|---|
| 🎵 **Knows what's playing** | Title, artist, album and cover art from Apple Music, refreshed every second. |
| 📡 **Scrobbles by the rules** | As last.fm requires: track longer than 30 s, played for half its length or 4 minutes. Pauses and seeking don't count. Also sends "Scrobbling now". |
| 🔁 **Repeat one** | Every replay of the same song is a separate scrobble. |
| 📴 **Never loses scrobbles** | Offline scrobbles wait in a queue on disk and are sent as soon as the connection is back. |
| 🖥️ **Lives in the tray** | The close button hides the window instead of quitting. Optional start with Windows. |
| ⏸️ **Pause** | "Pause scrobbling" in the tray menu for things you don't want on your profile. |
| 🔒 **Safe** | Your password is never stored. Keys are encrypted with Windows DPAPI and can't be decrypted on another PC. |

## 🖼️ Screenshots

<table>
<tr>
<td width="50%" valign="top">

**System tray.** The close button hides the window here. Left-click the icon to open it, right-click for the menu.

<img src="docs/images/tray.png" alt="Tray menu">

</td>
<td width="50%" valign="top">

**States.** Scrobbled ✓, paused, queued, last.fm unreachable.

<img src="docs/images/states.png" alt="Window states">

</td>
</tr>
</table>

## 🚀 Installation

1. **Download `ScrobbleMe.exe`**:
   - from [Releases](https://github.com/SomeoneWickedThisWayComes/scrobble_me/releases), once a release is published, or
   - from [Actions](https://github.com/SomeoneWickedThisWayComes/scrobble_me/actions/workflows/build.yml) → latest green run → artifact **ScrobbleMe-win-x64** (a zip with the exe inside).
2. **Put the exe anywhere** (e.g. `%USERPROFILE%\Apps\ScrobbleMe\`) and run it.
   No need to install .NET — everything is bundled.

> [!TIP]
> Windows SmartScreen may warn about an "unknown publisher" because the exe isn't signed.
> Click **More info → Run anyway**.

**Requirements:** Windows 10 1809+ or Windows 11, and the **Apple Music** app from the Microsoft Store.

## 🔑 First run: signing in to last.fm

<img src="docs/images/settings.png" width="420" align="right" alt="Settings window">

last.fm requires every app to have its own API key. You create it once; it takes about two minutes:

1. Open **[last.fm/api/account/create](https://www.last.fm/api/account/create)**.
2. **Application name** — anything (e.g. `ScrobbleMe`).
   **Callback URL** — leave empty. Click **Submit**.
3. Copy the **API key** and **Shared secret** into ScrobbleMe's settings.
4. Enter your last.fm username and password → **Sign in** («Увійти»).

The password is used only once: the app exchanges it for a session key and works with that key from then on.

**Check:** play a song in Apple Music. Your last.fm profile will show *Scrobbling now*, and after half the track the window will say **✓ Scrobbled** («Заскроблено»).

<br clear="right">

## 🩺 Troubleshooting

<details>
<summary><b>"Apple Music is not running" while music is playing</b></summary>

Only the **new** Apple Music app from the Microsoft Store is supported. The old iTunes for Windows
doesn't report what's playing to the system.
</details>

<details>
<summary><b>The track is shown but never scrobbled</b></summary>

Check the status line under the progress bar. last.fm doesn't accept tracks shorter than 30 s.
Details are in the log: `%APPDATA%\ScrobbleMe\log.txt`.
</details>

<details>
<summary><b>"last.fm rejected the session — sign in again"</b></summary>

Settings → **Sign out** → sign in again. Queued scrobbles are kept.
</details>

<details>
<summary><b>Artist or album shows up wrong on last.fm</b></summary>

Apple Music sends them as a single "Artist — Album" string, and the app splits it on the dash
([why](docs/decisions.md#d-2-розрізати-виконавець--альбом)). If it goes wrong, open an issue with the track name.
</details>

### Where the data lives

Everything is stored in `%APPDATA%\ScrobbleMe\`:

| File | Contents |
|---|---|
| `settings.json` | Settings. The API secret and session key are encrypted. |
| `queue.json` | Scrobbles waiting to be sent. |
| `log.txt` | Log: what played, what was scrobbled, errors. |

## 🐧 Linux (Fedora) + Sidra

On Linux there is no Apple Music app, so ScrobbleMe listens to **Sidra**,
a third-party Apple Music client. The Linux version is a separate, native app (Python + Qt) living in
[`linux/`](linux/); it does not need .NET. It looks and behaves like the Windows one: Now Playing window,
tray icon, the same scrobbling rules and offline queue ([why](docs/decisions.md#d-7-версія-для-linux-fedora-окремий-код-на-python--qt-джерело--sidra-через-mpris)).

**Install** — build the RPM and install it with dnf (it pulls `python3-pyside6` and `python3-dbus` from the Fedora repos):

```bash
sudo dnf install rpm-build desktop-file-utils   # once
./linux/packaging/build-rpm.sh
sudo dnf install ./linux/dist/scrobbleme-*.noarch.rpm
```

Then start **ScrobbleMe** from the app menu (or run `scrobbleme`). The first-run last.fm setup is the
[same as on Windows](#-first-run-signing-in-to-lastfm). Remove with `sudo dnf remove scrobbleme`.

**Autostart** (Settings → *Autostart*): off, at login, or **when Sidra starts**. In the last mode a
tiny background process (`scrobbleme --wait-for-player`, no Qt) starts at login, waits for Sidra to
appear on D-Bus and then launches ScrobbleMe minimized to the tray. If you quit ScrobbleMe from the tray,
it comes back only the next time Sidra is started.

**How it works:** Sidra publishes what's playing over MPRIS on D-Bus (`org.mpris.MediaPlayer2.sidra`),
the same thing the KDE/GNOME media widget shows. ScrobbleMe polls it once a second.

| | Windows | Linux |
|---|---|---|
| Player | Apple Music (Microsoft Store) | Sidra |
| Secrets | DPAPI | KWallet / GNOME Keyring (Secret Service); a `chmod 600` file if neither exists |
| Settings | `%APPDATA%\ScrobbleMe\settings.json` | `~/.config/scrobbleme/settings.json` |
| Queue and log | `%APPDATA%\ScrobbleMe\` | `~/.local/share/scrobbleme/` (`queue.json`, `log.txt`) |
| Autostart | Registry `Run` key | `~/.config/autostart/scrobbleme.desktop` — at login, or when Sidra starts |

> [!NOTE]
> **Tray on GNOME:** GNOME has no tray out of the box. Install the *AppIndicator and KStatusNotifierItem
> Support* extension, or ScrobbleMe will keep its window open and quit when it is closed. KDE Plasma works as is.

<details>
<summary><b>"Sidra is not running" while music is playing</b></summary>

Check that Sidra shows up on D-Bus: `busctl --user list | grep mpris`. If it registers under a different
name, put the part after `org.mpris.MediaPlayer2.` into `"player"` in `~/.config/scrobbleme/settings.json`
and restart ScrobbleMe. The log is at `~/.local/share/scrobbleme/log.txt`.
</details>

## 🛠️ For developers

```
src/ScrobbleMe/
├── Core/                     Windows-independent logic (testable on any OS)
│   ├── ScrobbleTracker.cs      when to scrobble: tracks actual listening time
│   ├── AppleMusicMetadata.cs   splits "Artist — Album"
│   ├── LastFmClient.cs         last.fm API calls
│   ├── LastFmSignature.cs      request signing (api_sig)
│   └── ScrobbleQueue.cs        on-disk scrobble queue
├── Services/                 Windows: player reading, settings, autostart, log
├── UI/                       WPF windows and the tray icon
└── App.xaml.cs               wires everything together, polls the player once a second
tests/ScrobbleMe.Tests/       tests for Core
linux/                        Linux version (Python + PySide6), independent of the C# code
├── scrobbleme/core/          port of Core: tracker, last.fm client, queue (no Qt, no D-Bus)
├── scrobbleme/services/      MPRIS watcher, Secret Service, settings, autostart, log
├── scrobbleme/ui/            Qt windows and tray icon
├── tests/                    the same tests as the C# ones
└── packaging/                RPM spec, build-rpm.sh, .desktop, icon
docs/decisions.md             decision log: what was chosen and why (Ukrainian)
.github/workflows/build.yml   CI: tests + exe on every push, release on v* tags
```

Requires the **.NET 8 SDK**.

```bash
dotnet test tests/ScrobbleMe.Tests
```

```bash
dotnet publish src/ScrobbleMe/ScrobbleMe.csproj -c Release -r win-x64 --self-contained -p:PublishSingleFile=true -p:EnableCompressionInSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -o publish
```

It builds on Linux/macOS too (`EnableWindowsTargeting`), but runs on Windows only.

**Linux:** tests need only Python 3; run the app from source with PySide6 and dbus-python installed:

```bash
cd linux
python3 -m unittest discover -s tests
python3 -m scrobbleme
```

**Releasing:** push a tag like `v0.1.0` and CI will create a release with the exe.

See the [decision log](docs/decisions.md) for the reasoning behind the design.
