"""Cut a selection out of a screenshot as a transparent image."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from .imaging import to_alpha
from .selection import Selection


@dataclass(frozen=True)
class Style:
    outline: bool = False
    outline_width: int = 4
    outline_color: str = "#ffffff"
    shadow: bool = False


def whole_pixels(rect: QRectF) -> QRect:
    """Every pixel the rectangle touches, ignoring rounding noise from scaled displays."""
    return rect.adjusted(0.02, 0.02, -0.02, -0.02).toAlignedRect()


def crop_rect(selection: Selection, image: QImage) -> QRect:
    """The selection's bounding box in whole pixels, kept inside the image."""
    return whole_pixels(selection.bounds()).intersected(image.rect())


def cut_out(image: QImage, selection: Selection, style: Style = Style()) -> QImage:
    """The selected pixels on a transparent background, cropped to the shape.

    The selection must be in the image's own pixel coordinates.
    """
    area = crop_rect(selection, image)
    if area.isEmpty():
        raise ValueError("The selection is empty")

    mask = selection.mask(area)
    shape = QImage(mask)
    painter = QPainter(shape)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.drawImage(QPointF(0, 0), image, area)
    painter.end()

    if style.outline or style.shadow:
        return _decorate(shape, mask, style)
    return shape


def _tinted(alpha: np.ndarray, color: QColor, opacity: float = 1.0) -> QImage:
    """An image of one colour whose transparency follows alpha."""
    height, width = alpha.shape
    scaled = alpha.astype(np.float32) * (color.alphaF() * opacity / 255.0)
    pixels = np.empty((height, width, 4), np.uint8)
    for channel, value in enumerate((color.blue(), color.green(), color.red(), 255)):
        pixels[..., channel] = np.round(scaled * value)
    pixels = np.ascontiguousarray(pixels)
    return QImage(pixels.data, width, height, width * 4, QImage.Format.Format_ARGB32_Premultiplied).copy()


def _decorate(shape: QImage, mask: QImage, style: Style) -> QImage:
    border = style.outline_width if style.outline else 0
    blur = max(6, round(max(shape.width(), shape.height()) * 0.02)) if style.shadow else 0
    drop = blur // 2
    margin = border + blur * 2 + drop

    alpha = cv2.copyMakeBorder(to_alpha(mask), margin, margin, margin, margin, cv2.BORDER_CONSTANT, value=0)
    if border:
        size = border * 2 + 1
        alpha = cv2.dilate(alpha, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size)))
        alpha = cv2.GaussianBlur(alpha, (3, 3), 0)  # soften the stepped edge

    result = QImage(alpha.shape[1], alpha.shape[0], QImage.Format.Format_ARGB32_Premultiplied)
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    if style.shadow:
        blurred = cv2.GaussianBlur(alpha, (0, 0), blur / 1.6)
        painter.drawImage(0, drop, _tinted(blurred, QColor(0, 0, 0), 0.45))
    if border:
        painter.drawImage(0, 0, _tinted(alpha, QColor(style.outline_color)))
    painter.drawImage(margin, margin, shape)
    painter.end()

    visible = cv2.boundingRect((to_alpha(result) > 2).astype(np.uint8))
    return result.copy(QRect(*visible))
