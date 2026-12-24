"""Getting a finished snip out of the app."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtGui import QGuiApplication, QImage

from .imaging import to_png


def file_name(when: datetime | None = None) -> str:
    return f"snip_{when or datetime.now():%Y%m%d_%H%M%S}.png"


def save_png(image: QImage, target: Path) -> Path:
    """Save without overwriting: a taken name gets a number added."""
    target.parent.mkdir(parents=True, exist_ok=True)
    data = to_png(image)
    candidate, number = target, 2
    while True:
        try:
            with candidate.open("xb") as file:
                file.write(data)
            return candidate
        except FileExistsError:
            candidate = target.with_stem(f"{target.stem}_{number}")
            number += 1


def copy_image(image: QImage) -> None:
    QGuiApplication.clipboard().setImage(image)


def copy_text(text: str) -> None:
    QGuiApplication.clipboard().setText(text)
