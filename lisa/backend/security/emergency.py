"""Emergency stop shared by the UI, voice loop, orchestrator and automation."""

from __future__ import annotations

import threading
import time


class EmergencyStopped(RuntimeError):
    pass


class EmergencyStop:
    def __init__(self) -> None:
        self._event = threading.Event()
        self._reason = ''
        self._since = 0.0
        self._lock = threading.Lock()

    @property
    def active(self) -> bool:
        return self._event.is_set()

    def trigger(self, reason: str = 'Emergency stop requested') -> None:
        with self._lock:
            self._reason = reason
            self._since = time.time()
            self._event.set()

    def reset(self) -> None:
        with self._lock:
            self._reason = ''
            self._since = 0.0
            self._event.clear()

    def check(self) -> None:
        if self._event.is_set():
            raise EmergencyStopped(self._reason or 'Emergency stop active')

    def status(self) -> dict:
        return {
            'active': self._event.is_set(),
            'reason': self._reason,
            'since': self._since,
        }


EMERGENCY = EmergencyStop()
