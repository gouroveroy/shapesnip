"""Ready-made shapes, drawn in a 1 x 1 box and stretched to fit.

To add your own, write a function that returns a QPainterPath inside the box
from (0, 0) to (1, 1) and add it to STENCILS.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QTransform


@dataclass(frozen=True)
class Stencil:
    label: str
    draw: Callable[[], QPainterPath]

    def fit(self, rect: QRectF) -> QPainterPath:
        """The shape stretched so that it touches every side of rect."""
        path = self.draw()
        box = path.boundingRect()
        transform = QTransform()
        transform.translate(rect.x(), rect.y())
        transform.scale(rect.width() / box.width(), rect.height() / box.height())
        transform.translate(-box.x(), -box.y())
        return transform.map(path)


def _polygon(points: list[tuple[float, float]]) -> QPainterPath:
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(QPointF(*point))
    path.closeSubpath()
    return path


def _regular(sides: int, start: float = -90) -> QPainterPath:
    angles = [math.radians(start + 360 * i / sides) for i in range(sides)]
    return _polygon([(0.5 + 0.5 * math.cos(a), 0.5 + 0.5 * math.sin(a)) for a in angles])


def _star(points: int = 5, inner: float = 0.42) -> QPainterPath:
    corners = []
    for i in range(points * 2):
        angle = math.radians(-90 + 180 * i / points)
        radius = 0.5 if i % 2 == 0 else 0.5 * inner
        corners.append((0.5 + radius * math.cos(angle), 0.5 + radius * math.sin(angle)))
    return _polygon(corners)


def _heart() -> QPainterPath:
    path = QPainterPath(QPointF(0.5, 0.27))
    path.cubicTo(0.44, 0.08, 0.29, 0.02, 0.19, 0.05)
    path.cubicTo(0.05, 0.09, -0.02, 0.24, 0.01, 0.4)
    path.cubicTo(0.06, 0.63, 0.3, 0.8, 0.5, 0.98)
    path.cubicTo(0.7, 0.8, 0.94, 0.63, 0.99, 0.4)
    path.cubicTo(1.02, 0.24, 0.95, 0.09, 0.81, 0.05)
    path.cubicTo(0.71, 0.02, 0.56, 0.08, 0.5, 0.27)
    path.closeSubpath()
    return path


def _rounded() -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, 1, 1), 0.16, 0.16)
    return path


def _bubble() -> QPainterPath:
    path = QPainterPath(QPointF(0.16, 0))
    path.lineTo(0.84, 0)
    path.quadTo(1, 0, 1, 0.16)
    path.lineTo(1, 0.6)
    path.quadTo(1, 0.76, 0.84, 0.76)
    path.lineTo(0.46, 0.76)
    path.lineTo(0.2, 1)
    path.lineTo(0.25, 0.76)
    path.lineTo(0.16, 0.76)
    path.quadTo(0, 0.76, 0, 0.6)
    path.lineTo(0, 0.16)
    path.quadTo(0, 0, 0.16, 0)
    path.closeSubpath()
    return path


def _cloud() -> QPainterPath:
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    path.addRoundedRect(QRectF(0.02, 0.5, 0.96, 0.4), 0.2, 0.2)
    path.addEllipse(QRectF(0.16, 0.25, 0.4, 0.5))
    path.addEllipse(QRectF(0.42, 0.1, 0.42, 0.62))
    return path.simplified()


def _arrow() -> QPainterPath:
    return _polygon([(0, 0.3), (0.55, 0.3), (0.55, 0), (1, 0.5), (0.55, 1), (0.55, 0.7), (0, 0.7)])


def _triangle() -> QPainterPath:
    return _polygon([(0.5, 0), (1, 1), (0, 1)])


def _diamond() -> QPainterPath:
    return _polygon([(0.5, 0), (1, 0.5), (0.5, 1), (0, 0.5)])


STENCILS: dict[str, Stencil] = {
    "star": Stencil("Star", _star),
    "heart": Stencil("Heart", _heart),
    "bubble": Stencil("Speech bubble", _bubble),
    "cloud": Stencil("Cloud", _cloud),
    "hexagon": Stencil("Hexagon", lambda: _regular(6, start=0)),
    "octagon": Stencil("Octagon", lambda: _regular(8, start=22.5)),
    "triangle": Stencil("Triangle", _triangle),
    "diamond": Stencil("Diamond", _diamond),
    "arrow": Stencil("Arrow", _arrow),
    "rounded": Stencil("Rounded box", _rounded),
}
DEFAULT = "star"
