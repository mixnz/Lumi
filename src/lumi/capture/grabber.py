"""Frame grabbers: keep the latest frame (content area, RGB) of a chosen source."""

import importlib.util
import logging
import sys
import threading
import time
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from lumi.capture.sources import parse_source_id

logger = logging.getLogger(__name__)


class CaptureError(RuntimeError):
    """The source cannot be captured."""


@dataclass(frozen=True)
class Frame:
    rgb: np.ndarray  # (H, W, 3) uint8, the content area
    captured_at: float  # time.monotonic()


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

        @capture.event
        def on_frame_arrived(frame, control):
            self._store(kind, number, frame)

        @capture.event
        def on_closed():
            with self._lock:
                self._control = None

        try:
            control = capture.start_free_threaded()
        except Exception as exc:
            raise CaptureError(f"Cannot capture {source_id}: {exc}") from exc
        with self._lock:
            self._control, self._source_id, self._frame = control, source_id, None

    def _store(self, kind: str, number: int, frame) -> None:
        """Keep ``frame`` as the latest frame. Runs on the capture library's thread, so an
        unexpected error is logged and the previous frame is kept."""
        try:
            self._store_frame(kind, number, frame)
        except Exception:
            logger.warning("Could not read a captured frame", exc_info=True)

    def _store_frame(self, kind: str, number: int, frame) -> None:
        from lumi.capture import win32
        from lumi.capture.geometry import client_crop

        buffer = frame.frame_buffer  # (H, W, 4) BGRA, reused by the library after this call
        top, left, height, width = 0, 0, buffer.shape[0], buffer.shape[1]
        if kind == "window":
            geometry = win32.window_geometry(number)
            if geometry is not None:
                crop = client_crop((width, height), geometry.frame_origin, geometry.client_origin, geometry.client_size)
                left, top, width, height = crop.left, crop.top, crop.width, crop.height
        rgb = np.ascontiguousarray(buffer[top : top + height, left : left + width, 2::-1])
        with self._lock:
            self._frame = Frame(rgb, time.monotonic())

    def stop(self) -> None:
        with self._lock:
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
