"""The OCR engine built into Windows 10 and 11."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from winrt.runtime import ApartmentType, init_apartment
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine as WinRtEngine

from .base import OcrEngine, OcrError, Word

# Settings use Tesseract's codes. Windows expects BCP 47 tags.
_TAGS = {
    "ara": "ar", "chi_sim": "zh-Hans", "chi_tra": "zh-Hant", "ces": "cs", "dan": "da", "deu": "de",
    "ell": "el", "eng": "en", "fin": "fi", "fra": "fr", "hun": "hu", "ita": "it", "jpn": "ja",
    "kor": "ko", "nld": "nl", "nor": "nb", "pol": "pl", "por": "pt", "ron": "ro", "rus": "ru",
    "spa": "es", "swe": "sv", "tur": "tr",
}  # fmt: skip


def _start_com() -> None:
    init_apartment(ApartmentType.MULTI_THREADED)


# Windows only lets a thread wait for a result if it is in a "multi-threaded apartment".
# Qt puts the main thread in a single-threaded one, so all recognition runs on this thread.
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="windows-ocr", initializer=_start_com)


class WindowsOcr(OcrEngine):
    name = "Windows OCR"

    def __init__(self, languages: str = ""):
        self._engine = _worker.submit(self._create, languages).result()

    @staticmethod
    def _create(languages: str) -> WinRtEngine:
        engine = None
        codes = [part for part in re.split(r"[+,\s]+", languages) if part]
        for code in codes:
            language = Language(_TAGS.get(code, code))
            if WinRtEngine.is_language_supported(language):
                engine = WinRtEngine.try_create_from_language(language)
                break
        if codes and engine is None:
            raise OcrError(f"Windows has no OCR support installed for “{languages}”.")
        if engine is None:
            engine = WinRtEngine.try_create_from_user_profile_languages()
        if engine is None:
            raise OcrError("Windows has no OCR language installed.")
        return engine

    def recognize(self, image: QImage) -> list[Word]:
        try:
            return _worker.submit(self._read, image).result()
        except (OSError, RuntimeError) as error:
            if isinstance(error, OcrError):
                raise
            raise OcrError(f"Windows OCR failed: {error}") from error

    def _read(self, image: QImage) -> list[Word]:
        scale = 2.0 if max(image.width(), image.height()) < 1200 else 1.0
        limit = WinRtEngine.max_image_dimension
        scale = min(scale, limit / image.width(), limit / image.height())
        # The engine rejects very small images, so keep each side at 50 pixels or more.
        width, height = max(50, round(image.width() * scale)), max(50, round(image.height() * scale))
        sx, sy = width / image.width(), height / image.height()
        ready = image.scaled(
            width, height, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
        ).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        pixels = bytes(ready.constBits())  # 4 bytes a pixel, so rows have no padding
        bitmap = SoftwareBitmap.create_copy_from_buffer(pixels, BitmapPixelFormat.BGRA8, width, height)
        result = self._engine.recognize_async(bitmap).get()
        words = []
        for number, line in enumerate(result.lines):
            for word in line.words:
                box = word.bounding_rect
                words.append(Word(word.text, box.x / sx, box.y / sy, box.width / sx, box.height / sy, number))
        return words
