"""A snip that floats above other windows."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QSize, Qt, Signal
from PySide6.QtGui import QAction, QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QWidget


def _can_be_transparent() -> bool:
    """Plain X11 window managers without a compositor show transparent pixels as black."""
    if QGuiApplication.platformName() != "xcb":
        return True
    try:
        from Xlib import X
        from Xlib.display import Display

        display = Display()
        owner = display.get_selection_owner(display.intern_atom(f"_NET_WM_CM_S{display.get_default_screen()}"))
        display.close()
        return owner != X.NONE
    except Exception:  # noqa: BLE001 - only affects how the pin looks
        return True


class PinWindow(QWidget):
    saveRequested = Signal(QImage)
    copyRequested = Signal(QImage)
    closed = Signal(object)

    def __init__(self, image: QImage, position: QPoint, ratio: float):
        super().__init__(None)
        self._image = image
        self._pixmap = QPixmap.fromImage(image)
        self._base = QSize(max(1, round(image.width() / ratio)), max(1, round(image.height() / ratio)))
        self._zoom = 1.0
        self._grab: QPointF | None = None
        self.setWindowTitle("Pinned snip")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        # macOS hides tool windows when the app is in the background; keep pins visible.
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.setToolTip("Drag to move, scroll to zoom, double-click to close, right-click for more")
        self._opaque = not _can_be_transparent()
        self.resize(self._base)
        self.move(position)

    def resizeEvent(self, event) -> None:
        if self._opaque:
            shape = self._pixmap.scaled(
                self.size(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            self.setMask(shape.mask())

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(self.rect(), self._pixmap)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.windowHandle()
            # The system's own move works everywhere, including Wayland.
            if handle is None or not handle.startSystemMove():
                self._grab = event.globalPosition() - QPointF(self.pos())

    def mouseMoveEvent(self, event) -> None:
        if self._grab is not None:
            self.move((event.globalPosition() - self._grab).toPoint())

    def mouseReleaseEvent(self, event) -> None:
        self._grab = None

    def mouseDoubleClickEvent(self, event) -> None:
        self.close()

    def wheelEvent(self, event) -> None:
        steps = event.angleDelta().y() / 120
        old = self._zoom
        self._zoom = min(6.0, max(0.2, self._zoom * 1.1**steps))
        # Zoom around the mouse pointer.
        anchor = event.position()
        shift = anchor * (1 - self._zoom / old)
        self.resize(round(self._base.width() * self._zoom), round(self._base.height() * self._zoom))
        self.move(self.pos() + shift.toPoint())

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        for label, action in (
            ("Copy", lambda: self.copyRequested.emit(self._image)),
            ("Save", lambda: self.saveRequested.emit(self._image)),
        ):
            menu.addAction(label, action)
        opacity = menu.addMenu("Opacity")
        for percent in (100, 80, 60, 40):
            choice = QAction(
                f"{percent}%", opacity, checkable=True, checked=round(self.windowOpacity() * 100) == percent
            )
            choice.triggered.connect(lambda _=False, percent=percent: self.setWindowOpacity(percent / 100))
            opacity.addAction(choice)
        menu.addSeparator()
        menu.addAction("Close", self.close)
        menu.exec(event.globalPos())

    def closeEvent(self, event) -> None:
        self.closed.emit(self)
        super().closeEvent(event)
