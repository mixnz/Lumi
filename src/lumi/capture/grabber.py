"""Frame grabbers: keep the latest frame (content area) of a chosen source."""

import importlib.util
import logging
import sys
import threading
import time
import types
from pathlib import Path
from typing import Protocol

import numpy as np

from lumi.capture.sources import parse_source_id

logger = logging.getLogger(__name__)


class CaptureError(RuntimeError):
    """The source cannot be captured."""


Area = tuple[int, int, int, int]  # left, top, right, bottom in frame pixels


class Frame:
    """The content area of one captured picture, kept as it arrived (RGB or BGRA, uint8).

    Converting a whole 4K frame costs far more than copying it, so only what is read is converted.
    """

    def __init__(self, rgb: np.ndarray | None, captured_at: float, bgra: np.ndarray | None = None) -> None:
        self._rgb = rgb
        self._bgra = bgra
        self.captured_at = captured_at  # time.monotonic()

    @classmethod
    def from_bgra(cls, bgra: np.ndarray, captured_at: float) -> "Frame":
        """``bgra`` is an ``(H, W, 4)`` array the frame may keep: nobody else writes to it."""
        return cls(None, captured_at, bgra)

    @property
    def channels(self) -> np.ndarray:
        """``(H, W, 3)`` colour channels without converting: RGB or BGR, for what ignores their order."""
        return self._rgb if self._bgra is None else self._bgra[:, :, :3]

    @property
    def width(self) -> int:
        return self.channels.shape[1]

    @property
    def height(self) -> int:
        return self.channels.shape[0]

    @property
    def rgb(self) -> np.ndarray:
        """The whole picture as RGB (converted on first use, then kept)."""
        if self._rgb is None:
            self._rgb = self.rgb_of((0, 0, self.width, self.height))
        return self._rgb

    def rgb_of(self, box: Area) -> np.ndarray:
        """The pixels inside ``box`` as RGB."""
        left, top, right, bottom = box
        if self._rgb is not None:
            return self._rgb[top:bottom, left:right]
        return np.ascontiguousarray(self._bgra[top:bottom, left:right, 2::-1])


class FrameGrabber(Protocol):
    def start(self, source_id: str) -> None:
        """Start capturing ``source_id`` (stops a previous source); raise ``CaptureError``."""
        ...

    def stop(self) -> None: ...

    def latest(self) -> Frame | None:
        """The most recent frame, or None if none has arrived yet."""
        ...

    @property
    def source_id(self) -> str | None: ...


class ImageFileGrabber:
    """Serves still images as frames: for tests and for trying the pipeline without a game."""

    def __init__(self, sources: dict[str, Path]) -> None:
        self._sources = sources
        self._frame: Frame | None = None
        self._source_id: str | None = None

    def start(self, source_id: str) -> None:
        from PIL import Image

        if source_id not in self._sources:
            raise CaptureError(f"Unknown source {source_id!r}.")
        with Image.open(self._sources[source_id]) as image:
            self._frame = Frame(np.array(image.convert("RGB")), time.monotonic())
        self._source_id = source_id

    def stop(self) -> None:
        self._frame, self._source_id = None, None

    def latest(self) -> Frame | None:
        return self._frame

    @property
    def source_id(self) -> str | None:
        return self._source_id


def _stub_opencv_if_missing() -> None:
    """``windows-capture`` imports OpenCV only to save images to disk, which Lumi never does.

    The package ships without OpenCV (about 90 MB), so a stand-in module lets the import succeed.
    """
    if "cv2" in sys.modules:  # checked first: ``find_spec`` fails on a module that has no spec (our stand-in)
        return
    if importlib.util.find_spec("cv2") is None:
        sys.modules["cv2"] = types.ModuleType("cv2")


class WindowsGrabber:
    """Windows Graphics Capture through the ``windows-capture`` package.

    Frames are copied at most every ``MIN_INTERVAL_MS`` (the library reuses its buffer). A
    window source is cropped to its client area; a monitor source is the whole screen.
    """

    MIN_INTERVAL_MS = 100

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._frame: Frame | None = None
        self._source_id: str | None = None
        self._control = None
        self._generation = 0  # tells the events of the current capture from those of an earlier one

    def start(self, source_id: str) -> None:
        from lumi.capture import win32

        _stub_opencv_if_missing()
        try:
            from windows_capture import WindowsCapture
        except ImportError as exc:
            raise CaptureError("The windows-capture package is not installed.") from exc
        try:
            kind, number = parse_source_id(source_id)
        except ValueError as exc:
            raise CaptureError(str(exc)) from exc
        self.stop()
        win32.ensure_dpi_aware()
        if kind == "window" and win32.window_geometry(number) is None:
            raise CaptureError("That window no longer exists.")
        options = {"monitor_index": number} if kind == "monitor" else {"window_hwnd": number}
        try:
            capture = WindowsCapture(
                cursor_capture=False,
                draw_border=False,
                minimum_update_interval=self.MIN_INTERVAL_MS,
                **options,
            )
        except Exception as exc:
            raise CaptureError(f"Cannot capture {source_id}: {exc}") from exc

        with self._lock:
            self._generation += 1
            generation = self._generation
            self._source_id, self._frame = source_id, None

        @capture.event
        def on_frame_arrived(frame, control):
            self._store(generation, kind, number, frame)

        @capture.event
        def on_closed():
            self._closed(generation)

        try:
            control = capture.start_free_threaded()
        except Exception as exc:
            self._closed(generation)
            raise CaptureError(f"Cannot capture {source_id}: {exc}") from exc
        with self._lock:
            if generation == self._generation:  # not already closed
                self._control = control

    def _closed(self, generation: int) -> None:
        """The source is gone (its window was closed): nothing is being captured any more."""
        with self._lock:
            if generation == self._generation:
                self._control, self._source_id, self._frame = None, None, None

    def _store(self, generation: int, kind: str, number: int, frame) -> None:
        """Keep ``frame`` as the latest frame. Runs on the capture library's thread, so an
        unexpected error is logged and the previous frame is kept."""
        try:
            self._store_frame(generation, kind, number, frame)
        except Exception:
            logger.warning("Could not read a captured frame", exc_info=True)

    def _store_frame(self, generation: int, kind: str, number: int, frame) -> None:
        from lumi.capture import win32
        from lumi.capture.geometry import client_crop

        buffer = frame.frame_buffer  # (H, W, 4) BGRA, reused by the library after this call
        top, left, height, width = 0, 0, buffer.shape[0], buffer.shape[1]
        if kind == "window":
            geometry = win32.window_geometry(number)
            if geometry is not None:
                crop = client_crop((width, height), geometry.frame_origin, geometry.client_origin, geometry.client_size)
                left, top, width, height = crop.left, crop.top, crop.width, crop.height
        bgra = np.array(buffer[top : top + height, left : left + width])  # a copy: the buffer is reused
        with self._lock:
            if generation == self._generation:
                self._frame = Frame.from_bgra(bgra, time.monotonic())

    def stop(self) -> None:
        with self._lock:
            self._generation += 1
            control, self._control = self._control, None
            self._frame, self._source_id = None, None
        if control is not None:
            try:
                control.stop()
            except Exception:
                pass

    def latest(self) -> Frame | None:
        with self._lock:
            return self._frame

    @property
    def source_id(self) -> str | None:
        with self._lock:
            return self._source_id
