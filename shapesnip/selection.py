"""What the user has selected: a list of shapes that add to or cut from each other.

Shapes are combined by painting them into a mask rather than by path boolean
operations. That is exact for every shape, including self-crossing lassos and
outlines with hundreds of points from smart select.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QTransform

from .imaging import to_alpha

ADD = "add"
SUBTRACT = "subtract"


@dataclass(frozen=True)
class Region:
    mode: str
    path: QPainterPath


def mask_to_path(mask: np.ndarray, smooth: float = 0.8, min_area: float = 16) -> QPainterPath:
    """Trace a boolean or uint8 mask into a path. Holes are kept."""
    binary = (np.asarray(mask) > 0).astype(np.uint8)
    contours, _ = cv2.findContours(binary, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.OddEvenFill)
    for contour in contours:
        if cv2.contourArea(contour) < min_area:
            continue
        points = cv2.approxPolyDP(contour, smooth, True).reshape(-1, 2)
        if len(points) < 3:
            continue
        # Contours run through pixel centres.
        path.moveTo(float(points[0][0]) + 0.5, float(points[0][1]) + 0.5)
        for x, y in points[1:]:
            path.lineTo(float(x) + 0.5, float(y) + 0.5)
        path.closeSubpath()
    return path


class Selection:
    def __init__(self, regions: list[Region] | None = None):
        self._regions: list[Region] = list(regions or [])
        self._outline: QPainterPath | None = None

    @property
    def regions(self) -> tuple[Region, ...]:
        return tuple(self._regions)

    def __len__(self) -> int:
        return len(self._regions)

    def is_empty(self) -> bool:
        return not self._regions or self.bounds().isEmpty()

    def replace(self, path: QPainterPath) -> None:
        self._regions = [Region(ADD, QPainterPath(path))]
        self._outline = None

    def add(self, path: QPainterPath) -> None:
        self._regions.append(Region(ADD, QPainterPath(path)))
        self._outline = None

    def subtract(self, path: QPainterPath) -> None:
        if self._regions:
            self._regions.append(Region(SUBTRACT, QPainterPath(path)))
            self._outline = None

    def undo(self) -> None:
        if self._regions:
            self._regions.pop()
            self._outline = None

    def clear(self) -> None:
        self._regions.clear()
        self._outline = None

    def transformed(self, transform: QTransform) -> Selection:
        moved = Selection([Region(r.mode, transform.map(r.path)) for r in self._regions])
        if self._outline is not None:
            moved._outline = transform.map(self._outline)
        return moved

    def translated(self, dx: float, dy: float) -> Selection:
        return self.transformed(QTransform.fromTranslate(dx, dy))

    def _paint(self, target: QRect) -> QImage:
        mask = QImage(target.size(), QImage.Format.Format_ARGB32_Premultiplied)
        mask.fill(Qt.GlobalColor.transparent)
        painter = QPainter(mask)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(-target.topLeft())
        for region in self._regions:
            painter.setCompositionMode(
                QPainter.CompositionMode.CompositionMode_SourceOver
                if region.mode == ADD
                else QPainter.CompositionMode.CompositionMode_DestinationOut
            )
            painter.fillPath(region.path, QColor("white"))
        painter.end()
        return mask

    def mask(self, target: QRect) -> QImage:
        """White where selected, transparent elsewhere, covering the target rectangle."""
        return self._paint(target)

    def _added_bounds(self) -> QRectF:
        bounds = QRectF()
        for region in self._regions:
            if region.mode == ADD:
                bounds = bounds.united(region.path.boundingRect())
        return bounds

    def outline(self) -> QPainterPath:
        """A path around the final shape, for drawing on screen."""
        if self._outline is None:
            if not self._regions:
                self._outline = QPainterPath()
            elif len(self._regions) == 1:
                self._outline = QPainterPath(self._regions[0].path)
            else:
                area = self._added_bounds().toAlignedRect().adjusted(-1, -1, 1, 1)
                if area.isEmpty():
                    self._outline = QPainterPath()
                else:
                    alpha = to_alpha(self._paint(area))
                    traced = mask_to_path(alpha > 127, smooth=0.6, min_area=2)
                    self._outline = QTransform.fromTranslate(area.x(), area.y()).map(traced)
                    self._outline.setFillRule(Qt.FillRule.OddEvenFill)
        return self._outline

    def bounds(self) -> QRectF:
        return self.outline().boundingRect()

    def contains(self, point: QPointF) -> bool:
        return self.outline().contains(point)
