from __future__ import annotations

from PySide6.QtCore import QPointF
from PySide6.QtGui import QPainterPath


class Tool:
    """One way of drawing a shape.

    press, move and release follow the mouse. When a shape is complete, the
    method that finished it returns its path; until then they return None.
    """

    name = ""
    label = ""
    hint = ""
    #: Dragging inside an existing selection moves it, unless the tool needs clicks there.
    drag_moves_selection = True

    def __init__(self) -> None:
        self.active = False

    def press(self, point: QPointF) -> QPainterPath | None:
        raise NotImplementedError

    def move(self, point: QPointF, constrain: bool = False) -> None:
        raise NotImplementedError

    def release(self, point: QPointF, constrain: bool = False) -> QPainterPath | None:
        raise NotImplementedError

    def finish(self) -> QPainterPath | None:
        """Complete the shape from the keyboard or a double-click."""
        return None

    def step_back(self) -> bool:
        """Undo the last point. Returns False when there was nothing to undo."""
        return False

    def cancel(self) -> None:
        self.active = False

    def preview(self) -> QPainterPath:
        """The unfinished shape, drawn while the user works."""
        return QPainterPath()
