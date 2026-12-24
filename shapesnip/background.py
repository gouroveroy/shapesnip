"""Run slow work off the main thread and deliver the result back on it."""

from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot

log = logging.getLogger(__name__)
_alive: set[_Relay] = set()


class _Relay(QObject):
    """Lives on the main thread, so its slots run there."""

    finished = Signal(object, object)

    def __init__(self, done: Callable | None, failed: Callable | None):
        super().__init__()
        self._done = done
        self._failed = failed
        self.finished.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    @Slot(object, object)
    def _deliver(self, result, error) -> None:
        _alive.discard(self)
        if error is None:
            if self._done:
                self._done(result)
        elif self._failed:
            self._failed(error)
        else:
            log.error("Background task failed: %s", error)


class _Job(QRunnable):
    def __init__(self, work: Callable, relay: _Relay):
        super().__init__()
        self._work = work
        self._relay = relay

    def run(self) -> None:
        result = error = None
        try:
            result = self._work()
        except Exception as caught:  # noqa: BLE001 - reported to the caller
            log.debug("Background task raised", exc_info=True)
            error = caught
        try:
            self._relay.finished.emit(result, error)
        except RuntimeError:
            pass  # the app is closing


def run(work: Callable, done: Callable | None = None, failed: Callable | None = None) -> None:
    """Call work() on a worker thread, then done(result) or failed(error) here."""
    relay = _Relay(done, failed)
    _alive.add(relay)
    QThreadPool.globalInstance().start(_Job(work, relay))


def wait(milliseconds: int = 3000) -> bool:
    return QThreadPool.globalInstance().waitForDone(milliseconds)
