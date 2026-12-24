import os
import sys

import pytest

if sys.platform != "win32":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform.startswith("linux"):
    for name in ("WAYLAND_DISPLAY", "XDG_SESSION_TYPE"):
        os.environ.pop(name, None)

from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """Every test gets its own empty ShapeSnip folder."""
    monkeypatch.setenv("SHAPESNIP_HOME", str(tmp_path / "home"))
    return tmp_path / "home"


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    yield app


@pytest.fixture
def wait_for(qapp):
    """Run the event loop until a condition holds."""
    from PySide6.QtTest import QTest

    def wait(condition, timeout=20_000):
        elapsed = 0
        while not condition():
            assert elapsed < timeout, "timed out"
            QTest.qWait(20)
            elapsed += 20

    return wait
