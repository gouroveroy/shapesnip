"""Freeze the contents of every monitor."""

from __future__ import annotations

import logging
import os
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication, QImage, QScreen

log = logging.getLogger(__name__)
_NO_PORTAL = "No screenshot service answered. Install the xdg-desktop-portal package for your desktop."


class CaptureError(RuntimeError):
    """The screen could not be captured. The message is written for the user."""


@dataclass
class Shot:
    """One monitor and its contents, in physical pixels."""

    screen: QScreen
    image: QImage


def is_wayland() -> bool:
    return sys.platform.startswith("linux") and (
        os.environ.get("XDG_SESSION_TYPE") == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY"))
    )


def grab_all() -> list[Shot]:
    if sys.platform == "darwin":
        _require_macos_permission()
    if is_wayland():
        return _split(_portal_screenshot())
    shots = []
    for screen in QGuiApplication.screens():
        pixmap = screen.grabWindow(0)
        if pixmap.isNull():
            raise CaptureError(f"The screen {screen.name()} could not be captured.")
        image = pixmap.toImage().convertToFormat(QImage.Format.Format_RGB32)
        image.setDevicePixelRatio(1)  # work in physical pixels from here on
        shots.append(Shot(screen, image))
    if not shots:
        raise CaptureError("No screen was found.")
    return shots


def _split(desktop: QImage) -> list[Shot]:
    """Cut a picture of the whole desktop into one image per monitor."""
    screens = QGuiApplication.screens()
    whole = QRect()
    for screen in screens:
        whole = whole.united(screen.geometry())
    sx, sy = desktop.width() / whole.width(), desktop.height() / whole.height()
    shots = []
    for screen in screens:
        g = screen.geometry().translated(-whole.topLeft())
        left, top = round(g.x() * sx), round(g.y() * sy)
        right, bottom = round((g.x() + g.width()) * sx), round((g.y() + g.height()) * sy)
        part = desktop.copy(left, top, right - left, bottom - top)
        shots.append(Shot(screen, part.convertToFormat(QImage.Format.Format_RGB32)))
    return shots


def _require_macos_permission() -> None:
    try:
        import Quartz
    except ImportError:
        return
    if not Quartz.CGPreflightScreenCaptureAccess():
        Quartz.CGRequestScreenCaptureAccess()
        raise CaptureError(
            "macOS needs your permission first. Open System Settings, Privacy & Security, "
            "Screen & System Audio Recording, turn on ShapeSnip, then start ShapeSnip again."
        )


def _portal_screenshot(timeout: float = 60) -> QImage:
    """Ask the Wayland desktop for a screenshot through xdg-desktop-portal."""
    try:
        from jeepney import DBusAddress, HeaderFields, MatchRule, MessageType, message_bus, new_method_call
        from jeepney.io.blocking import Proxy, open_dbus_connection
    except ImportError as error:
        raise CaptureError("The jeepney package is needed to capture on Wayland.") from error

    portal = DBusAddress(
        "/org/freedesktop/portal/desktop",
        bus_name="org.freedesktop.portal.Desktop",
        interface="org.freedesktop.portal.Screenshot",
    )
    try:
        with open_dbus_connection(bus="SESSION") as bus:
            token = "shapesnip_" + uuid.uuid4().hex
            sender = bus.unique_name.lstrip(":").replace(".", "_")
            handle = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"
            rule = MatchRule(type="signal", interface="org.freedesktop.portal.Request", member="Response", path=handle)
            Proxy(message_bus, bus).AddMatch(rule)
            with bus.filter(rule) as responses:
                options = {"handle_token": ("s", token), "interactive": ("b", False)}
                call = new_method_call(portal, "Screenshot", "sa{sv}", ("", options))
                reply = bus.send_and_get_reply(call, timeout=timeout)
                if reply.header.message_type is MessageType.error:
                    if "ServiceUnknown" in reply.header.fields.get(HeaderFields.error_name, ""):
                        raise CaptureError(_NO_PORTAL)
                    raise CaptureError(f"The desktop refused the screenshot: {reply.body}")
                code, results = bus.recv_until_filtered(responses, timeout=timeout).body
    except (OSError, KeyError, TimeoutError) as error:
        raise CaptureError(_NO_PORTAL) from error
    if code != 0:
        raise CaptureError("The screenshot was cancelled or not allowed.")

    path = Path(unquote(urlparse(results["uri"][1]).path))
    image = QImage(str(path))
    try:
        path.unlink()  # the portal leaves a copy behind
    except OSError as error:
        log.debug("Portal file was not removed: %s", error)
    if image.isNull():
        raise CaptureError("The desktop returned an unreadable screenshot.")
    return image
