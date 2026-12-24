from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainterPath

from .base import Tool

SNAP = 10  # clicking this close to the first corner closes the shape


class PolygonTool(Tool):
    name = "polygon"
    label = "Polygon"
    hint = "Click each corner. Click the first corner, double-click or press Enter to close."
    drag_moves_selection = False

    def __init__(self) -> None:
        super().__init__()
        self._points: list[QPointF] = []
        self._cursor = QPointF()

    @property
    def points(self) -> list[QPointF]:
        return list(self._points)

    def press(self, point: QPointF) -> QPainterPath | None:
        if not self.active:
            self.active = True
            self._points = []
        elif len(self._points) >= 3 and (point - self._points[0]).manhattanLength() <= SNAP:
            return self.finish()
        if not self._points or (point - self._points[-1]).manhattanLength() > 2:
            self._points.append(QPointF(point))
        self._cursor = QPointF(point)
        return None

    def move(self, point: QPointF, constrain: bool = False) -> None:
        self._cursor = QPointF(point)

    def release(self, point: QPointF, constrain: bool = False) -> None:
        return None

    def finish(self) -> QPainterPath | None:
        if len(self._points) < 3:
            return None
        path = QPainterPath(self._points[0])
        path.setFillRule(Qt.FillRule.WindingFill)
        for point in self._points[1:]:
            path.lineTo(point)
        path.closeSubpath()
        self.cancel()
        return path

    def step_back(self) -> bool:
        if not self.active:
            return False
        self._points.pop()
        if not self._points:
            self.cancel()
        return True

    def cancel(self) -> None:
        super().cancel()
        self._points = []

    def preview(self) -> QPainterPath:
        path = QPainterPath()
        if self.active and self._points:
            path.moveTo(self._points[0])
            for point in self._points[1:]:
                path.lineTo(point)
            path.lineTo(self._cursor)
        return path
