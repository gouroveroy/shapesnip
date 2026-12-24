import hashlib
import io

import cv2
import numpy as np
import pytest
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QImage

from shapesnip.smart import SmartSelect, classic, engine, model

pytestmark = pytest.mark.usefixtures("qapp")


def scene():
    """A textured blob on a plain background, with the mask it should give."""
    random = np.random.default_rng(1)
    pixels = np.full((400, 600, 3), (236, 238, 242), np.uint8)
    truth = np.zeros((400, 600), np.uint8)
    cv2.ellipse(truth, (300, 200), (110, 70), 25, 0, 360, 1, -1)
    texture = np.array([190, 80, 50]) + random.integers(-25, 25, (400, 600, 3))
    pixels[truth > 0] = texture.clip(0, 255).astype(np.uint8)[truth > 0]
    return np.ascontiguousarray(pixels), truth.astype(bool)


def overlap(a, b):
    return (a & b).sum() / (a | b).sum()


def test_box_select_finds_the_object():
    pixels, truth = scene()
    mask = classic.select_box(pixels, (170, 90, 260, 220))
    assert overlap(mask, truth) > 0.95


def test_box_select_at_the_screen_edge():
    pixels, _ = scene()
    shifted = pixels[130:, 190:].copy()  # the object now touches two edges
    mask = classic.select_box(shifted, (0, 0, 230, 160))
    assert mask is None or mask.shape == shifted.shape[:2]


def test_box_select_on_flat_colour_does_not_crash():
    flat = np.full((200, 200, 3), 128, np.uint8)
    mask = classic.select_box(flat, (50, 50, 80, 80))
    assert mask is None or mask.dtype == bool


def test_click_selects_a_button_with_its_text():
    pixels = np.full((200, 300, 3), 250, np.uint8)
    cv2.rectangle(pixels, (50, 60), (249, 119), (40, 120, 90), -1)
    cv2.putText(pixels, "Save", (100, 100), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    truth = np.zeros((200, 300), bool)
    truth[60:120, 50:250] = True
    assert overlap(classic.select_click(pixels, (60, 70)), truth) > 0.99


def test_click_outside_the_image():
    assert classic.select_click(np.zeros((10, 10, 3), np.uint8), (50, 50)) is None


def test_engine_returns_a_path_without_the_model():
    pixels, truth = scene()
    image = QImage(pixels.data, 600, 400, 1800, QImage.Format.Format_RGB888)
    path = SmartSelect(image).select(QRectF(170, 90, 260, 220))
    assert path.contains(QPointF(300, 200)) and not path.contains(QPointF(180, 100))


def _fake_download(monkeypatch, content, sha256):
    file = model.ModelFile("fake.onnx", len(content), sha256)
    monkeypatch.setattr(model, "FILES", (file,))
    monkeypatch.setattr(model.urllib.request, "urlopen", lambda *_, **__: io.BytesIO(content))
    return file


def test_download_checks_the_hash(monkeypatch):
    content = b"model" * 1000
    file = _fake_download(monkeypatch, content, hashlib.sha256(content).hexdigest())
    seen = []
    model.download(seen.append)
    assert file.path.read_bytes() == content and seen[-1] == 100 and model.is_installed()
    model.remove()
    assert not model.is_installed()


def test_a_damaged_download_is_deleted(monkeypatch):
    file = _fake_download(monkeypatch, b"tampered", "0" * 64)
    with pytest.raises(model.DownloadError):
        model.download()
    assert not file.path.exists() and not list(file.path.parent.iterdir())


def test_a_broken_model_falls_back_to_opencv(monkeypatch):
    monkeypatch.setattr(engine, "_load_sam", lambda: (_ for _ in ()).throw(RuntimeError("bad model")))
    pixels, _ = scene()
    image = QImage(pixels.data, 600, 400, 1800, QImage.Format.Format_RGB888)
    assert SmartSelect(image).select(QRectF(170, 90, 260, 220)) is not None
