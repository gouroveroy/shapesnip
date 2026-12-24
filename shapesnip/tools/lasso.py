from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainterPath

from .base import Tool

MIN_STEP = 2.0
MIN_SIZE = 4


class LassoTool(Tool):
    name = "lasso"
    label = "Freehand"
    hint = "Draw around the area. The shape closes when you let go."

    def __init__(self) -> None:
        super().__init__()
        self._points: list[QPointF] = []

    def press(self, point: QPointF) -> None:
        self.active = True
        self._points = [QPointF(point)]

    def move(self, point: QPointF, constrain: bool = False) -> None:
        if (point - self._points[-1]).manhattanLength() >= MIN_STEP:
            self._points.append(QPointF(point))

    def release(self, point: QPointF, constrain: bool = False) -> QPainterPath | None:
        self.move(point)
        self.active = False
        path = self._smooth()
        size = path.boundingRect()
        if len(self._points) < 3 or size.width() < MIN_SIZE or size.height() < MIN_SIZE:
            return None
        return path

    def _smooth(self) -> QPainterPath:
        """A closed curve through the midpoints, which hides mouse jitter."""
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.WindingFill)
        points = self._points
        if len(points) < 3:
            return path
        path.moveTo((points[-1] + points[0]) / 2)
        for index, point in enumerate(points):
            path.quadTo(point, (point + points[(index + 1) % len(points)]) / 2)
        path.closeSubpath()
        return path

    def preview(self) -> QPainterPath:
        path = QPainterPath()
        if self.active:
            path.moveTo(self._points[0])
            for point in self._points[1:]:
                path.lineTo(point)
        return path
