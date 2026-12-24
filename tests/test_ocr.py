import sys

import pytest
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath

from shapesnip import ocr
from shapesnip.ocr.base import OcrEngine, OcrError, Word, compose
from shapesnip.ocr.tesseract import TesseractOcr, _parse, find_tesseract
from shapesnip.selection import Selection
from shapesnip.settings import Settings

pytestmark = pytest.mark.usefixtures("qapp")
needs_tesseract = pytest.mark.skipif(find_tesseract() is None, reason="Tesseract is not installed")


def page(*lines, size=22):
    image = QImage(620, 60 + 50 * len(lines), QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    font = QFont("DejaVu Sans" if sys.platform.startswith("linux") else "Arial")
    font.setPixelSize(size)
    painter.setFont(font)
    painter.setPen(QColor("#202020"))
    for number, line in enumerate(lines):
        painter.drawText(30, 55 + 50 * number, line)
    painter.end()
    return image


def selecting(*rect):
    path = QPainterPath()
    path.addRect(QRectF(*rect))
    selection = Selection()
    selection.replace(path)
    return selection


def test_compose_spaces_and_lines():
    words = [
        Word("Hello", 0, 0, 1, 1, 0),
        Word("there", 0, 0, 1, 1, 0),
        Word("世界", 0, 0, 1, 1, 1),
        Word("你好", 0, 0, 1, 1, 1),
    ]
    assert compose(words) == "Hello there\n世界你好"


def test_parse_undoes_scaling_and_margin():
    header = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
    rows = '5\t1\t1\t1\t1\t1\t60\t40\t100\t20\t95.1\t"quoted\n5\t1\t1\t1\t1\t2\t200\t40\t10\t20\t3.0\tnoise\n'
    (word,) = _parse(header + rows, scale=2, margin=20)
    assert (word.text, word.x, word.y, word.width) == ('"quoted', 20, 10, 50)


@needs_tesseract
def test_tesseract_reads_small_screen_text():
    words = TesseractOcr("eng").recognize(page("Bring water and 3 maps", size=15))
    assert compose(words) == "Bring water and 3 maps"


@needs_tesseract
def test_only_words_inside_the_shape_are_kept():
    image = page("Alpha Bravo Charlie", "Delta Echo Foxtrot")
    selection = selecting(0, 0, 620, 160)
    cut = QPainterPath()
    cut.addRect(QRectF(0, 75, 620, 100))
    selection.subtract(cut)
    settings = Settings(ocr_engine="tesseract", ocr_languages="eng")
    assert ocr.read_selection(image, selection, settings) == "Alpha Bravo Charlie"


@needs_tesseract
def test_missing_language_is_explained():
    with pytest.raises(OcrError, match="xyz"):
        TesseractOcr("xyz").recognize(page("Hello"))


def test_no_engine_is_explained(monkeypatch):
    monkeypatch.setattr(ocr, "engines", lambda settings: [])
    with pytest.raises(OcrError, match="Install Tesseract"):
        ocr.read_selection(page("Hello"), selecting(0, 0, 100, 60), Settings())


def test_second_engine_is_used_when_the_first_fails(monkeypatch):
    class Broken(OcrEngine):
        name = "Broken"

        def recognize(self, image):
            raise OcrError("no")

    class Works(OcrEngine):
        name = "Works"

        def recognize(self, image):
            return [Word("yes", 5, 5, 10, 10, 0)]

    monkeypatch.setattr(ocr, "engines", lambda settings: [Broken(), Works()])
    assert ocr.read_selection(page("x"), selecting(0, 0, 100, 60), Settings()) == "yes"


@pytest.mark.skipif(sys.platform not in ("win32", "darwin"), reason="No built-in engine on Linux")
def test_system_engine():
    engines = ocr.engines(Settings(ocr_engine="system"))
    if not engines:
        pytest.skip("This machine has no OCR language installed")
    text = compose(engines[0].recognize(page("Bring water and 3 maps", size=30)))
    assert "water" in text


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_windows_recognition_runs_where_waiting_is_allowed():
    """Qt puts the main thread in a mode where Windows refuses to wait for a result."""
    import ctypes

    from shapesnip.ocr import windows

    def apartment():
        kind, qualifier = ctypes.c_int(-1), ctypes.c_int(-1)
        ctypes.windll.ole32.CoGetApartmentType(ctypes.byref(kind), ctypes.byref(qualifier))
        return kind.value

    multi_threaded = 1
    assert apartment() != multi_threaded
    assert windows._worker.submit(apartment).result(10) == multi_threaded
