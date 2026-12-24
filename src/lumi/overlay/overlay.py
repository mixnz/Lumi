"""The in-game subtitle: shows each new Vietnamese line near the region it was read from.

A worker thread owns the transparent window. ``show`` hands it a line from any thread; the thread
keeps the stacks of lines (``overlay_model``), draws a frame when something moves or must fade, and
sleeps otherwise.
"""

import logging
import queue
import threading
import time
from collections.abc import Callable
from typing import Protocol

from PIL import Image

from lumi.overlay.overlay_config import OverlayConfig, OverlaySettings
from lumi.overlay.overlay_model import OverlayModel
from lumi.overlay.overlay_render import LineRenderer, Style, box_width, place_box

logger = logging.getLogger(__name__)

FRAME_S = 1 / 30  # while something moves
Box = tuple[int, int, int, int]  # left, top, right, bottom in screen pixels


class SubtitleWindow(Protocol):
    def show(self, image: Image.Image, x: int, y: int) -> None: ...
    def hide(self) -> None: ...
    def pump(self) -> None: ...
    def close(self) -> None: ...


class SubtitleOverlay:
    """``locate(region_name)`` returns ``(region box, captured area box)`` in screen pixels, or None."""

    def __init__(
        self,
        config: OverlayConfig,
        locate: Callable[[str], tuple[Box, Box] | None],
        window_factory: Callable[[], SubtitleWindow],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._config = config
        self._locate = locate
        self._window_factory = window_factory
        self._clock = clock
        self._inbox: queue.Queue[tuple] = queue.Queue()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._model = OverlayModel()
        self._renderer: LineRenderer | None = None
        self._window: SubtitleWindow | None = None
        self._failed = False

    def show(self, region: str, text: str, spoken: bool = False, shown: str | None = None) -> None:
        """Queue ``text`` (Vietnamese) for the region it was read from. Safe from any thread.

        ``spoken``: the line is also read aloud, so it stays until ``speech_line`` / ``speech_failed`` say so.
        ``shown``: what to draw instead of ``text`` (developer mode).
        """
        if text.strip():
            self._post(("show", region, text.strip(), spoken, shown))

    def caption(self, region: str, text: str, final: bool) -> None:
        """Words as they are heard: the line is rewritten until ``final``. Safe from any thread."""
        if text.strip():
            self._post(("caption", region, text.strip(), final))

    def speech_line(self, text: str, state: str, seconds: float = 0.0) -> None:
        """The speech queue's report: ``state`` is "started" (``seconds`` of audio) or "finished"."""
        self._post((state, text.strip(), seconds))

    def speech_failed(self, text: str) -> None:
        self._post(("failed", text.strip(), 0.0))

    def clear(self) -> None:
        """Take every line off the screen (another profile: its regions are not these)."""
        self._post(("clear",))

    def _post(self, item: tuple) -> None:
        if self._config.get().enabled:
            self._inbox.put(item)
            self._wake.set()

    def start(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="lumi-overlay", daemon=True)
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
        """Take in new lines and draw one frame; returns how long to sleep (``None`` = until woken)."""
        settings = self._config.get()
        if not settings.enabled:
            self._drain()
            self._model.clear()
            self._hide()
            return None
        renderer = self._renderer_for(settings)
        while True:
            try:
                item = self._inbox.get_nowait()
            except queue.Empty:
                break
            self._apply(item, renderer, settings, now)
        self._draw(self._model.frame(now), renderer, settings)
        if self._model.busy(now):
            return FRAME_S
        deadline = self._model.next_deadline(now)
        return None if deadline is None else max(deadline - now, 0.01)

    def _apply(self, item: tuple, renderer: LineRenderer, settings: OverlaySettings, now: float) -> None:
        kind = item[0]
        if kind == "show":
            _, region, text, spoken, shown = item
            placed = self._locate(region)
            if placed is not None:
                width = box_width(placed[0][2] - placed[0][0], placed[1][2] - placed[1][0])
                self._model.add(region, text, renderer.height_of(shown or text, width), now, spoken, shown)
        elif kind == "caption":
            _, region, text, final = item
            placed = self._locate(region)
            if placed is not None:
                width = box_width(placed[0][2] - placed[0][0], placed[1][2] - placed[1][0])
                self._model.caption(region, text, renderer.height_of(text, width), now, final)
        elif kind == "started":
            self._model.speech_started(item[1], item[2], now)
        elif kind == "finished":
            self._model.speech_finished(item[1], now)
        elif kind == "failed":
            self._model.speech_failed(item[1], now)
        elif kind == "clear":
            self._model.clear()

    def _drain(self) -> None:
        while not self._inbox.empty():
            self._inbox.get_nowait()

    def _renderer_for(self, settings: OverlaySettings) -> LineRenderer:
        style = Style(settings.font_size, settings.background)
        if self._renderer is None or self._renderer.style != style:
            self._renderer = LineRenderer(style)
        return self._renderer

    def _draw(self, frame: dict, renderer: LineRenderer, settings: OverlaySettings) -> None:
        pictures: list[tuple[int, int, Image.Image]] = []
        for region, rows in frame.items():
            placed = self._locate(region)
            if placed is None:
                continue
            region_box, area = placed
            width = box_width(region_box[2] - region_box[0], area[2] - area[0])
            shown = [row.up + row.height for row in rows]
            if not shown:
                continue
            height = min(max(round(max(shown)), 1), area[3] - area[1])  # as tall as what is on screen, so it fits near the region
            lift = round((area[3] - area[1]) * settings.offset / 100)
            x, y = place_box(region_box, area, width, height, lift)
            pictures.append((x, y, renderer.render(rows, width, height)))
        if not pictures:
            self._hide()
            return
        left, top = min(p[0] for p in pictures), min(p[1] for p in pictures)
        right = max(p[0] + p[2].width for p in pictures)
        bottom = max(p[1] + p[2].height for p in pictures)
        canvas = Image.new("RGBA", (right - left, bottom - top), (0, 0, 0, 0))
        for x, y, picture in pictures:
            canvas.alpha_composite(picture, (x - left, y - top))
        window = self._ensure_window()
        if window is not None:
            window.show(canvas, left, top)

    def _ensure_window(self) -> SubtitleWindow | None:
        if self._window is None and not self._failed:
            try:
                self._window = self._window_factory()
            except Exception:
                self._failed = True  # say it once, then stay quiet
                logger.exception("The subtitle window could not be created")
        return self._window

    def _hide(self) -> None:
        if self._window is not None:
            self._window.hide()
