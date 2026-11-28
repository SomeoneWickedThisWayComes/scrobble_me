# Автозапуск через файл ~/.config/autostart/scrobbleme.desktop (стандарт XDG Autostart — розуміють
# і KDE, і GNOME). Викликається з вікна налаштувань. Три режими (AppSettings.autostart):
#   off    — файлу немає;
#   login  — під час входу в систему запускається сам застосунок, згорнутий у трей;
#   player — під час входу запускається лише легкий фоновий процес (player_watch.py), який
#            запускає застосунок, щойно з'являється Sidra. Чому так — docs/decisions.md, D-8.
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys

from . import log, paths

FILE = os.path.join(paths.AUTOSTART_DIR, "scrobbleme.desktop")

OFF, LOGIN, PLAYER = "off", "login", "player"
MODES = (OFF, LOGIN, PLAYER)

# Тека, у якій лежить пакет scrobbleme: /usr/share/scrobbleme у RPM або linux/ у репозиторії.
SRC_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def command(*args: str) -> list[str]:
    """Команда запуску застосунку: встановлений з RPM — /usr/bin/scrobbleme;
    з вихідних кодів — той самий Python і модуль."""
    exe = shutil.which("scrobbleme")
    if exe:
        return [exe, *args]
    return ["env", f"PYTHONPATH={SRC_DIR}", sys.executable, "-m", "scrobbleme", *args]


def spawn(*args: str) -> None:
    """Запустити окремий процес застосунку, не пов'язаний із поточним (переживе його вихід)."""
    subprocess.Popen(
        command(*args),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def apply(mode: str) -> None:
    if mode not in (LOGIN, PLAYER):
        try:
            os.remove(FILE)
        except FileNotFoundError:
            pass
        return
    flag = "--minimized" if mode == LOGIN else "--wait-for-player"
    os.makedirs(paths.AUTOSTART_DIR, exist_ok=True)
    with open(FILE, "w", encoding="utf-8") as f:
        f.write(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=ScrobbleMe\n"
            "Comment=Скроблінг Sidra в last.fm\n"
            f"Exec={shlex.join(command(flag))}\n"
            "Icon=scrobbleme\n"
            "Terminal=false\n"
            "X-GNOME-Autostart-enabled=true\n"
        )
    if mode == PLAYER:
        # Щоб режим працював одразу, а не з наступного входу. Другий такий процес сам завершиться.
        try:
            spawn("--wait-for-player")
        except OSError as e:
            log.error("запуск очікування Sidra", e)
