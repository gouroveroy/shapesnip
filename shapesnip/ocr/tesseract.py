"""Tesseract, run as a separate program."""

from __future__ import annotations

import csv
import io
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter

from ..imaging import to_png
from .base import OcrEngine, OcrError, Word

TIMEOUT = 60
MIN_CONFIDENCE = 30


def find_tesseract(configured: str = "") -> str | None:
    if configured:
        return configured if Path(configured).is_file() else None
    found = shutil.which("tesseract")
    if found:
        return found
    # Apps started from the desktop often miss the folders a terminal knows about.
    candidates = ["/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract", "/opt/local/bin/tesseract"]
    if sys.platform == "win32":
        folders = [os.environ.get(name) for name in ("ProgramFiles", "ProgramFiles(x86)")]
        if local := os.environ.get("LOCALAPPDATA"):
            folders.append(os.path.join(local, "Programs"))
        candidates = [os.path.join(folder, "Tesseract-OCR", "tesseract.exe") for folder in folders if folder]
    return next((path for path in candidates if Path(path).is_file()), None)


def _run(command: list[str], data: bytes | None = None) -> subprocess.CompletedProcess:
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    environment = dict(os.environ)
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        # A built app points this at its own libraries, which would break Tesseract.
        original = environment.pop("LD_LIBRARY_PATH_ORIG", None)
        environment.pop("LD_LIBRARY_PATH", None)
        if original:
            environment["LD_LIBRARY_PATH"] = original
    return subprocess.run(
        command, input=data, capture_output=True, timeout=TIMEOUT, creationflags=flags, env=environment, check=False
    )


class TesseractOcr(OcrEngine):
    name = "Tesseract"

    def __init__(self, languages: str = "", path: str = ""):
        program = find_tesseract(path)
        if program is None:
            raise OcrError("Tesseract was not found.")
        self._program = program
        self._languages = "+".join(part for part in re.split(r"[+,\s]+", languages) if part)

    def installed_languages(self) -> list[str]:
        output = _run([self._program, "--list-langs"]).stdout.decode("utf-8", "replace")
        return [line.strip() for line in output.splitlines()[1:] if line.strip()]

    def recognize(self, image: QImage) -> list[Word]:
        # Screen text is far smaller than the 300 dpi print Tesseract is trained on.
        scale = 1.0
        if max(image.width(), image.height()) < 2500:
            scale = 3.0 if image.height() < 120 else 2.0
        margin = 20
        enlarged = image.scaled(
            round(image.width() * scale),
            round(image.height() * scale),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        padded = _with_margin(enlarged, margin)

        command = [self._program, "stdin", "stdout"]
        if self._languages:
            command += ["-l", self._languages]
        layout = "6" if image.height() < 60 else "3"
        command += ["--dpi", "200", "--psm", layout, "tsv"]
        try:
            result = _run(command, to_png(padded))
        except subprocess.TimeoutExpired as error:
            raise OcrError("Tesseract took too long.") from error
        except OSError as error:
            raise OcrError(f"Tesseract could not be started: {error}") from error
        if result.returncode != 0:
            message = result.stderr.decode("utf-8", "replace").strip()
            if "Failed loading language" in message or "Error opening data file" in message:
                raise OcrError(f"Tesseract has no data for the language “{self._languages or 'eng'}”.")
            raise OcrError(f"Tesseract failed: {message[-200:] or result.returncode}")
        return _parse(result.stdout.decode("utf-8", "replace"), scale, margin)


def _with_margin(image: QImage, margin: int) -> QImage:
    """Text touching the edge is often missed, so surround it with its background colour."""
    padded = QImage(image.width() + margin * 2, image.height() + margin * 2, QImage.Format.Format_RGB32)
    padded.fill(image.pixelColor(0, 0))
    painter = QPainter(padded)
    painter.drawImage(margin, margin, image)
    painter.end()
    return padded


def _parse(tsv: str, scale: float, margin: int) -> list[Word]:
    words, lines = [], {}
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        text = (row.get("text") or "").strip()
        if row.get("level") != "5" or not text or float(row["conf"]) < MIN_CONFIDENCE:
            continue
        key = (row["block_num"], row["par_num"], row["line_num"])
        line = lines.setdefault(key, len(lines))
        x, y, width, height = (float(row[name]) for name in ("left", "top", "width", "height"))
        words.append(Word(text, (x - margin) / scale, (y - margin) / scale, width / scale, height / scale, line))
    return words
