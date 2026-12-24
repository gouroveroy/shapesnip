"""A quick check that a build contains everything it needs.

GitHub runs this on every packaged app before publishing it.
"""

from __future__ import annotations

import sys
import traceback
from collections.abc import Callable

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter

from . import __version__
from .paths import data_dir


def sample(text: str = "Invoice 4827 paid") -> QImage:
    """A picture of large, plain text."""
    image = QImage(720, 160, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    font = QFont("Arial")
    font.setPixelSize(56)
    painter.setFont(font)
    painter.setPen(QColor("black"))
    painter.drawText(image.rect(), Qt.AlignmentFlag.AlignCenter, text)
    painter.end()
    return image


def _shapes() -> str:
    from .mask import Style, cut_out
    from .selection import Selection
    from .stencils import STENCILS

    image = sample()
    for stencil in STENCILS.values():
        selection = Selection()
        selection.replace(stencil.fit(QRectF(100, 20, 120, 120)))
        result = cut_out(image, selection, Style(outline=True, shadow=True))
        assert result.pixelColor(0, 0).alpha() < 40, f"{stencil.label} has a filled corner"
    return f"{len(STENCILS)} stencils cut out"


def _smart_select() -> str:
    from .smart import SmartSelect

    image = QImage(400, 300, QImage.Format.Format_RGB32)
    image.fill(QColor("#eef0f3"))
    painter = QPainter(image)
    painter.setBrush(QColor("#c0392b"))
    painter.drawEllipse(120, 80, 140, 120)
    painter.end()
    path = SmartSelect(image).select(QRectF(100, 60, 180, 160))
    assert path is not None and abs(path.boundingRect().width() - 140) < 12, "wrong outline"
    return "object found"


def _ai_runtime() -> str:
    import onnxruntime

    assert "CPUExecutionProvider" in onnxruntime.get_available_providers()
    return f"ONNX Runtime {onnxruntime.__version__}"


def _secure_download() -> str:
    from .smart.model import _context

    assert _context().get_ca_certs() or sys.platform == "win32", "no certificates found"
    return "certificates found"


def _capture() -> str:
    from .capture import CaptureError, grab_all, is_wayland

    if is_wayland():
        return "skipped, Wayland asks the user first"
    try:
        shots = grab_all()
    except CaptureError as error:
        return f"skipped, {error}"
    return ", ".join(f"{shot.image.width()}x{shot.image.height()}" for shot in shots)


def _shortcut() -> str:
    from .hotkey import Hotkey, HotkeyError

    hotkey = Hotkey()
    try:
        hotkey.set("Ctrl+Alt+Shift+F9")
    except HotkeyError as error:
        return f"skipped, {error}"
    hotkey.stop()
    return "registered and released"


def _text() -> str:
    from .ocr import engines
    from .ocr.base import OcrError, compose
    from .settings import Settings

    found = engines(Settings())
    if not found:
        return "skipped, no engine on this computer"
    try:
        text = compose(found[0].recognize(sample()))
    except OcrError as error:
        return f"skipped, {error}"
    # Accuracy is up to the engine. What matters here is that it runs inside this build.
    return f"{found[0].name} read {text!r}"


def _system_engine() -> str:
    """The bindings must be in the build even if this machine has no OCR language."""
    if sys.platform == "win32":
        from .ocr import windows  # noqa: F401
    elif sys.platform == "darwin":
        from .ocr import macos  # noqa: F401
    else:
        return "not used on Linux"
    return "bindings load"


CHECKS: dict[str, Callable[[], str]] = {
    "Shapes": _shapes,
    "Smart select": _smart_select,
    "AI runtime": _ai_runtime,
    "Certificates": _secure_download,
    "Capture": _capture,
    "Shortcut": _shortcut,
    "System OCR": _system_engine,
    "Text": _text,
}


def run() -> int:
    lines, failures = [f"ShapeSnip {__version__} on {sys.platform}"], 0
    for name, check in CHECKS.items():
        try:
            lines.append(f"ok    {name}: {check()}")
        except Exception:  # noqa: BLE001 - every check should be reported
            failures += 1
            lines.append(f"FAIL  {name}\n{traceback.format_exc()}")
    lines.append("All checks passed." if not failures else f"{failures} failed.")
    report = "\n".join(lines) + "\n"
    # Windowed builds on Windows have nowhere to print, so leave a file as well.
    (data_dir() / "selftest.txt").write_text(report, "utf-8")
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        print(report, end="")
    return 1 if failures else 0
