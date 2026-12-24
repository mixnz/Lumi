"""The hotkeys of the manual regions: one switches between them, one reads the chosen one for a while."""

import logging
import threading
import time
from collections.abc import Callable

from lumi.hotkeys import HotkeyConfig
from lumi.overlay.overlay_marker import SELECTED_SECONDS, RegionMarker
from lumi.screen.regions import Region

logger = logging.getLogger(__name__)


class ManualScan:
    """``scan(name, seconds)`` starts a hotkey read (``OcrSource.scan``); ``watching()`` says whether
    the screen is being read at all (the hotkeys do nothing before "Bắt đầu")."""

    def __init__(
        self,
        config: HotkeyConfig,
        scan: Callable[[str, float], bool],
        watching: Callable[[], bool],
        marker: RegionMarker,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._config = config
        self._scan = scan
        self._watching = watching
        self._marker = marker
        self._clock = clock
        self._framed_until = 0.0  # while the frame is on screen, the next press moves on
        self._lock = threading.Lock()
        self._names: list[str] = []
        self._selected = -1

    def set_regions(self, regions: list[Region]) -> None:
        """The manual regions of the profile in use, in list order; the choice is kept if it still exists."""
        with self._lock:
            current = self._names[self._selected] if 0 <= self._selected < len(self._names) else None
            self._names = [r.name for r in regions if r.mode == "manual"]
            self._selected = self._names.index(current) if current in self._names else -1

    @property
    def selected(self) -> str | None:
        with self._lock:
            return self._names[self._selected] if 0 <= self._selected < len(self._names) else None

    def on_hotkey(self, name: str) -> None:
        if name == "cycle":
            self.cycle()
        elif name == "scan":
            self.start_scan()

    def cycle(self) -> str | None:
        """Frame the chosen region again when no frame is on screen; while one is, choose the next region
        (the first one when nothing was chosen yet)."""
        if not self._watching():
            return None
        with self._lock:
            if not self._names:
                return None
            now = self._clock()
            if self._selected < 0 or now < self._framed_until:
                self._selected = (self._selected + 1) % len(self._names)
            name = self._names[self._selected]
            self._framed_until = now + SELECTED_SECONDS
        self._marker.show(name, "selected", SELECTED_SECONDS)
        return name

    def start_scan(self) -> str | None:
        """Read the chosen region (the first one if none was chosen yet) for the configured time."""
        if not self._watching():
            return None
        with self._lock:
            if not self._names:
                return None
            if self._selected < 0:
                self._selected = 0
            name = self._names[self._selected]
        seconds = self._config.get().seconds
        if not self._scan(name, seconds):
            logger.info("The region %r cannot be read by hotkey now", name)
            return None
        self._framed_until = self._clock() + seconds
        self._marker.show(name, "scanning", seconds)
        return name
