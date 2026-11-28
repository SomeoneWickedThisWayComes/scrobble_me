# Черга скроблів на диску: скробл спершу записується сюди, і лише потім надсилається.
# Так скробли не губляться без інтернету, при збоях last.fm чи якщо ще не виконано вхід.
# Використовується ui/app.py; файл — ~/.local/share/scrobbleme/queue.json. Див. docs/decisions.md, D-4.
# flush() викликається з робочого потоку, тому всі зміни списку — під замком.
from __future__ import annotations

import json
import os
import threading
from typing import Callable

from .lastfm import MAX_BATCH, LastFmClient, LastFmError, QueuedScrobble

# last.fm відкидає скробли, старші за 14 днів, — зберігати їх довше марно.
MAX_AGE = 14 * 24 * 3600


class ScrobbleQueue:
    def __init__(self, path: str) -> None:
        self._path = path
        self._gate = threading.Lock()
        self._flush_lock = threading.Lock()
        self._items: list[QueuedScrobble] = self._load(path)

    def __len__(self) -> int:
        with self._gate:
            return len(self._items)

    def enqueue(self, s: QueuedScrobble) -> None:
        with self._gate:
            # Захист від подвійного запису того самого прослуховування.
            if any(x.timestamp == s.timestamp and x.title == s.title and x.artist == s.artist
                   for x in self._items):
                return
            self._items.append(s)
            self._save()

    def flush(self, client: LastFmClient, now: float, log: Callable[[str], None] | None = None) -> int:
        """Надсилає все, що є в черзі, пачками по 50. Повертає кількість надісланих.

        Мережеві й тимчасові помилки летять нагору — черга лишається як була,
        застосунок спробує пізніше. Пачки з некоректними даними (коди 6, 13) викидаються,
        інакше вони блокували б чергу назавжди."""
        with self._flush_lock:
            self._prune_old(now, log)
            sent = 0
            while True:
                with self._gate:
                    batch = self._items[:MAX_BATCH]
                if not batch:
                    return sent
                try:
                    client.scrobble(batch)
                    sent += len(batch)
                except LastFmError as e:
                    if e.code not in (6, 13):
                        raise
                    if log:
                        log(f"Відкинуто {len(batch)} скроблів, last.fm їх не приймає: {e}")
                with self._gate:
                    for s in batch:
                        if s in self._items:
                            self._items.remove(s)
                    self._save()

    def _prune_old(self, now: float, log) -> None:
        with self._gate:
            limit = now - MAX_AGE
            before = len(self._items)
            self._items = [s for s in self._items if s.timestamp >= limit]
            removed = before - len(self._items)
            if removed:
                if log:
                    log(f"Видалено з черги {removed} скроблів, старших за 14 днів")
                self._save()

    @staticmethod
    def _load(path: str) -> list[QueuedScrobble]:
        try:
            if not os.path.exists(path):
                return []
            with open(path, encoding="utf-8") as f:
                return [QueuedScrobble.from_json(d) for d in json.load(f)]
        except Exception:
            # Пошкоджений файл не має ламати запуск: відкладаємо його вбік і починаємо з нуля.
            try:
                os.replace(path, path + ".broken")
            except OSError:
                pass
            return []

    def _save(self) -> None:
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        # Запис через тимчасовий файл: якщо вимкнуть світло посеред запису, стара черга вціліє.
        tmp = self._path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump([s.to_json() for s in self._items], f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self._path)
