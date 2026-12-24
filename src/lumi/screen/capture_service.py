"""Capture control: the chosen source, the latest frame, the regions and one-off OCR tests."""

import io
import time
from collections.abc import Callable

from PIL import Image

from lumi.screen.grabber import CaptureError, Frame, FrameGrabber
from lumi.screen.sources import SourceInfo, SourceLister
from lumi.languages import get_language
from lumi.ocr.engines import EngineRegistry
from lumi.screen.regions import Region, crop_box, validate_regions

PREVIEW_MAX_WIDTH = 1280
PREVIEW_QUALITY = 80


class NoFrameError(RuntimeError):
    """Nothing is being captured yet, so there is no frame."""


class CaptureService:
    """The regions are those of the active profile; this service only holds them."""

    def __init__(self, grabber: FrameGrabber, lister: SourceLister, engines: EngineRegistry) -> None:
        self._grabber = grabber
        self._lister = lister
        self._engines = engines
        self._regions: list[Region] = []
        self._language = "en"
        self._still: Frame | None = None  # the last picture taken by ``snapshot``

    @property
    def grabber(self) -> FrameGrabber:
        return self._grabber

    @property
    def engines(self) -> EngineRegistry:
        return self._engines

    def list_sources(self) -> list[SourceInfo]:
        return self._lister.list_sources()

    def engine_availability(self) -> dict[str, bool]:
        return self._engines.available()

    def start(self, source_id: str) -> dict:
        self._grabber.start(source_id)
        return self.status()

    def stop(self) -> dict:
        self._still = self._grabber.latest() or self._still  # the last picture stays for drawing regions
        self._grabber.stop()
        return self.status()

    def snapshot(self, source_id: str, timeout: float = 4.0, step: float = 0.05) -> dict:
        """Keep one still picture of ``source_id`` for drawing regions and testing OCR.

        While reading (the source is being captured) the latest frame is kept. Otherwise the source is
        captured just long enough to get one frame and then released, so nothing keeps running.
        """
        running = self._grabber.source_id
        if running is not None and running != source_id:
            raise CaptureError("Stop reading first to take a picture of another source.")
        if running is None:
            self._grabber.start(source_id)
        try:
            deadline = time.monotonic() + timeout
            frame = self._grabber.latest()
            while frame is None and time.monotonic() < deadline:
                time.sleep(step)
                frame = self._grabber.latest()
        finally:
            if running is None:
                self._grabber.stop()
        if frame is None:
            raise CaptureError("No picture arrived. If the window is minimized, open it again and retry.")
        self._still = frame
        return self.status()

    @staticmethod
    def _frame_info(frame: Frame | None) -> dict | None:
        if frame is None:
            return None
        return {"width": frame.width, "height": frame.height, "age_ms": round((time.monotonic() - frame.captured_at) * 1000)}

    def status(self) -> dict:
        source_id = self._grabber.source_id
        live = self._grabber.latest()
        shown = live if live is not None else self._still
        return {
            "running": source_id is not None,
            "source_id": source_id,
            "frame": self._frame_info(shown),
            "still": live is None and self._still is not None,
        }

    def _frame(self) -> Frame:
        frame = self._grabber.latest() or self._still
        if frame is None:
            raise NoFrameError("No picture yet: choose a source and take a picture first.")
        return frame

    def preview_jpeg(self) -> bytes:
        frame = self._frame()
        image = Image.fromarray(frame.rgb)
        if image.width > PREVIEW_MAX_WIDTH:
            image = image.resize((PREVIEW_MAX_WIDTH, round(image.height * PREVIEW_MAX_WIDTH / image.width)), Image.BILINEAR)
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=PREVIEW_QUALITY)
        return buffer.getvalue()

    def regions(self) -> list[Region]:
        return list(self._regions)

    def screen_boxes(
        self, region_name: str, area_of: Callable[[str], tuple[int, int, int, int] | None] | None = None
    ) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]] | None:
        """``(region box, captured area box)`` in screen pixels for the region called ``region_name``.

        ``None`` when there is no such region, nothing is captured, or the source cannot be placed.
        """
        region = next((r for r in self._regions if r.name == region_name), None)
        source = self._grabber.source_id
        if region is None or source is None:
            return None
        if area_of is None:
            from lumi.screen.win32 import source_screen_area as area_of
        area = area_of(source)
        if area is None:
            return None
        left, top, right, bottom = area
        box = crop_box(region, right - left, bottom - top)
        return (left + box[0], top + box[1], left + box[2], top + box[3]), area

    def set_language(self, language: str) -> None:
        self._language = language

    def set_regions(self, regions: list[Region]) -> list[Region]:
        self._regions = validate_regions(regions)
        return self.regions()

    def test_ocr(self, region: Region) -> dict:
        """Read ``region`` from the latest frame once. The region need not be saved."""
        (region,) = validate_regions([region])
        frame = self._frame()
        left, top, right, bottom = crop_box(region, frame.width, frame.height)
        engine = self._engines.get(get_language(self._language).engine(region.engine), self._language)
        started = time.perf_counter()
        text = engine.recognize(frame.rgb_of((left, top, right, bottom)))
        return {"text": text, "ms": round((time.perf_counter() - started) * 1000), "box": [left, top, right, bottom]}


__all__ = ["CaptureService", "NoFrameError", "CaptureError"]
