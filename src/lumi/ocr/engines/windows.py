"""The OCR built into Windows; its input is prepared by ``image.preprocess.soft_whiteness``."""

import asyncio
import threading

import numpy as np

from lumi.languages import DEFAULT_LANGUAGE, get_language
from lumi.ocr.base import BaseOcr, OcrLine
from lumi.ocr.engines.common import OcrUnavailableError
from lumi.ocr.image.preprocess import soft_whiteness


class WindowsOcr(BaseOcr):
    name = "windows"
    GAMMA = 2.0
    readings = 3  # it gains from several readings of crops shifted a few pixels
    paragraph_factor = 1.9  # word boxes are about as tall as the text; a line is ~1.4x that apart, a paragraph ~2.7x

    def __init__(self, language: str = DEFAULT_LANGUAGE) -> None:
        try:
            from winrt.windows.globalization import Language
            from winrt.windows.media.ocr import OcrEngine as WinRtOcrEngine
        except ImportError as exc:
            raise OcrUnavailableError("The Windows OCR packages (winrt-*) are not installed.") from exc
        chosen = get_language(language)
        engine = WinRtOcrEngine.try_create_from_language(Language(chosen.windows_tag))
        if engine is None:
            raise OcrUnavailableError(f"The OCR language pack for {chosen.title} is not installed in Windows.")
        self._engine = engine
        self._lock = threading.Lock()

    def read_lines(self, rgb: np.ndarray) -> list[OcrLine]:
        prepared = soft_whiteness(rgb, self.GAMMA)
        with self._lock:
            return asyncio.run(self._recognize(prepared))

    async def _recognize(self, rgb: np.ndarray) -> list[OcrLine]:
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.storage.streams import DataWriter

        height, width = rgb.shape[:2]
        bgra = np.empty((height, width, 4), dtype=np.uint8)
        bgra[..., 0], bgra[..., 1], bgra[..., 2], bgra[..., 3] = rgb[..., 2], rgb[..., 1], rgb[..., 0], 255
        writer = DataWriter()
        writer.write_bytes(bgra.tobytes())
        bitmap = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8, width, height)
        result = await self._engine.recognize_async(bitmap)
        lines = []
        for line in result.lines:
            rects = [word.bounding_rect for word in line.words]
            if rects:
                lines.append(OcrLine(line.text, min(r.y for r in rects), max(r.y + r.height for r in rects)))
        return lines
