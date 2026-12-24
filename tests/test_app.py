"""The overlay and the app, driven with simulated mouse and keyboard."""

import sys

import pytest
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
from PySide6.QtTest import QTest

from shapesnip import app as app_module
from shapesnip import background
from shapesnip.capture import Shot, _split
from shapesnip.ui.overlay import Overlay

LEFT = Qt.MouseButton.LeftButton
SHIFT = Qt.KeyboardModifier.ShiftModifier
CTRL = Qt.KeyboardModifier.ControlModifier
ALT = Qt.KeyboardModifier.AltModifier
NONE = Qt.KeyboardModifier.NoModifier


def picture(width=1200, height=800):
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor("#eceff3"))
    painter = QPainter(image)
    painter.setBrush(QColor("#c0392b"))
    painter.drawEllipse(width // 2, height // 2, width // 6, height // 4)
    painter.end()
    return image


@pytest.fixture
def overlay(qapp):
    # The image has twice the window's resolution, like a 200% display.
    window = Overlay(Shot(QGuiApplication.primaryScreen(), picture()))
    window.setGeometry(0, 0, 600, 400)
    window.show()
    window.setGeometry(0, 0, 600, 400)
    qapp.processEvents()
    assert window.width() == 600
    yield window
    window.close()


def drag(widget, start, end, modifiers=NONE):
    QTest.mousePress(widget, LEFT, modifiers, QPoint(*start))
    for step in (0.3, 0.7, 1):
        x = start[0] + (end[0] - start[0]) * step
        y = start[1] + (end[1] - start[1]) * step
        QTest.mouseMove(widget, QPoint(round(x), round(y)))
    QTest.mouseRelease(widget, LEFT, modifiers, QPoint(*end))


def test_draw_move_resize_and_scale(overlay):
    drag(overlay, (100, 100), (200, 180))
    assert overlay.selection.bounds() == QRectF(100, 100, 100, 80)
    drag(overlay, (150, 140), (170, 150))  # from inside: move
    assert overlay.selection.bounds() == QRectF(120, 110, 100, 80)
    drag(overlay, (220, 190), (260, 230))  # from the corner handle: resize
    assert overlay.selection.bounds() == QRectF(120, 110, 140, 120)
    assert overlay.pixel_selection().bounds() == QRectF(240, 220, 280, 240)


def test_moving_stops_at_the_screen_edge(overlay):
    drag(overlay, (100, 100), (200, 180))
    drag(overlay, (150, 140), (590, 390))
    assert overlay.selection.bounds() == QRectF(500, 320, 100, 80)


def test_modifiers_add_and_cut(overlay):
    drag(overlay, (100, 100), (200, 200))
    drag(overlay, (300, 100), (350, 150), SHIFT)
    assert len(overlay.selection) == 2
    drag(overlay, (120, 120), (160, 160), ALT if sys.platform == "darwin" else CTRL)
    assert not overlay.selection.contains(QPointF(140, 140))
    assert overlay.selection.contains(QPointF(320, 120))
    QTest.keyClick(overlay, Qt.Key.Key_Backspace)
    assert overlay.selection.contains(QPointF(140, 140))


def test_a_new_shape_replaces_the_old_one(overlay):
    drag(overlay, (100, 100), (200, 200))
    drag(overlay, (300, 200), (400, 300))
    assert len(overlay.selection) == 1
    assert overlay.selection.bounds() == QRectF(300, 200, 100, 100)


def test_keyboard(overlay):
    picked, cancelled = [], []
    overlay.actionPicked.connect(picked.append)
    overlay.cancelled.connect(lambda: cancelled.append(True))
    QTest.keyClick(overlay, Qt.Key.Key_Return)
    assert picked == []  # nothing is selected yet
    drag(overlay, (100, 100), (200, 200))
    QTest.keyClick(overlay, Qt.Key.Key_Right, SHIFT)
    assert overlay.selection.bounds().x() == 110
    for key, modifier in ((Qt.Key.Key_Return, NONE), (Qt.Key.Key_S, CTRL), (Qt.Key.Key_T, NONE), (Qt.Key.Key_P, NONE)):
        QTest.keyClick(overlay, key, modifier)
    assert picked == ["copy", "save", "text", "pin"]
    QTest.keyClick(overlay, Qt.Key.Key_Escape)
    assert overlay.selection.is_empty() and not cancelled
    QTest.keyClick(overlay, Qt.Key.Key_Escape)
    assert cancelled == [True]


def test_number_keys_pick_tools(overlay):
    names = []
    for key in (Qt.Key.Key_2, Qt.Key.Key_3, Qt.Key.Key_4, Qt.Key.Key_5, Qt.Key.Key_6, Qt.Key.Key_1):
        QTest.keyClick(overlay, key)
        names.append(overlay.tool_name)
    assert names == ["ellipse", "polygon", "lasso", "stencil", "smart", "rect"]


def test_smart_select_through_the_overlay(overlay, wait_for):
    overlay.set_tool("smart")
    drag(overlay, (285, 185), (415, 315))
    wait_for(lambda: not overlay.selection.is_empty())
    assert overlay.selection.contains(QPointF(350, 250))
    assert overlay.selection.bounds().width() == pytest.approx(100, abs=6)


def test_escape_abandons_smart_select(overlay, wait_for, qapp):
    overlay.set_tool("smart")
    drag(overlay, (285, 185), (415, 315))
    QTest.keyClick(overlay, Qt.Key.Key_Escape)
    background.wait(10_000)
    QTest.qWait(50)
    assert overlay.selection.is_empty()


def test_split_covers_every_screen(qapp):
    screens = QGuiApplication.screens()
    whole = screens[0].virtualGeometry()
    shots = _split(picture(whole.width() * 2, whole.height() * 2))
    assert [(s.image.width(), s.image.height()) for s in shots] == [
        (s.geometry().width() * 2, s.geometry().height() * 2) for s in screens
    ]


@pytest.fixture
def controller(qapp, monkeypatch):
    monkeypatch.setattr(app_module.Hotkey, "set", lambda self, sequence: None)
    shots = lambda: [Shot(QGuiApplication.primaryScreen(), picture())]  # noqa: E731
    monkeypatch.setattr(app_module, "grab_all", shots)
    controller = app_module.ShapeSnip(qapp)
    controller.settings.history_text = False
    yield controller
    controller._close_overlays()
    controller.shut_down()
    controller.window.close()


def _snip(controller, wait_for, action):
    controller.capture()
    wait_for(lambda: controller.overlays)
    overlay = controller.overlays[0]
    overlay.set_stencil("heart")
    drag(overlay, (100, 100), (220, 200))
    overlay.actionPicked.emit(action)
    assert controller.overlays == []


def test_copy_puts_a_transparent_image_on_the_clipboard(controller, wait_for):
    _snip(controller, wait_for, "copy")
    image = QGuiApplication.clipboard().image()
    if sys.platform.startswith("linux"):  # other systems share the clipboard with the whole desktop
        assert not image.isNull()
        assert image.pixelColor(0, image.height() - 1).alpha() == 0
    assert len(controller.history.search()) == 1


def test_save_writes_a_png_and_never_overwrites(controller, wait_for, home):
    _snip(controller, wait_for, "save")
    _snip(controller, wait_for, "save")
    files = list((home / "snips").glob("*.png"))
    assert len(files) == 2 and all(not QImage(str(file)).isNull() for file in files)


def test_pin_and_remembered_choices(controller, wait_for):
    _snip(controller, wait_for, "pin")
    assert len(controller.pins) == 1
    next(iter(controller.pins)).close()
    assert not controller.pins
    saved = type(controller.settings).load()
    assert (saved.last_tool, saved.last_stencil) == ("stencil", "heart")


def test_cancel_leaves_no_trace(controller, wait_for):
    controller.capture()
    controller.capture()  # a second press while one is starting does nothing
    wait_for(lambda: controller.overlays)
    assert len(controller.overlays) == 1
    controller.overlays[0].cancelled.emit()
    assert controller.overlays == [] and controller.history.search() == []


def test_settings_dialog_saves(controller, qapp):
    controller.open_settings()
    dialog = controller._dialog
    dialog.languages.setText("eng+fra")
    dialog.width_box.setValue(9)
    dialog._apply()
    qapp.processEvents()
    loaded = type(controller.settings).load()
    assert loaded.ocr_languages == "eng+fra" and loaded.outline_width == 9
    assert controller._dialog is None
