from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from itertools import groupby

from PySide6.QtGui import QImage


class OcrError(RuntimeError):
    """Recognition failed. The message is written for the user."""


@dataclass(frozen=True)
class Word:
    """A recognised word and its box, in pixels of the image that was read."""

    text: str
    x: float
    y: float
    width: float
    height: float
    line: int


class OcrEngine:
    name = ""

    def recognize(self, image: QImage) -> list[Word]:
        raise NotImplementedError


def _no_space(character: str) -> bool:
    """Chinese and Japanese are written without spaces between words."""
    name = unicodedata.name(character, "")
    return name.startswith(("CJK", "HIRAGANA", "KATAKANA", "FULLWIDTH", "IDEOGRAPHIC"))


def compose(words: list[Word]) -> str:
    """Join words back into lines of text."""
    lines = []
    for _, group in groupby(words, key=lambda word: word.line):
        line = ""
        for word in group:
            if not word.text:
                continue
            if line and not (_no_space(line[-1]) and _no_space(word.text[0])):
                line += " "
            line += word.text
        if line:
            lines.append(line)
    return "\n".join(lines)
