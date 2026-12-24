"""User settings, stored as a small JSON file."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from .paths import config_dir, default_save_dir

log = logging.getLogger(__name__)


@dataclass
class Settings:
    hotkey: str = "Ctrl+Alt+S"
    save_dir: str = ""  # empty means Pictures/ShapeSnip

    outline: bool = False
    outline_width: int = 4
    outline_color: str = "#ffffff"
    shadow: bool = False

    ocr_engine: str = "auto"  # auto, system or tesseract
    ocr_languages: str = ""  # empty means automatic; Tesseract codes such as "eng+fra"
    tesseract_path: str = ""

    history_enabled: bool = True
    history_text: bool = True  # read the text in each snip so history is searchable
    history_limit: int = 200

    last_tool: str = "rect"
    last_stencil: str = "star"
    welcomed: bool = False

    @staticmethod
    def file() -> Path:
        return config_dir() / "settings.json"

    @classmethod
    def load(cls) -> Settings:
        settings = cls()
        try:
            raw = json.loads(cls.file().read_text("utf-8"))
        except FileNotFoundError:
            return settings
        except (OSError, ValueError) as error:
            log.warning("Settings could not be read, using defaults: %s", error)
            return settings
        if not isinstance(raw, dict):
            return settings
        for field in fields(cls):
            value = raw.get(field.name)
            # A hand-edited file may hold the wrong type; keep the default then.
            if type(value) is type(getattr(settings, field.name)):
                setattr(settings, field.name, value)
        settings.history_limit = max(1, settings.history_limit)
        settings.outline_width = min(40, max(1, settings.outline_width))
        return settings

    def save(self) -> None:
        path = self.file()
        temporary = path.with_suffix(".tmp")
        try:
            temporary.write_text(json.dumps(asdict(self), indent=2), "utf-8")
            os.replace(temporary, path)
        except OSError as error:
            log.error("Settings could not be saved: %s", error)

    def save_folder(self) -> Path:
        return Path(self.save_dir).expanduser() if self.save_dir else default_save_dir()
