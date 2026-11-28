# Головний контролер застосунку: один екземпляр, трей, опитування Sidra раз на секунду,
# передача подій у last.fm і черга скроблів. Тут з'єднуються всі частини:
#   MprisWatcher → ScrobbleTracker → (LastFmClient + ScrobbleQueue) → MainWindow/TrayIcon.
# Порт src/ScrobbleMe/App.xaml.cs; архітектура — README.md і docs/decisions.md (D-7).
from __future__ import annotations

import os
import signal
import time
import urllib.parse
import urllib.request

from PySide6.QtCore import QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from .. import __version__
from ..core.lastfm import LastFmClient, LastFmError, QueuedScrobble
from ..core.models import TrackInfo
from ..core.queue import ScrobbleQueue
from ..core.tracker import NowPlayingEvent, ScrobbleEvent, ScrobbleTracker
from ..services import log, paths
from ..services.mpris import NO_PLAYER, MprisWatcher, WatchResult
from ..services.settings import AppSettings
from .icon import app_icon
from .main_window import MainWindow, NowPlayingView
from .settings_window import SettingsWindow
from .tray import TrayIcon
from .worker import Worker

# Раз на секунду — достатньо точно для правила «половина треку» і майже не навантажує систему.
POLL_MS = 1000
# Пауза між спробами надіслати чергу після мережевої помилки.
RETRY_DELAY = 60.0
# Ім'я локального сокета: другий запуск не створює ще один значок, а просить перший показати вікно.
INSTANCE_NAME = f"scrobbleme-{os.getuid()}"
# Обкладинки з мережі більші за це — підозрілі, не тягнемо.
MAX_ART_BYTES = 5 * 1024 * 1024


