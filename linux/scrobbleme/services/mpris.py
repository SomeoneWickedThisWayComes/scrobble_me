# Читає, що зараз грає в Sidra, через MPRIS — стандартний D-Bus-інтерфейс медіаплеєрів Linux
# (той самий, що показує віджет плеєра в KDE/GNOME). Аналог AppleMusicWatcher.cs з Windows-версії.
# Опитується з ui/app.py раз на секунду. Чому так — docs/decisions.md, D-7.
#
# Виклики синхронні (dbus-python без головного циклу): кожен — частки мілісекунди,
# опитування раз на секунду цього не помічає, а код виходить простим.
from __future__ import annotations

import time
from dataclasses import dataclass

import dbus

from ..core.metadata import join_artists, normalize
from ..core.models import EMPTY_SNAPSHOT, MediaSnapshot

MPRIS_PREFIX = "org.mpris.MediaPlayer2."
MPRIS_PATH = "/org/mpris/MediaPlayer2"
PLAYER_IFACE = "org.mpris.MediaPlayer2.Player"
PROPS_IFACE = "org.freedesktop.DBus.Properties"
# Sidra реєструється як org.mpris.MediaPlayer2.sidra (інколи з суфіксом .instanceNNN).
DEFAULT_PLAYER = "sidra"
# Не чекаємо завислий плеєр довше: опитування мусить лишатися швидким.
DBUS_TIMEOUT = 1.0


@dataclass(frozen=True)
class WatchResult:
    snapshot: MediaSnapshot
    player: str | None  # шина D-Bus знайденого плеєра; None — не запущено
    art_url: str | None  # mpris:artUrl — file:// або https://


NO_PLAYER = WatchResult(EMPTY_SNAPSHOT, None, None)


def find_player(bus: dbus.SessionBus, player: str) -> str | None:
    """Повна назва шини плеєра або None, якщо він не запущений. Спільне для MprisWatcher
    і фонового очікування Sidra (player_watch.py)."""
    player = player.lower()
    for n in bus.list_names():
        n = str(n)
        if not n.startswith(MPRIS_PREFIX):
            continue
        rest = n[len(MPRIS_PREFIX):].lower()
        if rest == player or rest.startswith(player + "."):
            return n
    return None


class MprisWatcher:
    def __init__(self, player: str = DEFAULT_PLAYER) -> None:
        # Порівнюємо без урахування регістру: назва після префікса — на розсуд плеєра.
        self._player = player.lower()
        self._bus: dbus.SessionBus | None = None
        # Для екстраполяції позиції (див. _position).
        self._raw_pos: float | None = None
        self._raw_pos_at = 0.0

    def poll(self) -> WatchResult:
        try:
            return self._poll()
        except dbus.DBusException:
            # Плеєр закрився посеред запиту або шина перезапустилась — наступного разу почнемо з нуля.
            self._bus = None
            return NO_PLAYER

    def _poll(self) -> WatchResult:
        if self._bus is None:
            self._bus = dbus.SessionBus()
        name = self._find_player()
        if name is None:
            return NO_PLAYER

        obj = self._bus.get_object(name, MPRIS_PATH, introspect=False)
        props = obj.GetAll(PLAYER_IFACE, dbus_interface=PROPS_IFACE, timeout=DBUS_TIMEOUT)
        meta = props.get("Metadata") or {}
        status = str(props.get("PlaybackStatus", "Stopped"))
        is_playing = status == "Playing"

        length = meta.get("mpris:length")
        duration = int(length) / 1e6 if length else None

        track = normalize(
            join_artists(meta.get("xesam:artist")),
            join_artists(meta.get("xesam:albumArtist")),
            str(meta.get("xesam:album", "")),
            str(meta.get("xesam:title", "")),
            duration,
        )

        position = self._position(props.get("Position"), is_playing, duration)
        art = meta.get("mpris:artUrl")
        return WatchResult(
            MediaSnapshot(track, is_playing and track is not None, position),
            name,
            str(art) if art else None,
        )

    def _find_player(self) -> str | None:
        return find_player(self._bus, self._player)

    def _position(self, raw, is_playing: bool, duration: float | None) -> float | None:
        """Позиція в секундах. Деякі плеєри на Electron оновлюють Position лише при зміні
        стану (як і Apple Music у Windows) — тоді «доводимо» її самі від моменту оновлення."""
        if raw is None:
            self._raw_pos = None
            return None
        pos = int(raw) / 1e6
        now = time.monotonic()
        if pos != self._raw_pos:
            self._raw_pos = pos
            self._raw_pos_at = now
        elif is_playing:
            pos += now - self._raw_pos_at
        if duration is not None and pos > duration:
            pos = duration
        return max(pos, 0.0)
