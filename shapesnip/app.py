"""The app itself: tray icon, shortcut, and what happens to a finished selection."""

from __future__ import annotations

import argparse
import getpass
import logging
import signal
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, Qt, QTimer
from PySide6.QtGui import QAction, QImage, QKeySequence
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QMessageBox, QSystemTrayIcon

from . import APP_NAME, __version__, background, ocr, output
from .capture import CaptureError, grab_all
from .history import History
from .hotkey import Hotkey, HotkeyError, connect
from .mask import Style, cut_out
from .paths import data_dir
from .selection import Selection
from .settings import Settings
from .smart import model
from .ui.main_window import MainWindow
from .ui.overlay import Overlay
from .ui.pin import PinWindow
from .ui.settings_dialog import SettingsDialog
from .ui.theme import app_icon

log = logging.getLogger(__name__)


class ShapeSnip(QObject):
    def __init__(self, app: QApplication):
        super().__init__()
        self._app = app
        self.settings = Settings.load()
        self.history = History()
        self.overlays: list[Overlay] = []
        self.pins: set[PinWindow] = set()
        self._dialog: SettingsDialog | None = None
        self._hidden_window = False
        self._starting = False

        self.window = MainWindow(self.history)
        self.window.captureRequested.connect(self.capture)
        self.window.settingsRequested.connect(self.open_settings)
        self.window.copyRequested.connect(self._copy_image)
        self.window.copyTextRequested.connect(self._copy_text)
        self.window.pinRequested.connect(lambda image: self.pin(image))
        self.window.saveRequested.connect(self._save_image)
        self.window.closed.connect(self._window_closed)

        self.tray: QSystemTrayIcon | None = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._make_tray()

        self.hotkey = Hotkey(self)
        connect(self.hotkey, self.capture)
        self.hotkey_problem = self._set_hotkey()

    # Starting up

    def _make_tray(self) -> None:
        menu = QMenu()
        for label, slot in (
            ("New snip", self.capture),
            ("History", self.show_window),
            ("Open snips folder", self._open_folder),
            ("Settings…", self.open_settings),
        ):
            action = QAction(label, menu)
            action.triggered.connect(lambda _=False, slot=slot: slot())
            menu.addAction(action)
        menu.addSeparator()
        menu.addAction("Quit", self.quit)
        self._tray_menu = menu
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_clicked)
        self.tray.show()

    def _tray_clicked(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        # On a Mac every click opens the menu, so a click must not also capture.
        if reason == QSystemTrayIcon.ActivationReason.Trigger and sys.platform != "darwin":
            self.capture()

    def _set_hotkey(self) -> str:
        """Returns what went wrong, or an empty string."""
        problem = ""
        try:
            self.hotkey.set(self.settings.hotkey)
        except HotkeyError as error:
            problem = str(error)
            log.warning("Shortcut %s was not set: %s", self.settings.hotkey, error)
        working = self.settings.hotkey if not problem else ""
        shown = QKeySequence(working).toString(QKeySequence.SequenceFormat.NativeText)
        self.window.show_shortcut(shown)
        if self.tray:
            self.tray.setToolTip(f"{APP_NAME}: {shown}" if shown else APP_NAME)
        return problem

    def begin(self, capture: bool = False) -> None:
        """Called once the event loop runs."""
        if capture:
            self.capture()
        elif self.tray is None or not self.settings.welcomed:
            self.show_window()
        if self.hotkey_problem:
            self.notify("The shortcut is not active", self.hotkey_problem)
        if not self.settings.welcomed:
            self.settings.welcomed = True
            self.settings.save()

    # Capturing

    def capture(self) -> None:
        if self.overlays or self._starting:
            return
        self._starting = True
        # Give our own window or the tray menu time to disappear from the picture.
        self._hidden_window = self.window.isVisible()
        if self._hidden_window:
            self.window.hide()
        QTimer.singleShot(250 if self._hidden_window else 120, self._capture_now)

    def _capture_now(self) -> None:
        self._starting = False
        try:
            shots = grab_all()
        except CaptureError as error:
            log.warning("Capture failed: %s", error)
            self._restore_window()
            self._alert(str(error))
            return
        ready = model.is_installed()
        s = self.settings
        for shot in shots:
            overlay = Overlay(shot, s.last_tool, s.last_stencil, s.outline, s.shadow, ready)
            overlay.cancelled.connect(self.cancel)
            overlay.actionPicked.connect(lambda action, overlay=overlay: self._finish(overlay, action))
            overlay.toolChanged.connect(self._remember_tool)
            overlay.stencilChanged.connect(self._remember_stencil)
            overlay.styleChanged.connect(self._remember_style)
            overlay.started.connect(lambda overlay=overlay: self._clear_others(overlay))
            self.overlays.append(overlay)
        for overlay in self.overlays:
            overlay.open()

    def _remember_tool(self, name: str) -> None:
        if self.settings.last_tool != name:
            self.settings.last_tool = name
            for overlay in self.overlays:
                if overlay.tool_name != name:
                    overlay.set_tool(name)

    def _remember_stencil(self, name: str) -> None:
        self.settings.last_stencil = name
        for overlay in self.overlays:
            overlay.set_stencil(name, pick=False)

    def _remember_style(self, name: str, on: bool) -> None:
        setattr(self.settings, name, on)

    def _clear_others(self, active: Overlay) -> None:
        for overlay in self.overlays:
            if overlay is not active and not overlay.selection.is_empty():
                overlay.clear()

    def _close_overlays(self) -> None:
        overlays, self.overlays = self.overlays, []
        for overlay in overlays:
            overlay.close()
        self.settings.save()

    def _restore_window(self) -> None:
        if self._hidden_window:
            self._hidden_window = False
            # Bring it back without taking the keyboard from the app being pasted into.
            self.window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            self.window.show()
            self.window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)

    def cancel(self) -> None:
        self._close_overlays()
        self._restore_window()
        self._quit_if_unreachable()

    # Using the result

    def style(self) -> Style:
        s = self.settings
        return Style(s.outline, s.outline_width, s.outline_color, s.shadow)

    def _finish(self, overlay: Overlay, action: str) -> None:
        image, selection = overlay.shot.image, overlay.pixel_selection()
        ratio = image.width() / max(1, overlay.width())
        corner = overlay.mapToGlobal(overlay.selection.bounds().center().toPoint())
        self._close_overlays()
        try:
            snip = cut_out(image, selection, self.style())
        except ValueError:
            self._restore_window()
            return

        if action == "copy":
            self._copy_image(snip)
        elif action == "save":
            self._save_image(snip)
        elif action == "save_as":
            self._save_as(snip)
        elif action == "pin":
            size = QPoint(round(snip.width() / ratio / 2), round(snip.height() / ratio / 2))
            self.pin(snip, corner - size, ratio)
        self._keep(snip, image, selection, wants_text=action == "text")
        self._restore_window()

    def _keep(self, snip: QImage, image: QImage, selection: Selection, wants_text: bool) -> None:
        """Add to history, and read the text when it is wanted now or for searching later."""
        settings = self.settings
        number = None
        if settings.history_enabled:
            try:
                number = self.history.add(snip, settings.history_limit)
            except Exception:  # noqa: BLE001 - the snip itself is already delivered
                log.exception("The snip was not added to history")
        if not wants_text and (number is None or not settings.history_text):
            return

        def done(text: str) -> None:
            if number is not None and text:
                self.history.set_text(number, text)
            if wants_text:
                if text:
                    self._copy_text(text)
                else:
                    self.notify("No text found", "Nothing readable was inside that shape.")

        def failed(error: Exception) -> None:
            log.warning("Text recognition failed: %s", error)
            if wants_text:
                self._alert(str(error))

        background.run(lambda: ocr.read_selection(image, selection, settings), done, failed)

    def _copy_image(self, image: QImage) -> None:
        output.copy_image(image)
        self.notify("Copied", f"{image.width()} × {image.height()} image, ready to paste.")

    def _copy_text(self, text: str) -> None:
        output.copy_text(text)
        short = " ".join(text.split())
        self.notify("Text copied", short if len(short) <= 120 else short[:120] + "…")

    def _write(self, image: QImage, target: Path) -> None:
        try:
            saved = output.save_png(image, target)
        except (OSError, RuntimeError) as error:
            self._alert(f"The snip could not be saved: {error}")
        else:
            self.notify("Saved", str(saved))

    def _save_image(self, image: QImage) -> None:
        self._write(image, self.settings.save_folder() / output.file_name())

    def _save_as(self, image: QImage) -> None:
        suggestion = str(self.settings.save_folder() / output.file_name())
        name, _ = QFileDialog.getSaveFileName(None, "Save snip", suggestion, "PNG image (*.png)")
        if name:
            path = Path(name)
            target = path if path.suffix.lower() == ".png" else path.with_name(path.name + ".png")
            target.unlink(missing_ok=True)  # the dialog already asked about replacing it
            self._write(image, target)

    def pin(self, image: QImage, position: QPoint | None = None, ratio: float | None = None) -> None:
        screen = self._app.primaryScreen()
        ratio = ratio or screen.devicePixelRatio()
        if position is None:
            center = screen.availableGeometry().center()
            position = center - QPoint(round(image.width() / ratio / 2), round(image.height() / ratio / 2))
        window = PinWindow(image, position, ratio)
        window.copyRequested.connect(self._copy_image)
        window.saveRequested.connect(self._save_image)
        window.closed.connect(self._unpin)
        self.pins.add(window)
        window.show()

    def _unpin(self, window: PinWindow) -> None:
        self.pins.discard(window)
        self._quit_if_unreachable()

    # Windows and messages

    def show_window(self) -> None:
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def _window_closed(self) -> None:
        self._quit_if_unreachable()

    def _quit_if_unreachable(self) -> None:
        """Without a tray icon or a working shortcut, a hidden app could never be opened again."""
        if self.tray or self.window.isVisible() or self.overlays or self.pins or self._starting:
            return
        if self.hotkey_problem or not self.settings.hotkey:
            # Clipboard contents on Linux vanish with the app, so stay for --capture shortcuts.
            if not sys.platform.startswith("linux"):
                self.quit()

    def open_settings(self) -> None:
        if self._dialog is not None:
            self._dialog.raise_()
            self._dialog.activateWindow()
            return
        dialog = SettingsDialog(self.settings, self.window if self.window.isVisible() else None)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.show_problem(self.hotkey_problem)

        def applied() -> None:
            self.hotkey_problem = self._set_hotkey()
            if self.hotkey_problem:
                dialog.show_problem(self.hotkey_problem)
            else:
                dialog.accept()

        def finished(result: int) -> None:
            self._dialog = None
            if result != SettingsDialog.DialogCode.Accepted:
                self.hotkey_problem = self._set_hotkey()

        dialog.applied.connect(applied)
        dialog.finished.connect(finished)
        self._dialog = dialog
        self.hotkey.stop()  # so that the current shortcut can be typed into the dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _open_folder(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        folder = self.settings.save_folder()
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            self._alert(f"The folder could not be opened: {error}")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def notify(self, title: str, message: str) -> None:
        log.info("%s: %s", title, message.splitlines()[0] if title != "Text copied" and message else "")
        if self.tray:
            self.tray.showMessage(title, message, app_icon(), 3000)

    def _alert(self, message: str) -> None:
        box = QMessageBox(QMessageBox.Icon.Warning, APP_NAME, message, QMessageBox.StandardButton.Ok)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self._box = box
        box.show()

    def quit(self) -> None:
        self._app.quit()

    def shut_down(self) -> None:
        self.hotkey.stop()
        if self.tray:
            self.tray.hide()
        background.wait()