class ScrobbleApp:
    def __init__(self, qapp: QApplication, minimized: bool) -> None:
        self._qapp = qapp
        log.write(f"Запуск ScrobbleMe {__version__}")
        self._settings = AppSettings.load()
        s = self._settings
        self._client = LastFmClient(s.api_key, s.api_secret, s.session_key)
        self._queue = ScrobbleQueue(paths.QUEUE)
        self._watcher = MprisWatcher(s.player or "sidra")
        self._tracker = ScrobbleTracker()
        self._worker = Worker()

        self._player_found = False
        self._last_error: str | None = None
        self._next_flush = 0.0
        self._flushing = False
        self._hint_shown = False
        self._art_url: str | None = None
        self._art_for: TrackInfo | None = None
        self._settings_window: SettingsWindow | None = None

        self._tray = TrayIcon()
        self._tray.open_requested.connect(self.show_main)
        self._tray.settings_requested.connect(self.show_settings)
        self._tray.pause_toggled.connect(self.toggle_pause)
        self._tray.exit_requested.connect(self.exit)
        self._tray.set_paused(not s.scrobbling_enabled)
        has_tray = TrayIcon.available()

        self._main = MainWindow()
        self._main.setWindowIcon(app_icon())
        self._main.hide_on_close = has_tray
        self._main.settings_requested.connect(self.show_settings)
        self._main.hidden_to_tray.connect(self._on_hidden_to_tray)
        self._render()

        # Без трею «згорнутий» запуск лишив би застосунок невидимим — тоді вікно показуємо завжди.
        if not minimized or not has_tray:
            self.show_main()
        # Без ключів і входу скроблити нікуди — одразу ведемо в налаштування.
        if not self._client.is_logged_in and not minimized:
            self.show_settings()

        self._timer = QTimer()
        self._timer.timeout.connect(self._poll)
        self._timer.start(POLL_MS)

    # --- Опитування ---------------------------------------------------------------------------

    def _poll(self) -> None:
        try:
            result = self._watcher.poll()
        except Exception as e:  # noqa: BLE001 — застосунок у треї не повинен тихо зникати
            log.error("читання стану плеєра", e)
            result = NO_PLAYER
        self._player_found = result.player is not None

        now = time.time()
        for ev in self._tracker.update(result.snapshot, now):
            if isinstance(ev, NowPlayingEvent):
                log.write(f"Грає: {ev.track}")
                self._send_now_playing(ev.track)
            elif isinstance(ev, ScrobbleEvent) and self._settings.scrobbling_enabled:
                log.write(f"Скробл: {ev.track}")
                self._queue.enqueue(QueuedScrobble.from_track(ev.track, ev.started_at))
                self._next_flush = now  # надіслати одразу, не чекаючи паузи після помилки

        self._update_artwork(result)
        self._flush_if_due(now)
        self._render()

    def _send_now_playing(self, track: TrackInfo) -> None:
        if not self._settings.scrobbling_enabled or not self._client.is_logged_in:
            return

        def done(_, exc):
            # «Зараз грає» — некритично: не повторюємо, просто записуємо в журнал.
            if exc is not None:
                log.error("updateNowPlaying", exc)

        self._worker.run(lambda: self._client.update_now_playing(track), done)

    def _flush_if_due(self, now: float) -> None:
        if (self._flushing or len(self._queue) == 0 or not self._client.is_logged_in
                or not self._settings.scrobbling_enabled or now < self._next_flush):
            return
        self._flushing = True

        def done(sent, exc):
            self._flushing = False
            if exc is None:
                if sent:
                    log.write(f"Надіслано скроблів: {sent}")
                self._last_error = None
            elif isinstance(exc, LastFmError) and exc.is_auth_error:
                log.error("скробл", exc)
                self._last_error = "last.fm відхилив сесію — увійдіть знову в налаштуваннях."
                self._client.session_key = ""  # не смикаємо last.fm, доки користувач не увійде
            else:
                log.error("скробл", exc)
                self._last_error = (str(exc) if isinstance(exc, LastFmError)
                                    else "Немає зв'язку з last.fm — спробую ще раз за хвилину.")
                self._next_flush = time.time() + RETRY_DELAY
            self._render()

        self._worker.run(lambda: self._queue.flush(self._client, now, log.write), done)

    # --- Обкладинка ---------------------------------------------------------------------------

    def _update_artwork(self, result: WatchResult) -> None:
        track = result.snapshot.track
        if track is None:
            self._art_for, self._art_url = None, None
            self._main.set_artwork(None)
            return
        # Обкладинка часто з'являється на секунду-дві пізніше за назву, тому чекаємо саме URL.
        if result.art_url is None or (track.same_song_as(self._art_for) and result.art_url == self._art_url):
            if result.art_url is None:
                self._main.set_artwork(None)
            return
        self._art_for, self._art_url = track, result.art_url
        url = result.art_url

        def done(data, exc):
            if url != self._art_url:
                return  # поки вантажили, трек змінився
            if exc is not None:
                log.error("обкладинка", exc)
                self._main.set_artwork(None)
                return
            pm = QPixmap()
            pm.loadFromData(data)
            self._main.set_artwork(pm)

        self._worker.run(lambda: _fetch_art(url), done)

    # --- Відображення -------------------------------------------------------------------------

    def _render(self) -> None:
        t = self._tracker
        track = t.current
        threshold = t.threshold
        if t.scrobbled:
            progress = 1.0
        elif threshold:
            progress = t.played / threshold
        else:
            progress = 0.0

        if not self._player_found:
            status = "Sidra не запущено."
        elif track is None:
            status = "Sidra нічого не відтворює."
        elif not self._settings.scrobbling_enabled:
            status = "Скроблінг призупинено."
        elif t.scrobbled:
            status = "✓ Заскроблено"
        elif threshold is None:
            status = "Трек коротший за 30 с — last.fm такі не приймає."
        else:
            left = max(0, int(threshold - t.played))
            status = f"Заскроблю через {left // 60}:{left % 60:02d}" + ("" if t.is_playing else " (пауза)")

        n = len(self._queue)
        if n:
            status += f"  ·  у черзі: {n}"

        if not self._client.has_credentials:
            account = "last.fm: не налаштовано"
        elif not self._client.is_logged_in:
            account = "last.fm: вхід не виконано"
        else:
            account = f"last.fm: {self._settings.user_name}"

        error = self._last_error
        if error is None and not self._client.is_logged_in and track is not None:
            error = "Скробли зберігаються в черзі, доки ви не увійдете в last.fm."

        self._main.render(NowPlayingView(track, t.is_playing, progress, status, error, account))
        self._tray.set_tooltip("ScrobbleMe" if track is None else f"{track.artist} — {track.title}")

    # --- Дії користувача ----------------------------------------------------------------------

    def show_main(self) -> None:
        self._main.show_and_activate()

    def _on_hidden_to_tray(self) -> None:
        # Підказка лише раз за запуск, щоб не дратувати.
        if self._hint_shown:
            return
        self._hint_shown = True
        self._tray.show_message(
            "ScrobbleMe працює у треї",
            "Скроблінг триває. Щоб вийти — правий клік по значку → «Вийти».",
        )

    def show_settings(self) -> None:
        if self._settings_window is not None:
            self._settings_window.show()
            self._settings_window.raise_()
            self._settings_window.activateWindow()
            return
        w = SettingsWindow(self._settings, self._worker)
        w.setWindowIcon(app_icon())
        w.applied.connect(self._on_settings_applied)
        w.destroyed.connect(lambda: setattr(self, "_settings_window", None))
        self._settings_window = w
        w.show()
        w.activateWindow()

    def _on_settings_applied(self) -> None:
        s = self._settings
        self._client.api_key = s.api_key
        self._client.api_secret = s.api_secret
        self._client.session_key = s.session_key
        self._last_error = None
        self._next_flush = 0.0  # після входу одразу відправити накопичене
        self._render()

    def toggle_pause(self) -> None:
        s = self._settings
        s.scrobbling_enabled = not s.scrobbling_enabled
        try:
            s.save()
        except Exception as e:  # noqa: BLE001
            log.error("збереження налаштувань", e)
        self._tray.set_paused(not s.scrobbling_enabled)
        log.write("Скроблінг відновлено" if s.scrobbling_enabled else "Скроблінг призупинено")
        self._render()

    def exit(self) -> None:
        self._timer.stop()
        self._main.allow_close = True
        self._main.close()
        self._tray.hide()
        self._worker.shutdown()
        log.write("Вихід")
        self._qapp.quit()


