# HTTP-клієнт last.fm API: вхід (auth.getMobileSession), «зараз грає» і скробли.
# Створюється в ui/app.py і у вікні налаштувань (для перевірки логіна).
# Лише стандартна бібліотека (urllib) — менше залежностей у пакеті.
# Документація API: https://www.last.fm/api
from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass

from .models import TrackInfo

# Тільки HTTPS: getMobileSession передає пароль у тілі запиту.
ENDPOINT = "https://ws.audioscrobbler.com/2.0/"
# last.fm приймає до 50 скроблів в одному запиті.
MAX_BATCH = 50
# 20 с вистачає з запасом; довше чекати немає сенсу — скробл однаково лишиться в черзі.
TIMEOUT = 20
USER_AGENT = "ScrobbleMe-Linux/0.1"


@dataclass(frozen=True)
class QueuedScrobble:
    """Скробл, готовий до відправки (і до збереження в черзі на диску)."""

    artist: str
    title: str
    album: str
    duration: int | None
    timestamp: int

    @staticmethod
    def from_track(track: TrackInfo, started_at: float) -> QueuedScrobble:
        d = int(track.duration) if track.duration and track.duration > 0 else None
        return QueuedScrobble(track.artist, track.title, track.album, d, int(started_at))

    def to_json(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_json(d: dict) -> QueuedScrobble:
        return QueuedScrobble(
            str(d["artist"]), str(d["title"]), str(d.get("album") or ""),
            int(d["duration"]) if d.get("duration") else None, int(d["timestamp"]),
        )


class LastFmError(Exception):
    """Помилка, яку повернув сам last.fm (коди: https://www.last.fm/api/errorcodes)."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(f"last.fm: {message} (код {code})")
        self.code = code

    @property
    def is_auth_error(self) -> bool:
        # Сесія недійсна або відкликана — потрібно увійти знову.
        return self.code in (4, 9, 14)

    @property
    def is_temporary(self) -> bool:
        # Тимчасова проблема на боці last.fm — варто повторити пізніше.
        return self.code in (8, 11, 16, 29)


class NetworkError(Exception):
    """Немає зв'язку або last.fm повернув щось незрозуміле."""


def sign(params: dict[str, str], secret: str) -> str:
    """md5(усі параметри, відсортовані за назвою, «назва+значення» підряд + секрет).
    format і callback у підпис не входять — так вимагає last.fm."""
    s = "".join(
        k + params[k] for k in sorted(params) if k not in ("format", "callback", "api_sig")
    )
    return hashlib.md5((s + secret).encode("utf-8")).hexdigest()


class LastFmClient:
    def __init__(self, api_key: str = "", api_secret: str = "", session_key: str = "") -> None:
        self.api_key = api_key
        self.api_secret = api_secret
        self.session_key = session_key

    @property
    def has_credentials(self) -> bool:
        return bool(self.api_key and self.api_secret)

    @property
    def is_logged_in(self) -> bool:
        return self.has_credentials and bool(self.session_key)

    def get_mobile_session(self, username: str, password: str) -> tuple[str, str]:
        """Вхід за логіном і паролем. Пароль ніде не зберігається — лише отриманий ключ сесії."""
        doc = self._call("auth.getMobileSession", {"username": username, "password": password}, False)
        session = doc.get("session") or {}
        key = session.get("key")
        if not key:
            raise LastFmError(0, "порожній ключ сесії")
        return session.get("name") or username, key

    def update_now_playing(self, track: TrackInfo) -> None:
        p = {"artist": track.artist, "track": track.title}
        if track.album:
            p["album"] = track.album
        if track.duration and track.duration > 0:
            p["duration"] = str(int(track.duration))
        self._call("track.updateNowPlaying", p, True)

    def scrobble(self, batch: list[QueuedScrobble]) -> None:
        if not batch:
            return
        if len(batch) > MAX_BATCH:
            raise ValueError(f"Не більше {MAX_BATCH} скроблів за раз")
        p: dict[str, str] = {}
        for i, s in enumerate(batch):
            p[f"artist[{i}]"] = s.artist
            p[f"track[{i}]"] = s.title
            p[f"timestamp[{i}]"] = str(s.timestamp)
            if s.album:
                p[f"album[{i}]"] = s.album
            if s.duration:
                p[f"duration[{i}]"] = str(s.duration)
        self._call("track.scrobble", p, True)

    def _call(self, method: str, params: dict[str, str], need_session: bool) -> dict:
        if not self.has_credentials:
            raise RuntimeError("Не задано API key / API secret last.fm")
        p = dict(params)
        p["method"] = method
        p["api_key"] = self.api_key
        if need_session:
            if not self.session_key:
                raise RuntimeError("Не виконано вхід у last.fm")
            p["sk"] = self.session_key
        p["api_sig"] = sign(p, self.api_secret)
        p["format"] = "json"
        return self._post(p)

    def _post(self, p: dict[str, str]) -> dict:
        data = urllib.parse.urlencode(p).encode("utf-8")
        req = urllib.request.Request(ENDPOINT, data=data, headers={"User-Agent": USER_AGENT})
        status = 0
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                status = resp.status
                body = resp.read()
        except urllib.error.HTTPError as e:
            # last.fm віддає помилки API з кодами 4xx, але тіло — той самий JSON з полем error.
            status = e.code
            body = e.read()
        except (urllib.error.URLError, OSError) as e:
            raise NetworkError(f"немає зв'язку з last.fm: {e}") from e

        try:
            doc = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as e:
            # Буває при збоях last.fm: віддає HTML-сторінку з помилкою.
            raise NetworkError(f"last.fm повернув не JSON (HTTP {status})") from e

        if isinstance(doc, dict) and "error" in doc:
            code = doc["error"] if isinstance(doc["error"], int) else 0
            raise LastFmError(code, str(doc.get("message", "")))
        return doc if isinstance(doc, dict) else {}
