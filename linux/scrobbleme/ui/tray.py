# Значок у системному треї з контекстним меню. Створюється в ui/app.py.
# QSystemTrayIcon у KDE працює через StatusNotifierItem — рідний трей Plasma, у тому числі на Wayland.
# У GNOME трей з'являється лише з розширенням AppIndicator; без нього app.py просто не ховає вікно.
from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .icon import app_icon

MAX_TOOLTIP = 120


class TrayIcon(QObject):
    open_requested = Signal()
    settings_requested = Signal()
    pause_toggled = Signal()
    exit_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._icon = QSystemTrayIcon(app_icon())
        self._icon.setToolTip("ScrobbleMe")

        menu = QMenu()
        open_action = QAction("Відкрити", menu)
        f = open_action.font()
        f.setBold(True)
        open_action.setFont(f)
        open_action.triggered.connect(self.open_requested)
        menu.addAction(open_action)
        settings_action = QAction("Налаштування…", menu)
        settings_action.triggered.connect(self.settings_requested)
        menu.addAction(settings_action)
        self._pause = QAction("Призупинити скроблінг", menu)
        self._pause.triggered.connect(self.pause_toggled)
        menu.addAction(self._pause)
        menu.addSeparator()
        exit_action = QAction("Вийти", menu)
        exit_action.triggered.connect(self.exit_requested)
        menu.addAction(exit_action)
        self._menu = menu  # тримаємо посилання, інакше Python прибере меню
        self._icon.setContextMenu(menu)

        # Лівий клік — відкрити віконце; правий — меню (стандартна поведінка трею).
        self._icon.activated.connect(self._on_activated)
        self._icon.show()

    @staticmethod
    def available() -> bool:
        return QSystemTrayIcon.isSystemTrayAvailable()

    def _on_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.Trigger:
            self.open_requested.emit()

    def set_tooltip(self, text: str) -> None:
        if len(text) > MAX_TOOLTIP:
            text = text[: MAX_TOOLTIP - 1] + "…"
        self._icon.setToolTip(text)

    def set_paused(self, paused: bool) -> None:
        self._pause.setText("Відновити скроблінг" if paused else "Призупинити скроблінг")
        self._icon.setIcon(app_icon(paused))

    def show_message(self, title: str, text: str) -> None:
        self._icon.showMessage(title, text, app_icon(), 4000)

    def hide(self) -> None:
        self._icon.hide()
