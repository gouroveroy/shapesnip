"""One system-wide keyboard shortcut, using each platform's own mechanism.

None of these watch your typing: the system is asked to report one key
combination and nothing else.
"""

from __future__ import annotations

import logging
import sys
import threading

from PySide6.QtCore import QObject, Qt, Signal

from .capture import is_wayland

log = logging.getLogger(__name__)


class HotkeyError(RuntimeError):
    """The shortcut could not be set. The message is written for the user."""


def parse(sequence: str) -> tuple[frozenset[str], str]:
    """Split "Ctrl+Alt+S" into ({"ctrl", "alt"}, "S").

    Names follow Qt: on a Mac, Ctrl is the Command key and Meta is Control.
    """
    parts = [part.strip() for part in sequence.replace("++", "+Plus").split("+")]
    modifiers = frozenset(part.lower() for part in parts[:-1])
    key = parts[-1]
    if not key or not modifiers <= {"ctrl", "alt", "shift", "meta"}:
        raise HotkeyError(f"“{sequence}” is not a valid shortcut.")
    alone = key.startswith("F") and key[1:].isdigit() or key == "Print"
    if not alone and not modifiers & {"ctrl", "alt", "meta"}:
        raise HotkeyError("Include Ctrl, Alt or the system key, so that normal typing is not affected.")
    return modifiers, key


class Hotkey(QObject):
    pressed = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._backend = None

    def set(self, sequence: str) -> None:
        """Replace the current shortcut. Raises HotkeyError and leaves none set on failure."""
        self.stop()
        if not sequence:
            return
        modifiers, key = parse(sequence)
        if sys.platform == "win32":
            backend = _Windows(self.pressed)
        elif sys.platform == "darwin":
            backend = _Mac(self.pressed)
        elif is_wayland():
            raise HotkeyError(
                "Wayland does not let apps set their own shortcut. In your system's keyboard settings, "
                "add a custom shortcut that runs: shapesnip --capture"
            )
        else:
            backend = _X11(self.pressed)
        backend.start(modifiers, key)
        self._backend = backend

    def stop(self) -> None:
        if self._backend is not None:
            self._backend.stop()
            self._backend = None


_TAKEN = "Another app already uses this shortcut. Choose a different one in Settings."


class _Windows:
    """RegisterHotKey, on a thread that owns the message queue."""

    _KEYS = {
        "Print": 0x2C, "Space": 0x20, "Ins": 0x2D, "Del": 0x2E, "Home": 0x24, "End": 0x23,
        "PgUp": 0x21, "PgDown": 0x22, "Left": 0x25, "Up": 0x26, "Right": 0x27, "Down": 0x28,
        "Pause": 0x13, "Tab": 0x09, "Return": 0x0D, "Backspace": 0x08,
        ";": 0xBA, "=": 0xBB, "Plus": 0xBB, ",": 0xBC, "-": 0xBD, ".": 0xBE, "/": 0xBF, "`": 0xC0,
        "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE,
    }  # fmt: skip
    _MODIFIERS = {"alt": 0x1, "ctrl": 0x2, "shift": 0x4, "meta": 0x8}
    _NO_REPEAT = 0x4000
    _WM_HOTKEY = 0x0312
    _WM_QUIT = 0x0012

    def __init__(self, signal):
        self._signal = signal
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._ready = threading.Event()
        self._registered = False

    @classmethod
    def key_code(cls, key: str) -> int | None:
        if len(key) == 1 and key.isascii() and key.isalnum():
            return ord(key.upper())
        if key.startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
            return 0x6F + int(key[1:])
        return cls._KEYS.get(key)

    def start(self, modifiers: frozenset[str], key: str) -> None:
        code = self.key_code(key)
        if code is None:
            raise HotkeyError(f"The key “{key}” cannot be used in a shortcut.")
        flags = self._NO_REPEAT
        for name in modifiers:
            flags |= self._MODIFIERS[name]
        self._thread = threading.Thread(target=self._listen, args=(flags, code), name="hotkey", daemon=True)
        self._thread.start()
        self._ready.wait(5)
        if not self._registered:
            raise HotkeyError(_TAKEN)

    def _listen(self, flags: int, code: int) -> None:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        message = wintypes.MSG()
        # Creates this thread's message queue, so stop() can always reach it.
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)
        self._registered = bool(user32.RegisterHotKey(None, 1, flags, code))
        self._ready.set()
        if not self._registered:
            return
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == self._WM_HOTKEY:
                self._signal.emit()
        user32.UnregisterHotKey(None, 1)

    def stop(self) -> None:
        if self._thread and self._thread.is_alive():
            import ctypes

            ctypes.windll.user32.PostThreadMessageW(self._thread_id, self._WM_QUIT, 0, 0)
            self._thread.join(2)


