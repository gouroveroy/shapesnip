"""Apple's Vision framework, built into macOS."""

from __future__ import annotations

import re

import objc
import Vision
from Foundation import NSData
from PySide6.QtGui import QImage

from ..imaging import to_png
from .base import OcrEngine, OcrError, Word

# Settings use Tesseract's codes. Vision expects its own tags.
_TAGS = {
    "ara": "ar-SA", "chi_sim": "zh-Hans", "chi_tra": "zh-Hant", "deu": "de-DE", "eng": "en-US",
    "fra": "fr-FR", "ita": "it-IT", "jpn": "ja-JP", "kor": "ko-KR", "por": "pt-BR", "rus": "ru-RU",
    "spa": "es-ES", "tha": "th-TH", "ukr": "uk-UA", "vie": "vi-VT",
}  # fmt: skip


def _utf16_length(text: str) -> int:
    """NSString counts UTF-16 units, Python counts characters."""
    return len(text.encode("utf-16-le")) // 2


class MacOcr(OcrEngine):
    name = "Apple Vision"

    def __init__(self, languages: str = ""):
        self._languages = [_TAGS.get(code, code) for code in re.split(r"[+,\s]+", languages) if code]

    def recognize(self, image: QImage) -> list[Word]:
        with objc.autorelease_pool():
            png = to_png(image)
            data = NSData.dataWithBytes_length_(png, len(png))
            handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, {})
            request = Vision.VNRecognizeTextRequest.alloc().init()
            request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
            request.setUsesLanguageCorrection_(True)
            if self._languages:
                supported, _ = request.supportedRecognitionLanguagesAndReturnError_(None)
                usable = [tag for tag in self._languages if tag in (supported or [])]
                if not usable:
                    raise OcrError(f"macOS cannot read the language “{', '.join(self._languages)}”.")
                request.setRecognitionLanguages_(usable)
            elif hasattr(request, "setAutomaticallyDetectsLanguage_"):
                request.setAutomaticallyDetectsLanguage_(True)
            succeeded, error = handler.performRequests_error_([request], None)
            if not succeeded:
                raise OcrError(f"macOS text recognition failed: {error}")
            return self._words(request.results() or [], image.width(), image.height())

    @staticmethod
    def _words(observations, width: int, height: int) -> list[Word]:
        words = []
        for number, observation in enumerate(observations):
            candidates = observation.topCandidates_(1)
            if not candidates:
                continue
            candidate = candidates[0]
            text = str(candidate.string())
            for match in re.finditer(r"\S+", text):
                span = (_utf16_length(text[: match.start()]), _utf16_length(match.group()))
                found, _ = candidate.boundingBoxForRange_error_(span, None)
                box = (found or observation).boundingBox()
                # Vision measures from the bottom left, as a fraction of the image.
                w, h = box.size.width * width, box.size.height * height
                x, y = box.origin.x * width, (1 - box.origin.y) * height - h
                words.append(Word(match.group(), x, y, w, h, number))
        return words
