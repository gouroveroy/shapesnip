import numpy as np
import pytest
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QImage, QPainterPath, QTransform

from shapesnip.imaging import to_alpha, to_png, to_rgb
from shapesnip.mask import Style, cut_out
from shapesnip.selection import Selection, mask_to_path
from shapesnip.stencils import STENCILS
from shapesnip.tools import EllipseTool, LassoTool, PolygonTool, RectTool, SmartTool, StencilTool

pytestmark = pytest.mark.usefixtures("qapp")


def gradient(width=300, height=200):
    """Every pixel is different, so a shift by one pixel is noticed."""
    y, x = np.mgrid[0:height, 0:width]
    pixels = np.dstack([x % 256, y % 256, (x // 256 * 16 + y // 256) % 256]).astype(np.uint8)
    pixels = np.ascontiguousarray(pixels)
    return QImage(pixels.data, width, height, width * 3, QImage.Format.Format_RGB888).copy(), pixels


def box(x, y, w, h):
    path = QPainterPath()
    path.addRect(QRectF(x, y, w, h))
    return path


def circle(x, y, size):
    path = QPainterPath()
    path.addEllipse(QRectF(x, y, size, size))
    return path


def drag(tool, start, end, constrain=False):
    tool.press(QPointF(*start))
    tool.move(QPointF(*end), constrain)
    return tool.release(QPointF(*end), constrain)


def test_rectangle_is_an_exact_copy():
    image, pixels = gradient()
    selection = Selection()
    selection.replace(box(40, 30, 101, 77))
    result = cut_out(image, selection)
    assert (result.width(), result.height()) == (101, 77)
    assert np.array_equal(to_rgb(result), pixels[30:107, 40:141])
    assert to_alpha(result).min() == 255


def test_ellipse_has_transparent_corners_and_exact_middle():
    image, pixels = gradient()
    selection = Selection()
    selection.replace(circle(50, 50, 100))
    result = cut_out(image, selection)
    alpha = to_alpha(result)
    assert alpha[0, 0] == alpha[-1, -1] == 0
    assert alpha[50, 50] == 255
    assert np.array_equal(to_rgb(result)[50, 50], pixels[100, 100])
    # A circle covers pi/4 of its box.
    assert abs((alpha / 255).mean() - np.pi / 4) < 0.01


def test_selection_is_clipped_to_the_image():
    image, _ = gradient()
    selection = Selection()
    selection.replace(box(-50, -50, 100, 100))
    result = cut_out(image, selection)
    assert (result.width(), result.height()) == (50, 50)


def test_empty_selection_is_refused():
    image, _ = gradient()
    with pytest.raises(ValueError):
        cut_out(image, Selection())


def test_add_subtract_and_undo():
    selection = Selection()
    selection.replace(box(0, 0, 60, 60))
    selection.add(box(100, 0, 60, 60))
    selection.subtract(box(20, 20, 20, 20))
    assert selection.contains(QPointF(130, 30))
    assert not selection.contains(QPointF(80, 30))
    assert not selection.contains(QPointF(30, 30))
    selection.undo()
    assert selection.contains(QPointF(30, 30))


def test_subtracting_everything_leaves_nothing():
    selection = Selection()
    selection.replace(box(10, 10, 50, 50))
    selection.subtract(box(0, 0, 100, 100))
    assert selection.is_empty()


def test_subtract_shrinks_the_result():
    image, _ = gradient()
    selection = Selection()
    selection.replace(box(10, 10, 100, 50))
    selection.subtract(box(60, 0, 100, 100))
    assert cut_out(image, selection).width() == 50


def test_scaling_matches_a_high_dpi_screen():
    """Rounding noise from a 150% display must not add a pixel."""
    image, _ = gradient()
    selection = Selection()
    selection.replace(box(20 / 1.5, 20 / 1.5, 200 / 1.5, 120 / 1.5))
    result = cut_out(image, selection.transformed(QTransform.fromScale(1.5, 1.5)))
    assert (result.width(), result.height()) == (200, 120)


def test_outline_and_shadow_grow_the_image():
    image, _ = gradient()
    selection = Selection()
    selection.replace(circle(60, 40, 100))
    plain = cut_out(image, selection)
    outlined = cut_out(image, selection, Style(outline=True, outline_width=6, outline_color="#ff0000"))
    shadowed = cut_out(image, selection, Style(shadow=True))
    assert plain.width() + 10 <= outlined.width() <= plain.width() + 16
    assert outlined.pixelColor(outlined.width() // 2, 3).red() == 255
    assert shadowed.height() > plain.height()
    middle = shadowed.pixelColor(shadowed.width() // 2, shadowed.height() - 3)
    assert 0 < middle.alpha() < 160


@pytest.mark.parametrize("name", STENCILS)
def test_stencils_fill_the_box_they_are_drawn_in(name):
    target = QRectF(20, 30, 120, 90)
    bounds = STENCILS[name].fit(target).boundingRect()
    for actual, wanted in zip(bounds.getRect(), target.getRect(), strict=True):
        assert actual == pytest.approx(wanted, abs=0.5)


def test_drag_tools():
    assert drag(RectTool(), (100, 80), (20, 10)).boundingRect() == QRectF(20, 10, 80, 70)
    assert drag(EllipseTool(), (0, 0), (50, 20), constrain=True).boundingRect().height() == pytest.approx(50)
    assert drag(StencilTool(), (0, 0), (40, 40)) is not None
    assert drag(RectTool(), (5, 5), (6, 6)) is None  # a stray click draws nothing


def test_polygon_closes_on_the_first_corner():
    tool = PolygonTool()
    for point in ((10, 10), (110, 10), (60, 90)):
        assert tool.press(QPointF(*point)) is None
    path = tool.press(QPointF(12, 11))
    assert path.contains(QPointF(60, 40)) and not path.contains(QPointF(15, 80))
    assert not tool.active


def test_polygon_step_back_and_finish():
    tool = PolygonTool()
    tool.press(QPointF(0, 0))
    tool.press(QPointF(50, 0))
    assert tool.finish() is None  # two corners are not a shape
    assert tool.step_back() and tool.step_back()
    assert not tool.active and not tool.step_back()


def test_lasso_keeps_the_middle_of_a_crossing_line():
    tool = LassoTool()
    angles = np.linspace(0, 4 * np.pi, 80)  # twice around, so it crosses itself
    points = [(100 + (60 + 5 * i / 80) * np.cos(a), 100 + 60 * np.sin(a)) for i, a in enumerate(angles)]
    tool.press(QPointF(*points[0]))
    for point in points[1:]:
        tool.move(QPointF(*point))
    path = tool.release(QPointF(*points[-1]))
    assert path.contains(QPointF(100, 100))


def test_smart_tool_tells_a_click_from_a_box():
    tool = SmartTool()
    drag(tool, (30, 30), (31, 32))
    assert isinstance(tool.request, QPointF)
    drag(tool, (90, 90), (30, 40))
    assert tool.request == QRectF(30, 40, 60, 50)


def test_mask_to_path_keeps_holes():
    mask = np.zeros((100, 100), bool)
    mask[10:90, 10:90] = True
    mask[40:60, 40:60] = False
    path = mask_to_path(mask)
    assert path.contains(QPointF(20, 20)) and not path.contains(QPointF(50, 50))
    assert path.boundingRect().width() == pytest.approx(79, abs=1)


def test_png_keeps_transparency():
    image, _ = gradient()
    selection = Selection()
    selection.replace(circle(20, 20, 60))
    loaded = QImage.fromData(to_png(cut_out(image, selection)), "PNG")
    assert loaded.pixelColor(0, 0).alpha() == 0
    assert loaded.pixelColor(30, 30) == QColor(50, 50, 0)