# Only one copy runs. A second start passes its request to the first.


def _server_name() -> str:
    return f"shapesnip-{getpass.getuser()}"


def _send_to_running(command: str) -> bool:
    socket = QLocalSocket()
    socket.connectToServer(_server_name())
    if not socket.waitForConnected(300):
        return False
    socket.write(command.encode())
    socket.waitForBytesWritten(1000)
    socket.disconnectFromServer()
    return True


def _listen(controller: ShapeSnip) -> QLocalServer:
    QLocalServer.removeServer(_server_name())  # left over from a crash
    server = QLocalServer(controller)
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)

    def connected() -> None:
        socket = server.nextPendingConnection()

        def read() -> None:
            command = socket.readAll().data().decode("utf-8", "replace")
            controller.capture() if command == "capture" else controller.show_window()

        if socket.bytesAvailable():
            read()
        else:
            socket.readyRead.connect(read)
        socket.disconnected.connect(socket.deleteLater)

    server.newConnection.connect(connected)
    if not server.listen(_server_name()):
        log.warning("Other copies cannot reach this one: %s", server.errorString())
    return server


def _set_up_logging(verbose: bool) -> None:
    handlers: list[logging.Handler] = [
        RotatingFileHandler(data_dir() / "shapesnip.log", maxBytes=500_000, backupCount=1, encoding="utf-8")
    ]
    if sys.stderr is not None:  # windowed builds on Windows have no console
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="shapesnip", description="Take screenshots in any shape.")
    parser.add_argument("--capture", action="store_true", help="start a snip now")
    parser.add_argument("--self-test", action="store_true", help="check that this build works, then exit")
    parser.add_argument("--verbose", action="store_true", help="log more detail")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    options = parser.parse_args(arguments)

    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)
    _set_up_logging(options.verbose)

    if options.self_test:
        from .selftest import run

        return run()
    if _send_to_running("capture" if options.capture else "show"):
        return 0

    controller = ShapeSnip(app)
    server = _listen(controller)
    app.aboutToQuit.connect(controller.shut_down)
    # Let Ctrl+C in a terminal stop the app: Python only sees it when its code runs.
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    heartbeat = QTimer()
    heartbeat.start(500)
    heartbeat.timeout.connect(lambda: None)
    QTimer.singleShot(0, lambda: controller.begin(options.capture))
    code = app.exec()
    server.close()
    return code
