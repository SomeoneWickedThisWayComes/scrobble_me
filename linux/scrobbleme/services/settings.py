# Налаштування застосунку: ключі last.fm API, сесія, режим автозапуску, пауза скроблінгу.
# Читаються при старті ui/app.py, змінюються у вікні налаштувань.
# Відкриті поля — у ~/.config/scrobbleme/settings.json; API secret і ключ сесії — у системному
# сховищі паролів (secrets.py). Якщо сховища немає — у secrets.json з правами 600 (лише власник).
# Пароль last.fm не зберігається взагалі. Див. docs/decisions.md, D-5 і D-7.
from __future__ import annotations

import json
import os
from dataclasses import dataclass

from . import log, paths
from .mpris import DEFAULT_PLAYER
from .secrets import SecretStore, SecretStoreUnavailable


class _FileSecrets:
    """Запасний варіант: окремий файл, доступний лише власнику."""

    def _read(self) -> dict:
        try:
            with open(paths.SECRETS_FALLBACK, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def get(self, key: str) -> str:
        return str(self._read().get(key, ""))

    def set(self, key: str, value: str) -> None:
        data = self._read()
        if value:
            data[key] = value
        else:
            data.pop(key, None)
        os.makedirs(paths.CONFIG_DIR, exist_ok=True)
        tmp = paths.SECRETS_FALLBACK + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, paths.SECRETS_FALLBACK)


def read_public() -> dict:
    """Відкриті поля з settings.json, без звернення до сховища паролів. Окремо від AppSettings.load,
    бо його щокілька секунд читає й легкий фоновий процес (services/player_watch.py)."""
    try:
        with open(paths.SETTINGS, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        log.error("читання налаштувань", e)
        return {}
    # До появи режиму «разом із Sidra» автозапуск був прапорцем start_on_login.
    if "autostart" not in data and data.get("start_on_login"):
        data["autostart"] = "login"
    return {k: data[k] for k in AppSettings._PUBLIC if k in data}


def _open_store():
    try:
        return SecretStore(), True
    except SecretStoreUnavailable as e:
        log.write(f"Системне сховище паролів недоступне, секрети — у файлі з правами 600: {e}")
        return _FileSecrets(), False


@dataclass
class AppSettings:
    api_key: str = ""
    user_name: str = ""
    # Автозапуск: "off", "login" (під час входу в систему) або "player" (коли запускається Sidra).
    # Див. services/autostart.py.
    autostart: str = "off"
    scrobbling_enabled: bool = True
    # Шина MPRIS плеєра, якого слухаємо (після «org.mpris.MediaPlayer2.»). У вікні не показується:
    # змінити можна вручну в settings.json, якщо Sidra колись перейменує себе.
    player: str = DEFAULT_PLAYER
    # Секрети тримаємо в пам'яті, у JSON вони не потрапляють.
    api_secret: str = ""
    session_key: str = ""

    _PUBLIC = ("api_key", "user_name", "autostart", "scrobbling_enabled", "player")

    def __post_init__(self) -> None:
        self._store = None
        self.secure_storage = True

    @classmethod
    def load(cls) -> AppSettings:
        s = cls()
        for k, v in read_public().items():
            setattr(s, k, v)
        s._store, s.secure_storage = _open_store()
        try:
            s.api_secret = s._store.get("api_secret")
            s.session_key = s._store.get("session_key")
        except SecretStoreUnavailable as e:
            # Сховище заблоковане й діалог скасували — працюємо без входу, черга копиться.
            log.error("читання секретів", e)
        return s

    def save(self) -> None:
        os.makedirs(paths.CONFIG_DIR, exist_ok=True)
        tmp = paths.SETTINGS + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({k: getattr(self, k) for k in self._PUBLIC}, f, ensure_ascii=False, indent=2)
        os.replace(tmp, paths.SETTINGS)
        if self._store is None:
            self._store, self.secure_storage = _open_store()
        try:
            self._store.set("api_secret", self.api_secret)
            self._store.set("session_key", self.session_key)
        except SecretStoreUnavailable as e:
            log.error("збереження секретів", e)
            raise
