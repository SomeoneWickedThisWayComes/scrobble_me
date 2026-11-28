# Головне віконце «Зараз грає»: обкладинка, трек, прогрес до скроблу, статус.
# Відкривається з трею; хрестик не закриває застосунок, а ховає вікно в трей.
# Розмір фіксований і невеликий — це інформер, а не повноцінний плеєр. Макет — як у Windows-версії.
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from ..core.models import TrackInfo
from .icon import RED

ART = 96


@dataclass
class NowPlayingView:
    track: TrackInfo | None
    is_playing: bool
    progress: float
    status: str
    error: str | None
    account: str


class _ElidedLabel(QLabel):
    """Підпис, що обрізає довгий текст трикрапкою, а не розтягує вікно."""

    def __init__(self) -> None:
        super().__init__()
        self._full = ""
        self.setMinimumWidth(10)

    def setText(self, text: str) -> None:  # noqa: N802 — назва з Qt
        self._full = text
        self.setToolTip(text)
        self._elide()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._elide()

    def _elide(self) -> None:
        super().setText(self.fontMetrics().elidedText(self._full, Qt.ElideRight, max(self.width(), 10)))


class MainWindow(QWidget):
    settings_requested = Signal()
    hidden_to_tray = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.allow_close = False
        # Якщо трею немає, ховати вікно нікуди — тоді хрестик просто закриває застосунок.
        self.hide_on_close = True
        self.setWindowTitle("ScrobbleMe — Sidra → last.fm")
        self.setFixedWidth(420)

        self._art = QLabel()
        self._art.setFixedSize(ART, ART)
        self._art.setAlignment(Qt.AlignCenter)
        self._placeholder()

        self._title = _ElidedLabel()
        f = self._title.font()
        f.setPointSizeF(f.pointSizeF() * 1.15)
        f.setBold(True)
        self._title.setFont(f)
        self._artist = _ElidedLabel()
        self._album = _ElidedLabel()
        self._album.setStyleSheet("color: palette(placeholder-text);")

        self._progress = QProgressBar()
        self._progress.setRange(0, 1000)
        self._progress.setTextVisible(False)
        self._progress.setFixedHeight(4)
        self._progress.setToolTip("Скільки лишилося до скроблу")
        self._progress.setStyleSheet(
            "QProgressBar { border: none; border-radius: 2px; background: palette(midlight); }"
            f"QProgressBar::chunk {{ border-radius: 2px; background: {RED.name()}; }}"
        )

        self._status = QLabel()
        self._status.setWordWrap(True)
        small = self._status.font()
        small.setPointSizeF(small.pointSizeF() * 0.92)
        self._status.setFont(small)
        self._error = QLabel()
        self._error.setWordWrap(True)
        self._error.setFont(small)
        self._error.setStyleSheet("color: #C62828;")
        self._error.hide()

        info = QVBoxLayout()
        info.setSpacing(2)
        info.addWidget(self._title)
        info.addWidget(self._artist)
        info.addWidget(self._album)
        info.addSpacing(8)
        info.addWidget(self._progress)
        info.addSpacing(4)
        info.addWidget(self._status)
        info.addWidget(self._error)
        info.addStretch(1)

        top = QHBoxLayout()
        top.setContentsMargins(12, 12, 12, 12)
        top.setSpacing(12)
        top.addWidget(self._art, 0, Qt.AlignTop)
        top.addLayout(info, 1)

        # Нижня панель: обліковий запис і кнопка налаштувань.
        bottom = QFrame()
        bottom.setFrameShape(QFrame.NoFrame)
        bottom.setAutoFillBackground(True)
        bottom.setBackgroundRole(bottom.backgroundRole().AlternateBase)
        bl = QHBoxLayout(bottom)
        bl.setContentsMargins(12, 6, 12, 6)
        self._account = _ElidedLabel()
        bl.addWidget(self._account, 1)
        settings = QPushButton("Налаштування")
        settings.clicked.connect(self.settings_requested)
        bl.addWidget(settings)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addLayout(top)
        root.addWidget(bottom)

    def _placeholder(self) -> None:
        self._art.setPixmap(QPixmap())
        self._art.setText("♪")
        self._art.setStyleSheet(
            "background: palette(midlight); border-radius: 6px; color: palette(mid); font-size: 40px;"
        )

    def set_artwork(self, pm: QPixmap | None) -> None:
        if pm is None or pm.isNull():
            self._placeholder()
            return
        ratio = self.devicePixelRatioF()
        side = int(ART * ratio)
        scaled = pm.scaled(side, side, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        # Обрізаємо по центру й заокруглюємо кути, як у Windows-версії.
        out = QPixmap(side, side)
        out.fill(Qt.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, side, side), 6 * ratio, 6 * ratio)
        p.setClipPath(clip)
        p.drawPixmap((side - scaled.width()) // 2, (side - scaled.height()) // 2, scaled)
        p.end()
        out.setDevicePixelRatio(ratio)
        self._art.setText("")
        self._art.setStyleSheet("")
        self._art.setPixmap(out)

    def render(self, v: NowPlayingView) -> None:  # noqa: A003 — назва як у Windows-версії
        if v.track is None:
            self._title.setText("Нічого не грає")
            self._artist.setText("")
            self._album.setText("")
        else:
            self._title.setText(v.track.title)
            self._artist.setText(v.track.artist)
            self._album.setText(v.track.album)
        self._progress.setValue(int(max(0.0, min(1.0, v.progress)) * 1000))
        self._status.setText(v.status)
        self._error.setText(v.error or "")
        self._error.setVisible(bool(v.error))
        self._account.setText(v.account)
        self.adjustSize()

    def show_and_activate(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, e) -> None:  # noqa: N802
        if self.allow_close or not self.hide_on_close:
            e.accept()
            return
        e.ignore()
        self.hide()
        self.hidden_to_tray.emit()
