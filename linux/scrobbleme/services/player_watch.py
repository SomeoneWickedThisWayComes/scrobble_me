# Режим `scrobbleme --wait-for-player`: легкий фоновий процес без Qt, який запускається під час
# входу в систему (autostart.py, режим "player") і чекає на Sidra. Щойно Sidra з'являється
# на шині D-Bus, запускає ScrobbleMe, згорнутий у трей. Чому окремий процес — docs/decisions.md, D-8.
#
# - Запускає застосунок лише в момент появи Sidra: якщо ScrobbleMe закрили через трей, а Sidra
#   ще грає, повторно він не відкриється — тільки під час наступного запуску Sidra.
# - Якщо ScrobbleMe уже працює, другий запуск з --minimized мовчки завершується (ui/app.py).
# - Один процес на користувача (flock); завершується сам, коли в налаштуваннях вибрали інший режим.
from __future__ import annotations

import fcntl
import os
import tempfile
import time

import dbus

from . import autostart, log
from .mpris import DEFAULT_PLAYER, find_player
from .settings import read_public

# Раз на дві секунди: ScrobbleMe з'являється майже одразу після Sidra, а процес майже не працює.
POLL_SECONDS = 2.0
LOCK = os.path.join(
    os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir(), f"scrobbleme-watch-{os.getuid()}.lock"
)


def _player_running(state: dict, player: str) -> bool:
    try:
        if state.get("bus") is None:
            state["bus"] = dbus.SessionBus()
        return find_player(state["bus"], player) is not None
    except dbus.DBusException:
        state["bus"] = None  # шину перезапустили — під'єднаємось наново
        return False


def run() -> int:
    lock = open(LOCK, "w")  # noqa: SIM115 — тримаємо відкритим до виходу
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return 0  # уже чекає інший процес

    log.write("Очікування Sidra: запущено")
    state: dict = {}
    was_running = False
    while True:
        settings = read_public()
        if settings.get("autostart") != autostart.PLAYER:
            log.write("Очікування Sidra: вимкнено в налаштуваннях, завершуюсь")
            return 0
        running = _player_running(state, settings.get("player") or DEFAULT_PLAYER)
        if running and not was_running:
            log.write("Очікування Sidra: Sidra запущено, запускаю ScrobbleMe")
            try:
                autostart.spawn("--minimized")
            except OSError as e:
                log.error("запуск ScrobbleMe", e)
        was_running = running
        time.sleep(POLL_SECONDS)
