# Приведення метаданих від плеєра (MPRIS) до виду, який розуміє last.fm.
# Викликається з services/mpris.py для кожного знімка плеєра.
# Розрізання «Виконавець — Альбом» — та сама логіка, що й у Windows-версії (docs/decisions.md, D-2):
# Sidra показує каталог Apple Music, і якщо колись віддасть таке поле — ми готові.
from __future__ import annotations

from .models import TrackInfo

SEPARATOR = " — "


def join_artists(value) -> str:
    """У MPRIS xesam:artist — список рядків. last.fm чекає один рядок."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    parts = [str(v).strip() for v in value if str(v).strip()]
    return ", ".join(parts)


def normalize(
    artist: str | None,
    album_artist: str | None,
    album: str | None,
    title: str | None,
    duration: float | None,
) -> TrackInfo | None:
    artist = (artist or "").strip()
    album = (album or "").strip()
    title = (title or "").strip()

    # Розрізаємо лише коли альбом справді порожній, щоб не зіпсувати виконавців з тире в назві.
    if not album:
        i = artist.find(SEPARATOR)
        if i > 0:
            album = artist[i + len(SEPARATOR):].strip()
            artist = artist[:i].strip()

    if not artist:
        artist = (album_artist or "").strip()

    # Без виконавця або назви last.fm скробл не прийме — краще нічого не надсилати.
    if not artist or not title:
        return None

    if duration is not None and duration <= 0:
        duration = None
    return TrackInfo(artist, title, album, duration)
