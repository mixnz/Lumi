"""Capture control: the chosen source, the latest frame, the regions and one-off OCR tests."""

import io
import time
from collections.abc import Callable

from PIL import Image

from lumi.capture.grabber import CaptureError, Frame, FrameGrabber
from lumi.capture.sources import SourceInfo, SourceLister
from lumi.ocr.engines import EngineRegistry
from lumi.regions import Region, crop_box, validate_regions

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
        self._grabber.stop()
        return self.status()

    def status(self) -> dict:
        source_id = self._grabber.source_id
        frame = self._grabber.latest()
        info = None
        if frame is not None:
            height, width = frame.rgb.shape[:2]
            info = {"width": width, "height": height, "age_ms": round((time.monotonic() - frame.captured_at) * 1000)}
        return {"running": source_id is not None, "source_id": source_id, "frame": info}

    def _frame(self) -> Frame:
        frame = self._grabber.latest()
        if frame is None:
            raise NoFrameError("No frame yet: start capturing a source first.")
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
            from lumi.capture.win32 import source_screen_area as area_of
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
        height, width = frame.rgb.shape[:2]
        left, top, right, bottom = crop_box(region, width, height)
        engine = self._engines.get(region.engine, self._language)
        started = time.perf_counter()
        text = engine.recognize(frame.rgb[top:bottom, left:right])
        return {"text": text, "ms": round((time.perf_counter() - started) * 1000), "box": [left, top, right, bottom]}


__all__ = ["CaptureService", "NoFrameError", "CaptureError"]
