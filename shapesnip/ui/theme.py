"""Colours and icons. Icons are drawn in code, so there are no image files to ship."""

from __future__ import annotations

from collections.abc import Callable
from functools import cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from ..stencils import STENCILS

PANEL = "#17181c"
PANEL_HOVER = "#2b2d35"
LINE = "#363943"
TEXT = "#eceef2"
MUTED = "#a4a9b5"
ACCENT = "#ff7a45"
ON_ACCENT = "#1d0f08"

PANEL_STYLE = f"""
QFrame#panel {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 10px; }}
QToolButton {{ color: {TEXT}; background: transparent; border: none; border-radius: 6px; }}
QToolButton {{ padding: 6px; font-size: 13px; }}
QToolButton:hover {{ background: {PANEL_HOVER}; }}
QToolButton:focus {{ border: 1px solid {MUTED}; }}
QToolButton:checked {{ background: {ACCENT}; color: {ON_ACCENT}; }}
QToolButton[primary="true"] {{ background: {ACCENT}; color: {ON_ACCENT}; font-weight: 600; }}
QToolButton[popupMode="1"] {{ padding-right: 18px; }}
QToolButton::menu-button {{ border: none; width: 16px; }}
QFrame#divider {{ background: {LINE}; }}
QLabel {{ color: {MUTED}; font-size: 12px; background: transparent; }}
QMenu {{ background: {PANEL}; color: {TEXT}; border: 1px solid {LINE}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px 6px 8px; border-radius: 4px; }}
QMenu::item:selected {{ background: {PANEL_HOVER}; }}
"""

_BOX = QRectF(3.5, 3.5, 17, 17)


def _line(painter: QPainter, *points: tuple[float, float], closed: bool = False) -> None:
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(*point)
    if closed:
        path.closeSubpath()
    painter.drawPath(path)


def _rect(p: QPainter) -> None:
    p.drawRect(QRectF(3.5, 5.5, 17, 13))


def _ellipse(p: QPainter) -> None:
    p.drawEllipse(QRectF(3, 5, 18, 14))


def _polygon(p: QPainter) -> None:
    corners = [(5, 9), (13, 4), (20, 11), (16, 20), (6, 18)]
    _line(p, *corners, closed=True)
    p.setBrush(p.pen().color())
    for x, y in corners:
        p.drawEllipse(QPointF(x, y), 1.3, 1.3)


def _lasso(p: QPainter) -> None:
    path = QPainterPath(QPointF(9, 17))
    path.cubicTo(1, 15, 2, 5, 11, 4.5)
    path.cubicTo(21, 4, 23, 14, 14, 16)
    path.cubicTo(9, 17, 6, 20, 10, 21)
    p.drawPath(path)


def _smart(p: QPainter) -> None:
    _line(p, (4, 20), (13, 11))
    for x, y, r in ((16, 7, 4), (8, 5.5, 2), (19.5, 15.5, 2)):
        _line(p, (x - r, y), (x + r, y))
        _line(p, (x, y - r), (x, y + r))


def _new(p: QPainter) -> None:
    pen = QPen(p.pen())
    pen.setDashPattern([2.2, 2.4])
    p.setPen(pen)
    p.drawRect(QRectF(4.5, 4.5, 15, 15))


def _add(p: QPainter) -> None:
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    path.addRect(QRectF(3.5, 3.5, 11, 11))
    path.addRect(QRectF(9.5, 9.5, 11, 11))
    p.drawPath(path.simplified())


def _subtract(p: QPainter) -> None:
    _line(p, (3.5, 3.5), (14.5, 3.5), (14.5, 9.5), (9.5, 9.5), (9.5, 14.5), (3.5, 14.5), closed=True)
    pen = QPen(p.pen())
    pen.setStyle(Qt.PenStyle.DotLine)
    p.setPen(pen)
    p.drawRect(QRectF(9.5, 9.5, 11, 11))


def _copy(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(8.5, 8.5, 12, 12), 2, 2)
    _line(p, (5, 15.5), (3.5, 15.5), (3.5, 3.5), (15.5, 3.5), (15.5, 5))


def _save(p: QPainter) -> None:
    _line(p, (12, 3.5), (12, 14.5))
    _line(p, (7.5, 10.5), (12, 15), (16.5, 10.5))
    _line(p, (4, 16), (4, 20.5), (20, 20.5), (20, 16))


def _text(p: QPainter) -> None:
    _line(p, (5, 8), (5, 5), (19, 5), (19, 8))
    _line(p, (12, 5), (12, 19.5))
    _line(p, (9, 19.5), (15, 19.5))


def _pin(p: QPainter) -> None:
    _line(p, (8, 3.5), (16, 3.5))
    _line(p, (9.5, 3.5), (9.5, 10), (6.5, 14), (17.5, 14), (14.5, 10), (14.5, 3.5))
    _line(p, (12, 14), (12, 21))


def _close(p: QPainter) -> None:
    _line(p, (6, 6), (18, 18))
    _line(p, (18, 6), (6, 18))


def _outline(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(3.5, 3.5, 17, 17), 5, 5)
    p.setBrush(p.pen().color())
    p.drawRoundedRect(QRectF(8, 8, 8, 8), 2, 2)


def _shadow(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(3.5, 3.5, 12.5, 12.5), 2.5, 2.5)
    pen = QPen(p.pen())
    pen.setWidthF(3)
    p.setPen(pen)
    _line(p, (19.5, 8.5), (19.5, 19.5), (8.5, 19.5))


_DRAWINGS: dict[str, Callable[[QPainter], None]] = {
    "rect": _rect, "ellipse": _ellipse, "polygon": _polygon, "lasso": _lasso, "smart": _smart,
    "new": _new, "add": _add, "subtract": _subtract, "copy": _copy, "save": _save, "text": _text,
    "pin": _pin, "close": _close, "outline": _outline, "shadow": _shadow,
}  # fmt: skip


def _pixmap(name: str, color: str) -> QPixmap:
    scale = 3
    pixmap = QPixmap(24 * scale, 24 * scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(scale, scale)
    pen = QPen(QColor(color), 1.7)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    if name in STENCILS:
        painter.drawPath(STENCILS[name].fit(_BOX))
    else:
        _DRAWINGS[name](painter)
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    return pixmap


@cache
def icon(name: str, primary: bool = False) -> QIcon:
    """An icon for the dark panel. It turns dark when its button is highlighted."""
    result = QIcon()
    result.addPixmap(_pixmap(name, ON_ACCENT if primary else TEXT), QIcon.Mode.Normal, QIcon.State.Off)
    result.addPixmap(_pixmap(name, ON_ACCENT), QIcon.Mode.Normal, QIcon.State.On)
    return result


def draw_logo(painter: QPainter, size: float) -> None:
    """A dashed star-shaped cut-out on a warm tile."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    unit = size / 64
    tile = QPainterPath()
    tile.addRoundedRect(QRectF(2 * unit, 2 * unit, 60 * unit, 60 * unit), 14 * unit, 14 * unit)
    painter.fillPath(tile, QColor(ACCENT))
    star = STENCILS["star"].fit(QRectF(11 * unit, 10 * unit, 42 * unit, 41 * unit))
    painter.fillPath(star, QColor("#ffffff"))
    pen = QPen(QColor(ON_ACCENT), 3 * unit)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    if size >= 48:
        pen.setDashPattern([2.4, 1.7])
    painter.setPen(pen)
    painter.drawPath(star)


def logo_pixmap(size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    draw_logo(painter, size)
    painter.end()
    return pixmap


@cache
def app_icon() -> QIcon:
    result = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        result.addPixmap(logo_pixmap(size))
    return result
