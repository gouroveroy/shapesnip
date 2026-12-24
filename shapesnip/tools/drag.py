"""Shapes drawn by dragging out their bounding box."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath

from ..stencils import DEFAULT, STENCILS
from .base import Tool

MIN_SIZE = 3


class DragTool(Tool):
    hint = "Drag to draw. Hold Shift while dragging for equal sides."

    def __init__(self) -> None:
        super().__init__()
        self._start = QPointF()
        self._rect = QRectF()

    def shape(self, rect: QRectF) -> QPainterPath:
        raise NotImplementedError

    def press(self, point: QPointF) -> None:
        self.active = True
        self._start = QPointF(point)
        self._rect = QRectF(point, point)

    def move(self, point: QPointF, constrain: bool = False) -> None:
        dx, dy = point.x() - self._start.x(), point.y() - self._start.y()
        if constrain:
            side = max(abs(dx), abs(dy))
            dx, dy = (side if dx >= 0 else -side), (side if dy >= 0 else -side)
        self._rect = QRectF(self._start, self._start + QPointF(dx, dy)).normalized()

    def release(self, point: QPointF, constrain: bool = False) -> QPainterPath | None:
        self.move(point, constrain)
        self.active = False
        if self._rect.width() < MIN_SIZE or self._rect.height() < MIN_SIZE:
            return None
        return self.shape(self._rect)

    def preview(self) -> QPainterPath:
        return self.shape(self._rect) if self.active else QPainterPath()


class RectTool(DragTool):
    name = "rect"
    label = "Rectangle"

    def shape(self, rect: QRectF) -> QPainterPath:
        path = QPainterPath()
        path.addRect(rect)
        return path


class EllipseTool(DragTool):
    name = "ellipse"
    label = "Ellipse"

    def shape(self, rect: QRectF) -> QPainterPath:
        path = QPainterPath()
        path.addEllipse(rect)
        return path


class StencilTool(DragTool):
    name = "stencil"
    label = "Shapes"

    def __init__(self) -> None:
        super().__init__()
        self.stencil = DEFAULT

    def shape(self, rect: QRectF) -> QPainterPath:
        return STENCILS[self.stencil].fit(rect)
