# Логіка «коли скроблити»: рахує реально прослуханий час і видає події NowPlaying / Scrobble.
# Викликається з ui/app.py раз на секунду зі свіжим MediaSnapshot.
# Правила — з документації last.fm: https://www.last.fm/api/scrobbling#when-is-a-scrobble-a-scrobble
# (див. docs/decisions.md, D-3). Порт src/ScrobbleMe/Core/ScrobbleTracker.cs один в один.
from __future__ import annotations

from dataclasses import dataclass

from .models import MediaSnapshot, TrackInfo

# last.fm не приймає треки, коротші за 30 с.
MIN_TRACK_LENGTH = 30.0
# Скроблимо після половини треку, але не пізніше ніж через 4 хв прослуховування.
MAX_THRESHOLD = 240.0
# Максимум, який зараховуємо за одне опитування: якщо ПК заснув або UI завис,
# між опитуваннями може пройти багато часу — не вважаємо його прослуханим.
MAX_TICK = 5.0
# Позиція «на початку треку» для розпізнавання повтору тієї ж пісні.
REPEAT_START_WINDOW = 5.0


@dataclass(frozen=True)
class NowPlayingEvent:
    """Почалося відтворення треку — сказати last.fm «зараз грає»."""

    track: TrackInfo


@dataclass(frozen=True)
class ScrobbleEvent:
    """Трек прослухано достатньо — записати скробл з часом початку відтворення (unix-секунди)."""

    track: TrackInfo
    started_at: float


def compute_threshold(duration: float | None) -> float | None:
    """Скільки треба прослухати до скроблу; None — трек занадто короткий, не скроблиться."""
    # Тривалість невідома — чекаємо максимальні 4 хв: так ми точно не заскроблимо
    # трек, який насправді лише промотали.
    if duration is None or duration <= 0:
        return MAX_THRESHOLD
    if duration < MIN_TRACK_LENGTH:
        return None
    return min(duration / 2, MAX_THRESHOLD)


class ScrobbleTracker:
    def __init__(self) -> None:
        self.current: TrackInfo | None = None
        self.started_at: float = 0.0
        self.played: float = 0.0
        self.scrobbled = False
        self.is_playing = False
        self._now_playing_sent = False
        self._last_position: float | None = None
        self._last_update: float | None = None

    @property
    def threshold(self) -> float | None:
        return None if self.current is None else compute_threshold(self.current.duration)

    def update(self, snapshot: MediaSnapshot, now: float) -> list:
        events: list = []

        if snapshot.track is None:
            self._reset()
            return events

        if not snapshot.track.same_song_as(self.current) or self._is_repeat(snapshot.position):
            self._start_new(snapshot.track)
        else:
            # Тривалість могла з'явитися або уточнитися — беремо свіжу.
            if snapshot.track.duration is not None and snapshot.track.duration != self.current.duration:
                self.current = self.current.with_duration(snapshot.track.duration)

            # Зараховуємо час лише якщо грало і в попередньому, і в поточному опитуванні.
            if self.is_playing and snapshot.is_playing and self._last_update is not None:
                dt = now - self._last_update
                if dt > 0:
                    self.played += min(dt, MAX_TICK)

        self.is_playing = snapshot.is_playing

        if self.is_playing and not self._now_playing_sent:
            self._now_playing_sent = True
            # Час початку — момент, коли трек реально заграв, а не коли його вибрали на паузі.
            self.started_at = now
            events.append(NowPlayingEvent(self.current))

        threshold = self.threshold
        if (
            not self.scrobbled
            and self._now_playing_sent
            and threshold is not None
            and self.played >= threshold
        ):
            self.scrobbled = True
            events.append(ScrobbleEvent(self.current, self.started_at))

        self._last_update = now
        self._last_position = snapshot.position
        return events

    def _is_repeat(self, position: float | None) -> bool:
        # Та сама пісня пішла спочатку («повтор одного» або ручний перезапуск):
        # позиція стрибнула з далекої точки на самий початок. Це нове прослуховування.
        return (
            self.current is not None
            and position is not None
            and position < REPEAT_START_WINDOW
            and self._last_position is not None
            and self._last_position > MIN_TRACK_LENGTH
        )

    def _start_new(self, track: TrackInfo) -> None:
        self.current = track
        self.played = 0.0
        self.scrobbled = False
        self.is_playing = False
        self._now_playing_sent = False

    def _reset(self) -> None:
        self._start_new(None)  # type: ignore[arg-type]
        self._last_position = None
        self._last_update = None
