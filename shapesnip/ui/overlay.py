"""The full-screen window where the user draws on a frozen picture of the monitor."""

from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTransform,
)
from PySide6.QtWidgets import QWidget

from .. import background
from ..capture import Shot, is_wayland
from ..mask import whole_pixels
from ..selection import Selection
from ..smart import SmartSelect
from ..tools import TOOLS, SmartTool, StencilTool
from .bars import CUT_KEY, ActionBar, ToolBar
from .theme import ACCENT

log = logging.getLogger(__name__)

HANDLE = 9
MIN_RESIZE = 6
DIM = QColor(10, 11, 14, 130)

_HANDLES = {
    "nw": (0, 0), "n": (0.5, 0), "ne": (1, 0), "e": (1, 0.5),
    "se": (1, 1), "s": (0.5, 1), "sw": (0, 1), "w": (0, 0.5),
}  # fmt: skip
_HANDLE_CURSORS = {
    "nw": Qt.CursorShape.SizeFDiagCursor, "se": Qt.CursorShape.SizeFDiagCursor,
    "ne": Qt.CursorShape.SizeBDiagCursor, "sw": Qt.CursorShape.SizeBDiagCursor,
    "n": Qt.CursorShape.SizeVerCursor, "s": Qt.CursorShape.SizeVerCursor,
    "e": Qt.CursorShape.SizeHorCursor, "w": Qt.CursorShape.SizeHorCursor,
}  # fmt: skip


