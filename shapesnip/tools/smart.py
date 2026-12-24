from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath

from .base import Tool

CLICK_SIZE = 6


class SmartTool(Tool):
    """Collects a click or a box. The overlay sends it to smart select."""

    name = "smart"
    label = "Smart select"
    hint = "Click an object, or drag a box around it."
    drag_moves_selection = False

    def __init__(self) -> None:
        super().__init__()
        self._start = QPointF()
        self._rect = QRectF()
        #: The finished request: a QPointF for a click or a QRectF for a box.
        self.request: QPointF | QRectF | None = None

    def press(self, point: QPointF) -> None:
        self.active = True
        self.request = None
        self._start = QPointF(point)
        self._rect = QRectF(point, point)

    def move(self, point: QPointF, constrain: bool = False) -> None:
        self._rect = QRectF(self._start, point).normalized()

    def release(self, point: QPointF, constrain: bool = False) -> None:
        self.move(point)
        self.active = False
        is_click = max(self._rect.width(), self._rect.height()) < CLICK_SIZE
        self.request = QPointF(self._start) if is_click else QRectF(self._rect)
        return None

    def preview(self) -> QPainterPath:
        path = QPainterPath()
        if self.active and max(self._rect.width(), self._rect.height()) >= CLICK_SIZE:
            path.addRect(self._rect)
        return path
