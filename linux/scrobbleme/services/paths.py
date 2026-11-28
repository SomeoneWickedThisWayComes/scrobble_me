# Де застосунок тримає файли — за специфікацією XDG, як прийнято в Linux:
#   ~/.config/scrobbleme/settings.json        налаштування (без секретів)
#   ~/.local/share/scrobbleme/queue.json      черга скроблів
#   ~/.local/share/scrobbleme/log.txt         журнал
# Використовується settings.py, log.py, ui/app.py. Шляхи описані в README.md.
from __future__ import annotations

import os

APP = "scrobbleme"


def _xdg(var: str, default: str) -> str:
    base = os.environ.get(var) or os.path.expanduser(default)
    return os.path.join(base, APP)


CONFIG_DIR = _xdg("XDG_CONFIG_HOME", "~/.config")
DATA_DIR = _xdg("XDG_DATA_HOME", "~/.local/share")
SETTINGS = os.path.join(CONFIG_DIR, "settings.json")
# Запасне сховище секретів, якщо системного немає (див. settings.py).
SECRETS_FALLBACK = os.path.join(CONFIG_DIR, "secrets.json")
QUEUE = os.path.join(DATA_DIR, "queue.json")
LOG = os.path.join(DATA_DIR, "log.txt")
AUTOSTART_DIR = os.path.join(
    os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "autostart"
)
