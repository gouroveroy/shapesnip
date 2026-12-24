"""Conversions between Qt images and numpy arrays."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImage


def to_rgb(image: QImage) -> np.ndarray:
    """An independent height x width x 3 uint8 array."""
    converted = image.convertToFormat(QImage.Format.Format_RGB888)
    height, width, stride = converted.height(), converted.width(), converted.bytesPerLine()
    data = np.frombuffer(converted.constBits(), np.uint8, count=stride * height)
    return data.reshape(height, stride)[:, : width * 3].reshape(height, width, 3).copy()


def to_alpha(image: QImage) -> np.ndarray:
    """The alpha channel as a height x width uint8 array."""
    converted = image.convertToFormat(QImage.Format.Format_Alpha8)
    height, width, stride = converted.height(), converted.width(), converted.bytesPerLine()
    data = np.frombuffer(converted.constBits(), np.uint8, count=stride * height)
    return data.reshape(height, stride)[:, :width].copy()


def to_png(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError("The image could not be encoded as PNG")
    buffer.close()
    return data.data()
