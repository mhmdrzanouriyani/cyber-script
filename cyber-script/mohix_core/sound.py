"""Tiny sound effects with no extra packages.

Windows: winsound.Beep (built into Python). Other OSes: falls back to the
terminal bell. Sounds play on a background thread so the UI never freezes.
"""
from __future__ import annotations

import threading
import time
from typing import Callable

try:
    import winsound  # type: ignore[import-not-found]
except ImportError:  # macOS / Linux
    winsound = None


class Sound:
    def __init__(self, enabled: bool = True, bell: Callable[[], None] | None = None) -> None:
        self.enabled = enabled
        self._bell = bell
        self._busy = threading.Lock()

    def _play(self, notes: list[tuple[int, int]], priority: bool = False) -> None:
        """notes = [(frequency Hz, duration ms)]; frequency 0 = silence."""
        if not self.enabled:
            return
        if winsound is None:
            if self._bell and priority:
                self._bell()
            return

        def run() -> None:
            # Skip small sounds while another one plays; alarms wait their turn.
            if not self._busy.acquire(blocking=priority):
                return
            try:
                for freq, ms in notes:
                    if freq:
                        winsound.Beep(freq, ms)
                    else:
                        time.sleep(ms / 1000)
            finally:
                self._busy.release()

        threading.Thread(target=run, daemon=True).start()

    def boot(self) -> None:
        self._play([(600, 50), (900, 50), (1200, 90)])

    def blip(self) -> None:
        self._play([(1500, 35)])

    def found(self) -> None:
        self._play([(1000, 50), (1500, 70)])

    def ok(self) -> None:
        self._play([(1200, 60), (1800, 100)])

    def alarm(self) -> None:
        self._play([(880, 160), (660, 160)] * 3, priority=True)