class Overlay(QWidget):
    #: copy, save, save_as, text or pin
    actionPicked = Signal(str)
    cancelled = Signal()
    toolChanged = Signal(str)
    stencilChanged = Signal(str)
    styleChanged = Signal(str, bool)
    #: The user started drawing here, so other monitors should clear theirs.
    started = Signal()

    def __init__(
        self,
        shot: Shot,
        tool: str = "rect",
        stencil: str = "star",
        outline: bool = False,
        shadow: bool = False,
        ai_ready: bool = False,
    ):
        super().__init__(None)
        self.shot = shot
        self.selection = Selection()
        self._ai_ready = ai_ready
        self._smart = SmartSelect(shot.image)
        self._smart_warm = False
        self._busy = False
        self._request_id = 0
        self._note = ""
        self._mode = "new"
        self._draw_mode = "new"
        self._shift_at_press = False
        self._drag: tuple[str, QPointF, Selection] | None = None
        self._pixmap = QPixmap.fromImage(shot.image)

        self.setWindowTitle("ShapeSnip")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._tools = {name: maker() for name, maker in TOOLS.items()}
        self.bar = ToolBar(self)
        self.bar.toolPicked.connect(self.set_tool)
        self.bar.stencilPicked.connect(self.set_stencil)
        self.bar.modePicked.connect(self._set_mode)
        self.bar.closed.connect(self.cancelled)
        self.actions_bar = ActionBar(self, outline, shadow)
        self.actions_bar.picked.connect(self.actionPicked)
        self.actions_bar.styleChanged.connect(self.styleChanged)
        self.actions_bar.hide()

        self._tool = self._tools["rect"]
        self.set_stencil(stencil, pick=False)
        self.set_tool(tool if tool in TOOLS else "rect")

    # Placing the window

    def open(self) -> None:
        screen = self.shot.screen
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        if QGuiApplication.platformName() == "cocoa":
            # Real full screen would slide to another Space, so cover the screen instead.
            self.show()
            self._raise_on_macos()
        else:
            self.showFullScreen()
        self.raise_()
        if is_wayland() or screen.geometry().contains(QCursor.pos()):
            self.activateWindow()
            self.setFocus()

    def _raise_on_macos(self) -> None:
        try:
            import AppKit
            import objc

            window = objc.objc_object(c_void_p=int(self.winId())).window()
            window.setLevel_(AppKit.NSScreenSaverWindowLevel)  # above the menu bar and Dock
            window.setCollectionBehavior_(
                AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
            )
            window.setFrame_display_(window.screen().frame(), True)
            AppKit.NSApp.activateIgnoringOtherApps_(True)
        except Exception:  # noqa: BLE001 - the window still works at a normal level
            log.warning("The overlay could not be raised above the menu bar", exc_info=True)

    def _scale(self) -> tuple[float, float]:
        """Image pixels for each window unit, which differs from 1 on scaled displays."""
        return self.shot.image.width() / max(1, self.width()), self.shot.image.height() / max(1, self.height())

    def pixel_selection(self) -> Selection:
        """The selection in the screenshot's own pixels."""
        return self.selection.transformed(QTransform.fromScale(*self._scale()))

    # Choosing a tool

    @property
    def tool_name(self) -> str:
        return self._tool.name

    def set_tool(self, name: str) -> None:
        changed = name != self._tool.name
        self._tool.cancel()
        self._tool = self._tools[name]
        self._note = ""
        self.bar.show_tool(name)
        if name == "smart" and self._ai_ready:
            self._warm_up()
        self._refresh()
        if changed:
            self.toolChanged.emit(name)

    def set_stencil(self, name: str, pick: bool = True) -> None:
        tool = self._tools["stencil"]
        assert isinstance(tool, StencilTool)
        changed = tool.stencil != name
        tool.stencil = name
        self.bar.show_stencil(name)
        if pick:
            self.set_tool("stencil")
            if changed:
                self.stencilChanged.emit(name)

    def _set_mode(self, mode: str) -> None:
        self._mode = mode
        self._refresh()

    def clear(self) -> None:
        self._tool.cancel()
        self._forget_request()
        self.selection.clear()
        self._refresh()

    # Smart select

    def _warm_up(self) -> None:
        """Encode the screenshot while the user is still aiming."""
        if not self._smart_warm:
            self._smart_warm = True
            background.run(self._smart.prepare)

    def _forget_request(self) -> None:
        self._request_id += 1
        self._busy = False

    def _ask_smart(self, request: QPointF | QRectF, mode: str) -> None:
        sx, sy = self._scale()
        transform = QTransform.fromScale(sx, sy)
        scaled = transform.mapRect(request) if isinstance(request, QRectF) else transform.map(request)
        self._forget_request()
        self._busy = True
        number = self._request_id

        def done(path: QPainterPath | None) -> None:
            if number != self._request_id:
                return  # the user has moved on
            self._busy = False
            if path is None:
                self._note = "Nothing stood out there. Try dragging a box around the object."
                self._refresh()
            else:
                self._commit(QTransform.fromScale(1 / sx, 1 / sy).map(path), mode)

        def failed(error: Exception) -> None:
            if number == self._request_id:
                log.error("Smart select failed: %s", error)
                self._busy = False
                self._note = "Smart select did not work here. Try another tool."
                self._refresh()

        background.run(lambda: self._smart.select(scaled), done, failed)
        self._refresh()

    # Changing the selection

    def _commit(self, path: QPainterPath, mode: str) -> None:
        if not path.intersects(QRectF(self.rect())):
            return
        if mode == "add":
            self.selection.add(path)
        elif mode == "subtract":
            self.selection.subtract(path)
        else:
            self.selection.replace(path)
        self._note = ""
        self._refresh()

    def _mode_for(self, modifiers: Qt.KeyboardModifier) -> str:
        if self.selection.is_empty():
            return "new"
        if modifiers & Qt.KeyboardModifier.ShiftModifier:
            return "add"
        cut = Qt.KeyboardModifier.AltModifier
        if sys.platform != "darwin":
            cut |= Qt.KeyboardModifier.ControlModifier
        if modifiers & cut:
            return "subtract"
        return self._mode

    def _handle_at(self, point: QPointF) -> str | None:
        if self.selection.is_empty():
            return None
        bounds = self.selection.bounds()
        for name, (fx, fy) in _HANDLES.items():
            corner = QPointF(bounds.x() + bounds.width() * fx, bounds.y() + bounds.height() * fy)
            offset = point - corner
            if max(abs(offset.x()), abs(offset.y())) <= HANDLE:
                return name
        return None

    def _drag_to(self, point: QPointF) -> None:
        assert self._drag is not None
        kind, start, original = self._drag
        dx, dy = point.x() - start.x(), point.y() - start.y()
        old = original.bounds()
        if kind == "move":
            # Keep the shape on this monitor.
            dx = min(max(dx, -old.left()), self.width() - old.right()) if old.width() <= self.width() else dx
            dy = min(max(dy, -old.top()), self.height() - old.bottom()) if old.height() <= self.height() else dy
            self.selection = original.translated(dx, dy)
            return
        left, top, right, bottom = old.left(), old.top(), old.right(), old.bottom()
        if "w" in kind:
            left = min(left + dx, right - MIN_RESIZE)
        if "e" in kind:
            right = max(right + dx, left + MIN_RESIZE)
        if "n" in kind:
            top = min(top + dy, bottom - MIN_RESIZE)
        if "s" in kind:
            bottom = max(bottom + dy, top + MIN_RESIZE)
        transform = QTransform()
        transform.translate(left, top)
        transform.scale((right - left) / max(old.width(), 1e-6), (bottom - top) / max(old.height(), 1e-6))
        transform.translate(-old.left(), -old.top())
        self.selection = original.transformed(transform)

    # Mouse

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self._step_out()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point, modifiers = event.position(), event.modifiers()
        self.started.emit()
        self._note = ""
        mode = self._mode_for(modifiers)
        if not self._tool.active:
            handle = self._handle_at(point) if mode == "new" else None
            if handle:
                self._drag = (handle, point, self.selection)
            elif mode == "new" and self._tool.drag_moves_selection and self.selection.contains(point):
                self._drag = ("move", point, self.selection)
            if self._drag:
                self._refresh()
                return
            self._draw_mode = mode
            self._shift_at_press = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
            if mode == "new":
                self._forget_request()
                self.selection.clear()
        path = self._tool.press(point)
        if path is not None:
            self._commit(path, self._draw_mode)
        self._refresh()

    def _constrained(self, event: QMouseEvent) -> bool:
        # Shift held before the press means "add", so only a later press means "equal sides".
        held = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if not held:
            self._shift_at_press = False
        return held and not self._shift_at_press

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        point = event.position()
        if self._drag:
            self._drag_to(point)
            self.update()
        elif self._tool.active:
            self._tool.move(self._clamped(point), self._constrained(event))
            self.update()
        else:
            self._update_cursor(point, event.modifiers())

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self._drag:
            self._drag = None
            self._refresh()
            return
        if not self._tool.active:
            return
        path = self._tool.release(self._clamped(event.position()), self._constrained(event))
        if path is not None:
            self._commit(path, self._draw_mode)
        elif isinstance(self._tool, SmartTool) and self._tool.request is not None:
            self._ask_smart(self._tool.request, self._draw_mode)
        self._refresh()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self._tool.active:
            self._finish_shape()
        elif self.selection.contains(event.position()) and self._tool.drag_moves_selection:
            self.actionPicked.emit("copy")
        else:
            self.mousePressEvent(event)

    def _clamped(self, point: QPointF) -> QPointF:
        return QPointF(min(max(point.x(), 0), self.width()), min(max(point.y(), 0), self.height()))

    def _update_cursor(self, point: QPointF, modifiers: Qt.KeyboardModifier) -> None:
        cursor = Qt.CursorShape.CrossCursor
        if self._mode_for(modifiers) == "new" and not self.selection.is_empty():
            handle = self._handle_at(point)
            if handle:
                cursor = _HANDLE_CURSORS[handle]
            elif self._tool.drag_moves_selection and self.selection.contains(point):
                cursor = Qt.CursorShape.SizeAllCursor
        self.setCursor(cursor)

    def enterEvent(self, event) -> None:
        # The keyboard follows the mouse between monitors.
        self.activateWindow()
        self.setFocus()

    # Keyboard

    def _finish_shape(self) -> bool:
        if not self._tool.active:
            return False
        path = self._tool.finish()
        if path is not None:
            self._commit(path, self._draw_mode)
        self._refresh()
        return True

    def _step_out(self) -> None:
        """Esc or right-click: drop the unfinished shape, then the selection, then leave."""
        if self._tool.active or self._busy:
            self._tool.cancel()
            self._forget_request()
            self._refresh()
        elif not self.selection.is_empty():
            self.clear()
        else:
            self.cancelled.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key, modifiers = event.key(), event.modifiers()
        command = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        ready = not self.selection.is_empty() and not self._tool.active

        if key == Qt.Key.Key_Escape:
            self._step_out()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not self._finish_shape() and ready:
                self.actionPicked.emit("copy")
        elif event.matches(QKeySequence.StandardKey.Undo) or key == Qt.Key.Key_Backspace:
            if not self._tool.step_back():
                self._forget_request()
                self.selection.undo()
            self._refresh()
        elif command and key == Qt.Key.Key_C and ready:
            self.actionPicked.emit("copy")
        elif command and key == Qt.Key.Key_S and ready:
            self.actionPicked.emit("save_as" if shift else "save")
        elif command and key == Qt.Key.Key_A:
            whole = QPainterPath()
            whole.addRect(QRectF(self.rect()))
            self.started.emit()
            self._tool.cancel()
            self._forget_request()
            self._commit(whole, "new")
        elif not command and key == Qt.Key.Key_T and ready:
            self.actionPicked.emit("text")
        elif not command and key == Qt.Key.Key_P and ready:
            self.actionPicked.emit("pin")
        elif not command and Qt.Key.Key_1 <= key < Qt.Key.Key_1 + len(TOOLS):
            self.set_tool(list(TOOLS)[key - Qt.Key.Key_1])
        elif ready and key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            step = 10 if shift else 1
            dx = {Qt.Key.Key_Left: -step, Qt.Key.Key_Right: step}.get(key, 0)
            dy = {Qt.Key.Key_Up: -step, Qt.Key.Key_Down: step}.get(key, 0)
            self._drag = ("move", QPointF(0, 0), self.selection)
            self._drag_to(QPointF(dx, dy))
            self._drag = None
            self._refresh()
        else:
            super().keyPressEvent(event)

    # Drawing

    def _hint(self) -> str:
        if self._note:
            return self._note
        if self._busy:
            return "Finding the object…"
        if not self.selection.is_empty() and not self._tool.active:
            return f"Shift adds another shape, {CUT_KEY} cuts one out. Drag the handles to resize."
        if self._tool.name == "smart" and not self._ai_ready:
            return "Drag a box around an object. For one-click selection, get the AI model in Settings."
        return self._tool.hint

    def _refresh(self) -> None:
        """Bring the bars, cursor and picture in line with the current state."""
        working = self._tool.active and self._tool.name != "polygon" or self._drag is not None
        self.bar.show_hint(self._hint())
        self.bar.setVisible(not working)
        ready = not self.selection.is_empty() and not self._tool.active and not self._busy
        self.actions_bar.setVisible(ready and not working)
        self._place_bars()
        self.update()

    def _place_bars(self) -> None:
        self.bar.move((self.width() - self.bar.width()) // 2, 16)
        if self.selection.is_empty():
            return
        bounds = self.selection.bounds()
        width, height, gap = self.actions_bar.width(), self.actions_bar.height(), 14
        x = min(max(8, bounds.center().x() - width / 2), self.width() - width - 8)
        y = bounds.bottom() + gap
        if y + height > self.height() - 8:
            y = bounds.top() - gap - height
        if y < 8:
            y = self.height() - height - 24  # the shape fills the screen, so sit on top of it
        bar = QRectF(x, y, width, height)
        if bar.intersects(QRectF(self.bar.geometry())):
            y = self.bar.geometry().bottom() + 10
        self.actions_bar.move(round(x), round(y))

    def resizeEvent(self, event) -> None:
        self._place_bars()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        whole = QRectF(self.rect())
        source = QRectF(self._pixmap.rect())
        painter.drawPixmap(whole, self._pixmap, source)
        painter.fillRect(whole, DIM)

        outline = self.selection.outline()
        preview = self._tool.preview()
        showing_draft = (
            self._tool.active and self._draw_mode != "subtract" and self._tool.name not in ("polygon", "lasso", "smart")
        )
        lit = [outline] + ([preview] if showing_draft else [])
        for path in lit:
            if not path.isEmpty():
                painter.save()
                painter.setClipPath(path)
                painter.drawPixmap(whole, self._pixmap, source)
                painter.restore()

        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not outline.isEmpty():
            self._draw_edge(painter, outline)
        if not preview.isEmpty() or self._tool.active:
            self._draw_edge(painter, preview, dashed=self._tool.name == "smart" or self._draw_mode == "subtract")
        if self._tool.name == "polygon" and self._tool.active:
            self._draw_corners(painter)
        if not self.selection.is_empty() and not self._tool.active:
            self._draw_handles(painter)
        label = preview.boundingRect() if self._tool.active else self.selection.bounds()
        if not label.isEmpty():
            self._draw_size(painter, label)

    @staticmethod
    def _draw_edge(painter: QPainter, path: QPainterPath, dashed: bool = False) -> None:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 150), 3.5))  # keeps the line visible on any background
        painter.drawPath(path)
        pen = QPen(QColor(ACCENT), 1.8)
        if dashed:
            pen.setDashPattern([4, 3])
        painter.setPen(pen)
        painter.drawPath(path)

    def _draw_corners(self, painter: QPainter) -> None:
        points = self._tool.points
        painter.setPen(QPen(QColor(0, 0, 0, 160), 1))
        for index, point in enumerate(points):
            painter.setBrush(QColor("white") if index == 0 and len(points) >= 3 else QColor(ACCENT))
            size = 5.5 if index == 0 else 3.5
            painter.drawEllipse(point, size, size)

    def _draw_handles(self, painter: QPainter) -> None:
        bounds = self.selection.bounds()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        pen = QPen(QColor(255, 255, 255, 130), 1)
        pen.setDashPattern([3, 3])
        painter.setPen(pen)
        painter.drawRect(bounds)
        painter.setPen(QPen(QColor(0, 0, 0, 170), 1))
        painter.setBrush(QColor("white"))
        for fx, fy in _HANDLES.values():
            center = QPointF(bounds.x() + bounds.width() * fx, bounds.y() + bounds.height() * fy)
            painter.drawRect(QRectF(center.x() - 3.5, center.y() - 3.5, 7, 7))

    def _draw_size(self, painter: QPainter, bounds: QRectF) -> None:
        sx, sy = self._scale()
        pixels = whole_pixels(QTransform.fromScale(sx, sy).mapRect(bounds))
        text = f"{pixels.width()} × {pixels.height()}"
        font = QFont(self.font())
        font.setPixelSize(12)
        painter.setFont(font)
        width = QFontMetrics(font).horizontalAdvance(text) + 14
        y = bounds.top() - 30
        box = QRectF(max(4, bounds.left()), y if y > 4 else bounds.top() + 8, width, 21)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(23, 24, 28, 225))
        painter.drawRoundedRect(box, 5, 5)
        painter.setPen(QColor("white"))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