class _Mac:
    """Carbon's RegisterEventHotKey, which needs no accessibility permission."""

    _KEYS = {
        "Space": "Space", "Return": "Return", "Tab": "Tab", "Home": "Home", "End": "End",
        "PgUp": "PageUp", "PgDown": "PageDown", "Left": "LeftArrow", "Right": "RightArrow",
        "Up": "UpArrow", "Down": "DownArrow", "Backspace": "Delete", "Del": "ForwardDelete",
        ",": "ANSI_Comma", ".": "ANSI_Period", "/": "ANSI_Slash", ";": "ANSI_Semicolon",
        "-": "ANSI_Minus", "=": "ANSI_Equal", "[": "ANSI_LeftBracket", "]": "ANSI_RightBracket",
        "'": "ANSI_Quote", "\\": "ANSI_Backslash", "`": "ANSI_Grave",
    }  # fmt: skip
    _MODIFIERS = {"ctrl": "cmdKey", "alt": "optionKey", "shift": "shiftKey", "meta": "controlKey"}

    def __init__(self, signal):
        self._signal = signal
        self._registration = None

    def start(self, modifiers: frozenset[str], key: str) -> None:
        from quickmachotkey import constants, mask, quickHotKey

        if len(key) == 1 and key.isascii() and key.isalnum():
            name = f"ANSI_{key.upper()}"
        elif key.startswith("F") and key[1:].isdigit():
            name = key
        else:
            name = self._KEYS.get(key, "")
        code = getattr(constants, f"kVK_{name}", None)
        if code is None:
            raise HotkeyError(f"The key “{key}” cannot be used in a shortcut.")
        flags = mask(*(getattr(constants, self._MODIFIERS[name]) for name in modifiers))
        signal = self._signal

        def shapesnip_hotkey() -> None:
            signal.emit()

        self._registration = quickHotKey(virtualKey=code, modifierMask=flags)(shapesnip_hotkey)

    def stop(self) -> None:
        if self._registration is not None:
            self._registration.unregister()
            self._registration = None


class _X11:
    """XGrabKey, on its own connection and thread."""

    _KEYS = {
        "Space": "space", "Ins": "Insert", "Del": "Delete", "PgUp": "Page_Up", "PgDown": "Page_Down",
        "Plus": "plus", "Backspace": "BackSpace", "-": "minus", "=": "equal", ",": "comma",
        ".": "period", "/": "slash", ";": "semicolon", "'": "apostrophe", "`": "grave",
        "[": "bracketleft", "]": "bracketright", "\\": "backslash",
    }  # fmt: skip

    def __init__(self, signal):
        self._signal = signal
        self._display = None
        self._thread: threading.Thread | None = None
        self._stopping = threading.Event()
        self._grabs: list[tuple[int, int]] = []

    def start(self, modifiers: frozenset[str], key: str) -> None:
        try:
            from Xlib import XK, X, error
            from Xlib.display import Display
        except ImportError as problem:
            raise HotkeyError("The python-xlib package is needed for a system-wide shortcut.") from problem
        try:
            display = Display()
        except (error.DisplayError, OSError) as problem:
            raise HotkeyError("The X11 display could not be reached.") from problem

        name = key.lower() if len(key) == 1 and key.isalpha() else self._KEYS.get(key, key)
        code = display.keysym_to_keycode(XK.string_to_keysym(name))
        if not code:
            display.close()
            raise HotkeyError(f"The key “{key}” is not on this keyboard.")
        flags = 0
        for modifier in modifiers:
            flags |= {
                "ctrl": X.ControlMask, "alt": X.Mod1Mask, "shift": X.ShiftMask, "meta": X.Mod4Mask,
            }[modifier]  # fmt: skip
        root = display.screen().root
        refused = error.CatchError(error.BadAccess)
        # Caps Lock and Num Lock count as modifiers, so grab the key with each of them too.
        for locks in (0, X.LockMask, X.Mod2Mask, X.LockMask | X.Mod2Mask):
            root.grab_key(code, flags | locks, False, X.GrabModeAsync, X.GrabModeAsync, onerror=refused)
            self._grabs.append((code, flags | locks))
        display.sync()
        if refused.get_error():
            display.close()
            raise HotkeyError(_TAKEN)
        self._display = display
        self._thread = threading.Thread(target=self._listen, args=(X.KeyPress,), name="hotkey", daemon=True)
        self._thread.start()

    def _listen(self, key_press: int) -> None:
        import select

        display = self._display
        while not self._stopping.is_set():
            # Everything touching this connection happens on this thread.
            while display.pending_events():
                if display.next_event().type == key_press:
                    self._signal.emit()
            select.select([display.fileno()], [], [], 0.25)
        root = display.screen().root
        for code, flags in self._grabs:
            root.ungrab_key(code, flags)
        display.sync()
        display.close()

    def stop(self) -> None:
        self._stopping.set()
        if self._thread:
            self._thread.join(2)


def connect(hotkey: Hotkey, slot) -> None:
    """Backends signal from their own thread, so always hand over through the event loop."""
    hotkey.pressed.connect(slot, Qt.ConnectionType.QueuedConnection)
