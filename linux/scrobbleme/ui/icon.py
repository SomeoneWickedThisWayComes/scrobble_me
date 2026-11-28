# Значок застосунку: червоне коло (колір last.fm) з білою нотою — як у Windows-версії.
# Малюється в коді для трею й вікон; для меню застосунків є такий самий packaging/scrobbleme.svg.
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap

RED = QColor(0xD5, 0x10, 0x07)


def _draw(size: int, paused: bool) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 32.0
    p.setPen(Qt.NoPen)
    # На паузі значок сірий — щоб у треї було видно, що скроблінг вимкнено.
    p.setBrush(QColor(0x88, 0x88, 0x88) if paused else RED)
    p.drawEllipse(QRectF(1 * s, 1 * s, 30 * s, 30 * s))

    # Нота «♪» контуром, а не символом шрифту: не залежить від встановлених шрифтів.
    p.setBrush(Qt.white)
    p.drawEllipse(QPointF(12.5 * s, 21.5 * s), 4.2 * s, 3.4 * s)
    p.drawRect(QRectF(15.2 * s, 7.5 * s, 2.2 * s, 14.5 * s))
    flag = QPainterPath()
    flag.moveTo(17.2 * s, 7.5 * s)
    flag.cubicTo(19.5 * s, 9.5 * s, 23.5 * s, 10.5 * s, 22.5 * s, 15.5 * s)
    flag.cubicTo(21.8 * s, 13.2 * s, 19.5 * s, 12.2 * s, 17.2 * s, 12.0 * s)
    flag.closeSubpath()
    p.drawPath(flag)
    p.end()
    return pm


def app_icon(paused: bool = False) -> QIcon:
    icon = QIcon()
    for size in (16, 22, 24, 32, 48, 64, 128):
        icon.addPixmap(_draw(size, paused))
    return icon
