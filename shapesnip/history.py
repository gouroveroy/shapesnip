"""Past snips, kept on this computer and searchable by the text inside them."""

from __future__ import annotations

import logging
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtGui import QImage

from .imaging import to_png
from .paths import data_dir, history_dir

log = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS snips (
    id INTEGER PRIMARY KEY,
    created TEXT NOT NULL,
    file TEXT NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    text TEXT NOT NULL DEFAULT ''
)
"""


@dataclass(frozen=True)
class Snip:
    id: int
    created: datetime
    file: Path
    width: int
    height: int
    text: str


class History:
    def __init__(self, folder: Path | None = None, database: Path | None = None):
        self._folder = folder or history_dir()
        self._database = database or data_dir() / "history.db"
        with closing(self._connect()) as db, db:
            db.execute(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._database, timeout=10)

    def add(self, image: QImage, limit: int = 200) -> int:
        name = f"{uuid.uuid4().hex}.png"
        (self._folder / name).write_bytes(to_png(image))
        with closing(self._connect()) as db, db:
            cursor = db.execute(
                "INSERT INTO snips (created, file, width, height) VALUES (?, ?, ?, ?)",
                (datetime.now().isoformat(timespec="seconds"), name, image.width(), image.height()),
            )
            number = cursor.lastrowid
        self._prune(limit)
        assert number is not None
        return number

    def set_text(self, number: int, text: str) -> None:
        with closing(self._connect()) as db, db:
            db.execute("UPDATE snips SET text = ? WHERE id = ?", (text, number))

    def search(self, query: str = "", limit: int = 500) -> list[Snip]:
        """Newest first. Every word in the query must appear in the snip's text."""
        words = query.split()
        where = " AND ".join(r"text LIKE ? ESCAPE '\'" for _ in words) or "1"
        values = ["%" + w.replace("\\", r"\\").replace("%", r"\%").replace("_", r"\_") + "%" for w in words]
        with closing(self._connect()) as db:
            rows = db.execute(
                f"SELECT id, created, file, width, height, text FROM snips WHERE {where} ORDER BY id DESC LIMIT ?",
                (*values, limit),
            ).fetchall()
        return [Snip(r[0], datetime.fromisoformat(r[1]), self._folder / r[2], r[3], r[4], r[5]) for r in rows]

    def delete(self, numbers: list[int]) -> None:
        with closing(self._connect()) as db, db:
            for number in numbers:
                row = db.execute("SELECT file FROM snips WHERE id = ?", (number,)).fetchone()
                if row:
                    self._remove_file(row[0])
                    db.execute("DELETE FROM snips WHERE id = ?", (number,))

    def clear(self) -> None:
        with closing(self._connect()) as db:
            numbers = [row[0] for row in db.execute("SELECT id FROM snips")]
        self.delete(numbers)

    def _prune(self, limit: int) -> None:
        with closing(self._connect()) as db:
            rows = db.execute("SELECT id FROM snips ORDER BY id DESC LIMIT -1 OFFSET ?", (limit,)).fetchall()
        self.delete([row[0] for row in rows])

    def _remove_file(self, name: str) -> None:
        try:
            (self._folder / name).unlink(missing_ok=True)
        except OSError as error:
            log.warning("A history image could not be deleted: %s", error)