def _fetch_art(url: str) -> bytes:
    """Sidra віддає mpris:artUrl як https:// (CDN Apple) або file://. Інші схеми ігноруємо."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme == "file":
        with open(urllib.request.url2pathname(parsed.path), "rb") as f:
            return f.read(MAX_ART_BYTES)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"непідтримувана адреса обкладинки: {parsed.scheme}")
    req = urllib.request.Request(url, headers={"User-Agent": "ScrobbleMe-Linux"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read(MAX_ART_BYTES)


def _already_running(show: bool) -> bool:
    """Якщо застосунок уже запущено — просимо його показати вікно (крім згорнутого запуску:
    автозапуск разом із Sidra не повинен щоразу вигулькувати вікном) і виходимо."""
    sock = QLocalSocket()
    sock.connectToServer(INSTANCE_NAME)
    if sock.waitForConnected(500):
        if show:
            sock.write(b"show\n")
            sock.waitForBytesWritten(500)
        sock.disconnectFromServer()
        return True
    return False


def main(argv: list[str]) -> int:
    minimized = "--minimized" in argv
    qapp = QApplication(argv)
    qapp.setApplicationName("ScrobbleMe")
    qapp.setApplicationVersion(__version__)
    # Wayland бере значок вікна з .desktop-файлу саме з цією назвою.
    qapp.setDesktopFileName("scrobbleme")
    qapp.setWindowIcon(app_icon())
    # Закриття вікон не завершує застосунок — він живе в треї, вихід лише через меню.
    qapp.setQuitOnLastWindowClosed(False)

    if _already_running(show=not minimized):
        return 0

    server = QLocalServer()
    QLocalServer.removeServer(INSTANCE_NAME)  # прибрати сокет, що лишився після аварійного виходу
    server.listen(INSTANCE_NAME)

    app = ScrobbleApp(qapp, minimized)

    # Другий запуск надсилає "show", а згорнутий (автозапуск) лише підключається й нічого не шле.
    def on_message(conn):
        if b"show" in bytes(conn.readAll()):
            app.show_main()

    def on_connection():
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            conn.readyRead.connect(lambda c=conn: on_message(c))
            conn.disconnected.connect(conn.deleteLater)

    server.newConnection.connect(on_connection)

    # Ctrl+C у терміналі та SIGTERM при виході з сеансу — коректне завершення.
    # Python обробляє сигнали, лише коли отримує керування, — це стається щосекунди в _poll.
    signal.signal(signal.SIGINT, lambda *_: app.exit())
    signal.signal(signal.SIGTERM, lambda *_: app.exit())
    if not TrayIcon.available():
        qapp.setQuitOnLastWindowClosed(True)  # без трею закриття вікна = вихід
    return qapp.exec()
