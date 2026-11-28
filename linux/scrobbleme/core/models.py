# Моделі даних про трек і стан плеєра.
# Використовуються tracker.py (логіка скроблінгу) і services/mpris.py (читання з D-Bus).
# Тут немає залежностей ні від Qt, ні від D-Bus — тести йдуть на голому Python.
# Аналог src/ScrobbleMe/Core/TrackInfo.cs з Windows-версії.
from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class TrackInfo:
    """Трек, як його бачить last.fm. duration — секунди, None, якщо плеєр її не віддав."""

    artist: str
    title: str
    album: str = ""
    duration: float | None = None

    def same_song_as(self, other: TrackInfo | None) -> bool:
        # Тривалість навмисно не порівнюємо: плеєр часто спершу віддає трек без неї,
        # а за секунду — з нею, і це не має рахуватися новим треком.
        return (
            other is not None
            and self.artist == other.artist
            and self.title == other.title
            and self.album == other.album
        )

    def with_duration(self, duration: float | None) -> TrackInfo:
        return replace(self, duration=duration)

    def __str__(self) -> str:
        return f"{self.artist} — {self.title}"


@dataclass(frozen=True)
class MediaSnapshot:
    """Один «знімок» плеєра на момент опитування.

    track — None, якщо плеєр не запущено або нічого не вибрано.
    is_playing — True лише в стані «відтворюється» (не пауза, не стоп).
    position — позиція в треку в секундах, якщо відома.
    """

    track: TrackInfo | None = None
    is_playing: bool = False
    position: float | None = None


EMPTY_SNAPSHOT = MediaSnapshot()
