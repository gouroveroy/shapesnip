"""Picks the best available method and keeps the slow parts cached."""

from __future__ import annotations

import logging
import threading

import numpy as np
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QImage, QPainterPath

from ..imaging import to_rgb
from ..selection import mask_to_path
from . import classic, model

log = logging.getLogger(__name__)
_sam = None
_sam_lock = threading.Lock()


def _load_sam():
    """The model is loaded once and shared by every screenshot."""
    global _sam
    with _sam_lock:
        if _sam is None and model.is_installed():
            from .sam import Sam

            _sam = Sam()
        return _sam


def unload() -> None:
    global _sam
    with _sam_lock:
        _sam = None


class SmartSelect:
    """Smart select for one frozen monitor. Call its methods on a worker thread."""

    def __init__(self, image: QImage):
        self._image = image
        self._rgb: np.ndarray | None = None
        self._embedding = None
        self._lock = threading.Lock()

    def prepare(self):
        """Encode the image ahead of time. Returns the model, or None without one."""
        with self._lock:
            if self._rgb is None:
                self._rgb = to_rgb(self._image)
            try:
                sam = _load_sam()
                if sam is not None and self._embedding is None:
                    self._embedding = sam.embed(self._rgb)
                return sam
            except Exception:  # noqa: BLE001 - a broken model must not break the tool
                log.exception("The AI model could not be used, falling back to OpenCV")
                return None

    def select(self, request: QPointF | QRectF) -> QPainterPath | None:
        """The outline of the object, in image pixels, or None if nothing stood out."""
        sam = self.prepare()
        assert self._rgb is not None
        if isinstance(request, QRectF):
            x, y, w, h = request.getRect()
            if sam is not None:
                mask = sam.select_fine(self._rgb, self._embedding, box=(x, y, x + w, y + h))
            else:
                mask = classic.select_box(self._rgb, (round(x), round(y), round(w), round(h)))
        else:
            point = (request.x(), request.y())
            if sam is not None:
                mask = sam.select_fine(self._rgb, self._embedding, point=point)
            else:
                mask = classic.select_click(self._rgb, (int(point[0]), int(point[1])))
        if mask is None:
            return None
        path = mask_to_path(mask)
        return None if path.isEmpty() else path
