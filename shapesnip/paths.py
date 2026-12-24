"""Where ShapeSnip keeps its files.

Set SHAPESNIP_HOME to keep everything in one folder (portable use, tests).
"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QStandardPaths


def _override() -> Path | None:
    value = os.environ.get("SHAPESNIP_HOME")
    return Path(value).expanduser() if value else None


def _base(location: QStandardPaths.StandardLocation) -> Path:
    base = _override()
    if base is None:
        base = Path(QStandardPaths.writableLocation(location)) / "ShapeSnip"
    base.mkdir(parents=True, exist_ok=True)
    return base


def config_dir() -> Path:
    return _base(QStandardPaths.StandardLocation.GenericConfigLocation)


def data_dir() -> Path:
    return _base(QStandardPaths.StandardLocation.GenericDataLocation)


def models_dir() -> Path:
    path = data_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def history_dir() -> Path:
    path = data_dir() / "history"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_save_dir() -> Path:
    override = _override()
    if override is not None:
        return override / "snips"
    pictures = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
    return Path(pictures or Path.home()) / "ShapeSnip"
