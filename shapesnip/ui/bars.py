"""The two floating bars on the capture screen."""

from __future__ import annotations

import sys

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QMenu, QToolButton, QVBoxLayout, QWidget

from ..stencils import STENCILS
from ..tools import TOOLS
from .theme import PANEL_STYLE, icon

_MAC = sys.platform == "darwin"
_CTRL = "⌘" if _MAC else "Ctrl+"
#: The key that cuts a shape out. Many Linux desktops keep Alt+drag for moving windows,
#: and Ctrl+click is a right-click on a Mac.
CUT_KEY = "Option" if _MAC else "Ctrl"


class Panel(QFrame):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("panel")
        self.setStyleSheet(PANEL_STYLE)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        # Clicks on the bar must not start drawing on the screen behind it.
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)

    def _button(
        self, name: str, tip: str, text: str = "", checkable: bool = False, primary: bool = False
    ) -> QToolButton:
        button = QToolButton(self)
        button.setProperty("primary", primary)
        button.setIcon(icon(name, primary))
        button.setIconSize(QSize(20, 20))
        button.setToolTip(tip)
        button.setAccessibleName(text or tip)
        button.setCheckable(checkable)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # keep keyboard shortcuts on the overlay
        if text:
            button.setText(text)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        return button

    def _divider(self) -> QFrame:
        line = QFrame(self)
        line.setObjectName("divider")
        line.setFixedSize(1, 22)
        return line


class ToolBar(Panel):
    toolPicked = Signal(str)
    stencilPicked = Signal(str)
    modePicked = Signal(str)
    closed = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        row = QHBoxLayout()
        row.setSpacing(2)
        self._tools: dict[str, QToolButton] = {}
        self._modes: dict[str, QToolButton] = {}

        group = QButtonGroup(self)
        for number, (name, tool) in enumerate(TOOLS.items(), start=1):
            button = self._button("star" if name == "stencil" else name, f"{tool.label} ({number})", checkable=True)
            button.clicked.connect(lambda _=False, name=name: self.toolPicked.emit(name))
            group.addButton(button)
            row.addWidget(button)
            self._tools[name] = button

        menu = QMenu(self)
        for key, stencil in STENCILS.items():
            action = QAction(icon(key), stencil.label, menu)
            action.triggered.connect(lambda _=False, key=key: self.stencilPicked.emit(key))
            menu.addAction(action)
        self._tools["stencil"].setMenu(menu)
        self._tools["stencil"].setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)

        row.addSpacing(4)
        row.addWidget(self._divider())
        row.addSpacing(4)
        modes = QButtonGroup(self)
        for name, tip in (
            ("new", "New selection"),
            ("add", "Add to the selection (hold Shift)"),
            ("subtract", f"Cut from the selection (hold {CUT_KEY})"),
        ):
            button = self._button(name, tip, checkable=True)
            button.clicked.connect(lambda _=False, name=name: self.modePicked.emit(name))
            modes.addButton(button)
            row.addWidget(button)
            self._modes[name] = button
        self._modes["new"].setChecked(True)

        row.addSpacing(4)
        row.addWidget(self._divider())
        row.addSpacing(4)
        close = self._button("close", "Cancel (Esc)")
        close.clicked.connect(lambda: self.closed.emit())
        row.addWidget(close)

        self._hint = QLabel(self)
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 8, 8, 8)
        column.setSpacing(6)
        column.addLayout(row)
        column.addWidget(self._hint)

    def show_tool(self, name: str) -> None:
        self._tools[name].setChecked(True)

    def show_stencil(self, name: str) -> None:
        self._tools["stencil"].setIcon(icon(name))
        self._tools["stencil"].setToolTip(f"Shapes: {STENCILS[name].label} (5)")

    def show_mode(self, name: str) -> None:
        self._modes[name].setChecked(True)

    def show_hint(self, text: str) -> None:
        self._hint.setText(text)
        self.adjustSize()

    def hint(self) -> str:
        return self._hint.text()


class ActionBar(Panel):
    picked = Signal(str)
    styleChanged = Signal(str, bool)

    def __init__(self, parent: QWidget, outline: bool, shadow: bool):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 8, 8, 8)
        row.setSpacing(2)
        for name, text, tip in (
            ("copy", "Copy", f"Copy the image (Enter or {_CTRL}C)"),
            ("save", "Save", f"Save to your folder ({_CTRL}S)"),
            ("text", "Copy text", "Read the text and copy it (T)"),
            ("pin", "Pin", "Keep it floating on screen (P)"),
        ):
            button = self._button(name, tip, text, primary=name == "copy")
            button.clicked.connect(lambda _=False, name=name: self.picked.emit(name))
            row.addWidget(button)
        row.addSpacing(4)
        row.addWidget(self._divider())
        row.addSpacing(4)
        for name, text, tip, on in (
            ("outline", "Outline", "Add an outline around the shape", outline),
            ("shadow", "Shadow", "Add a soft shadow", shadow),
        ):
            button = self._button(name, tip, text, checkable=True)
            button.setChecked(on)
            button.toggled.connect(lambda checked, name=name: self.styleChanged.emit(name, checked))
            row.addWidget(button)
        self.adjustSize()
