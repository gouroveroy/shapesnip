"""Text recognition: the operating system's own engine, or Tesseract."""

from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage

from ..imaging import to_alpha
from ..mask import crop_rect
from ..selection import Selection
from ..settings import Settings
from .base import OcrEngine, OcrError, Word, compose

log = logging.getLogger(__name__)
__all__ = ["OcrEngine", "OcrError", "Word", "compose", "engines", "read_selection"]


def _system(settings: Settings) -> OcrEngine | None:
    try:
        if sys.platform == "win32":
            from .windows import WindowsOcr

            return WindowsOcr(settings.ocr_languages)
        if sys.platform == "darwin":
            from .macos import MacOcr

            return MacOcr(settings.ocr_languages)
    except (ImportError, OSError, OcrError) as error:
        log.warning("The system OCR engine is not available: %s", error)
    return None


def _tesseract(settings: Settings) -> OcrEngine | None:
    from .tesseract import TesseractOcr

    try:
        return TesseractOcr(settings.ocr_languages, settings.tesseract_path)
    except OcrError as error:
        log.info("Tesseract is not available: %s", error)
        return None


def engines(settings: Settings) -> list[OcrEngine]:
    """The engines to try, best first."""
    makers = {"system": [_system], "tesseract": [_tesseract]}.get(settings.ocr_engine, [_system, _tesseract])
    return [engine for make in makers if (engine := make(settings)) is not None]


def _missing_message(settings: Settings) -> str:
    if settings.ocr_engine == "system" and sys.platform.startswith("linux"):
        return "Linux has no built-in text recognition. Choose Tesseract in Settings."
    if settings.ocr_engine == "system":
        return "This computer's built-in text recognition is not available. Try Tesseract in Settings."
    return "No text recognition engine was found. Install Tesseract, then try again."


def read_selection(image: QImage, selection: Selection, settings: Settings) -> str:
    """The text inside the selection. Slow, so call it on a worker thread.

    Engines read the plain rectangular crop, because cut-off edges confuse them.
    Words whose centre falls outside the shape are then dropped.
    """
    area: QRect = crop_rect(selection, image)
    if area.isEmpty():
        return ""
    available = engines(settings)
    if not available:
        raise OcrError(_missing_message(settings))
    crop = image.copy(area)
    inside = to_alpha(selection.mask(area))

    failure: OcrError | None = None
    for engine in available:
        try:
            words = engine.recognize(crop)
        except OcrError as error:
            log.warning("%s failed: %s", engine.name, error)
            failure = error
            continue
        kept = []
        for word in words:
            x = min(inside.shape[1] - 1, max(0, round(word.x + word.width / 2)))
            y = min(inside.shape[0] - 1, max(0, round(word.y + word.height / 2)))
            if inside[y, x] > 127:
                kept.append(word)
        return compose(kept)
    raise failure or OcrError("Text recognition failed.")
