"""The app's window: past snips, search, and the way in to capture and settings."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QIcon,
    QImage,
    QImageReader,
    QKeySequence,
    QPainter,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from ..history import History, Snip
from .theme import app_icon, logo_pixmap

THUMB = QSize(168, 118)


def _thumbnail(snip: Snip) -> QIcon:
    reader = QImageReader(str(snip.file))
    size = reader.size()
    if size.isValid() and (size.width() > THUMB.width() or size.height() > THUMB.height()):
        reader.setScaledSize(size.scaled(THUMB, Qt.AspectRatioMode.KeepAspectRatio).expandedTo(QSize(1, 1)))
    image = reader.read()
    tile = QPixmap(THUMB)
    tile.fill(QColor("#e9eaee"))
    if not image.isNull():
        painter = QPainter(tile)
        painter.drawImage((THUMB.width() - image.width()) // 2, (THUMB.height() - image.height()) // 2, image)
        painter.end()
    return QIcon(tile)


class MainWindow(QWidget):
    captureRequested = Signal()
    settingsRequested = Signal()
    copyRequested = Signal(QImage)
    copyTextRequested = Signal(str)
    pinRequested = Signal(QImage)
    saveRequested = Signal(QImage)
    closed = Signal()

    def __init__(self, history: History):
        super().__init__(None)
        self._history = history
        self.setWindowTitle("ShapeSnip")
        self.setWindowIcon(app_icon())
        self.resize(780, 560)

        capture = QPushButton("New snip")
        capture.setDefault(True)
        capture.clicked.connect(self.captureRequested)
        self._shortcut = QLabel()
        settings = QPushButton("Settings")
        settings.clicked.connect(self.settingsRequested)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search the text in your snips")
        self.search.setClearButtonEnabled(True)
        self._typing = QTimer(self, singleShot=True, interval=200)
        self._typing.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda: self._typing.start())

        top = QHBoxLayout()
        top.addWidget(capture)
        top.addWidget(self._shortcut)
        top.addStretch(1)
        top.addWidget(self.search, 2)
        top.addWidget(settings)

        self.list = QListWidget()
        self.list.setViewMode(QListWidget.ViewMode.IconMode)
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setMovement(QListWidget.Movement.Static)
        self.list.setIconSize(THUMB)
        self.list.setGridSize(QSize(THUMB.width() + 20, THUMB.height() + 44))
        self.list.setUniformItemSizes(True)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        self.list.itemActivated.connect(self._copy)

        self._empty = QWidget()
        empty = QVBoxLayout(self._empty)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(64))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_text = QLabel()
        self._empty_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_text.setWordWrap(True)
        empty.addStretch(1)
        empty.addWidget(logo)
        empty.addSpacing(10)
        empty.addWidget(self._empty_text)
        empty.addStretch(1)

        self._stack = QStackedLayout()
        self._stack.addWidget(self.list)
        self._stack.addWidget(self._empty)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addLayout(self._stack, 1)

        QShortcut(QKeySequence(QKeySequence.StandardKey.Delete), self.list, self._delete)
        QShortcut(QKeySequence(QKeySequence.StandardKey.Copy), self.list, self._copy)
        self.show_shortcut("")

    def show_shortcut(self, text: str) -> None:
        self._shortcut.setText(f"or press {text}" if text else "")
        self._shortcut_text = text
        self._show_empty_text()

    def _show_empty_text(self) -> None:
        if self.search.text().strip():
            text = "No snip contains that text."
        elif self._shortcut_text:
            text = f"Your snips will appear here. Press {self._shortcut_text} to take the first one."
        else:
            text = "Your snips will appear here. Choose New snip to take the first one."
        self._empty_text.setText(text)

    def refresh(self) -> None:
        self.list.clear()
        for snip in self._history.search(self.search.text()):
            if not snip.file.is_file():
                continue
            item = QListWidgetItem(_thumbnail(snip), f"{snip.created:%d %b, %H:%M}")
            item.setData(Qt.ItemDataRole.UserRole, snip)
            preview = snip.text if len(snip.text) <= 300 else snip.text[:300] + "…"
            item.setToolTip(f"{snip.width} × {snip.height}" + (f"\n\n{preview}" if preview else ""))
            self.list.addItem(item)
        self._show_empty_text()
        self._stack.setCurrentWidget(self.list if self.list.count() else self._empty)

    def showEvent(self, event) -> None:
        self.refresh()
        super().showEvent(event)

    def closeEvent(self, event) -> None:
        super().closeEvent(event)
        self.closed.emit()

    def _current(self) -> Snip | None:
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _image(self) -> QImage | None:
        snip = self._current()
        image = QImage(str(snip.file)) if snip else QImage()
        return None if image.isNull() else image

    def _send(self, signal) -> None:
        image = self._image()
        if image is not None:
            signal.emit(image)

    def _copy(self, *_: object) -> None:
        self._send(self.copyRequested)

    def _delete(self) -> None:
        numbers = [item.data(Qt.ItemDataRole.UserRole).id for item in self.list.selectedItems()]
        if not numbers:
            return
        what = "this snip" if len(numbers) == 1 else f"these {len(numbers)} snips"
        answer = QMessageBox.question(self, "ShapeSnip", f"Delete {what} from history? This cannot be undone.")
        if answer == QMessageBox.StandardButton.Yes:
            self._history.delete(numbers)
            self.refresh()

    def _menu(self, position) -> None:
        snip = self._current()
        if snip is None or self.list.itemAt(position) is None:
            return
        menu = QMenu(self)
        menu.addAction("Copy image", self._copy)
        text = menu.addAction("Copy text", lambda: self.copyTextRequested.emit(snip.text))
        text.setEnabled(bool(snip.text))
        menu.addAction("Save", lambda: self._send(self.saveRequested))
        menu.addAction("Pin to screen", lambda: self._send(self.pinRequested))
        menu.addAction("Open", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(snip.file))))
        menu.addSeparator()
        menu.addAction("Delete…", self._delete)
        menu.exec(self.list.viewport().mapToGlobal(position))
