"""The frame drawn on screen around a manual region: blue when it is selected, green while it is read."""

import logging
import queue
import threading
import time
from collections.abc import Callable

from PIL import Image, ImageDraw, ImageFont

from lumi.overlay.overlay import Box, SubtitleWindow
from lumi.overlay.overlay_render import _font_path

logger = logging.getLogger(__name__)

SELECTED = (80, 170, 255)
SCANNING = (90, 210, 120)
BORDER = 4
LABEL_HEIGHT = 30
SELECTED_SECONDS = 1.5
MIN_SIDE = 24


def marker_image(width: int, height: int, label: str, colour: tuple[int, int, int]) -> Image.Image:
    """A frame ``width`` x ``height`` (the region) with its name on a tab above it: the picture is
    ``LABEL_HEIGHT`` pixels taller than the region."""
    width, height = max(width, MIN_SIDE), max(height, MIN_SIDE)
    picture = Image.new("RGBA", (width, height + LABEL_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(picture)
    path = _font_path()
    font = ImageFont.truetype(path, 20) if path else ImageFont.load_default(20)
    draw.rectangle((0, LABEL_HEIGHT, width - 1, height + LABEL_HEIGHT - 1), outline=colour + (255,), width=BORDER)
    tab = min(width, round(draw.textlength(label, font=font)) + 20)
    draw.rectangle((0, 0, tab - 1, LABEL_HEIGHT), fill=colour + (255,))
    draw.text((10, LABEL_HEIGHT / 2), label, font=font, fill=(0, 0, 0, 255), anchor="lm")
    return picture


class RegionMarker:
    """``locate(region name)`` gives ``(region box, area box)`` in screen pixels (or None).

    A worker thread owns the window, like the subtitle overlay does."""

    def __init__(
        self,
        locate: Callable[[str], tuple[Box, Box] | None],
        window_factory: Callable[[], SubtitleWindow],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._locate = locate
        self._window_factory = window_factory
        self._clock = clock
        self._inbox: queue.Queue[tuple[str, str, float]] = queue.Queue()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._window: SubtitleWindow | None = None
        self._failed = False
        self._current: tuple[str, str, float] | None = None  # name, "selected" | "scanning", until
        self._drawn: tuple | None = None

    def show(self, name: str, kind: str, seconds: float) -> None:
        """Frame the region ``name`` for ``seconds`` (``kind``: "selected" or "scanning"). Any thread."""
        self._inbox.put((name, kind, seconds))
        self._wake.set()

    def start(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="lumi-marker", daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 3.0) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout)
        self._thread = None

    def _run(self) -> None:
        timeout: float | None = None
        try:
            while not self._stop.is_set():
                self._wake.wait(timeout)
                self._wake.clear()
                timeout = self.step(self._clock())
                if self._window is not None:
                    self._window.pump()
        finally:
            if self._window is not None:
                self._window.close()
                self._window = None

    def step(self, now: float) -> float | None:
        """Take in new requests and draw; returns how long to sleep (``None`` = until woken)."""
        while True:
            try:
                name, kind, seconds = self._inbox.get_nowait()
            except queue.Empty:
                break
            self._current = (name, kind, now + seconds)
            self._drawn = None
        if self._current is None or now >= self._current[2]:
            self._current, self._drawn = None, None
            if self._window is not None:
                self._window.hide()
            return None
        name, kind, until = self._current
        placed = self._locate(name)
        if placed is None:
            if self._window is not None:
                self._window.hide()
            return until - now
        (left, top, right, bottom), _ = placed
        key = (name, kind, left, top, right, bottom)
        if key != self._drawn:  # draw again only when something changed (a window may have moved)
            colour = SCANNING if kind == "scanning" else SELECTED
            picture = marker_image(right - left, bottom - top, name + (" · đang đọc" if kind == "scanning" else ""), colour)
            window = self._ensure_window()
            if window is not None:
                window.show(picture, left, top - LABEL_HEIGHT)
            self._drawn = key
        return min(until - now, 0.25)

    def _ensure_window(self) -> SubtitleWindow | None:
        if self._window is None and not self._failed:
            try:
                self._window = self._window_factory()
            except Exception:
                self._failed = True
                logger.exception("The region marker window could not be created")
        return self._window
