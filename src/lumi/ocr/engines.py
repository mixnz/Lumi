"""OCR engines behind one interface.

``windows``: the OCR built into Windows (fast, no model; needs the language pack of the source language).
``rapidocr``: PaddleOCR recognition on ONNX Runtime (CPU, ~50 ms per line, portable); it reads
the lines found by ``locate.find_lines``. The Windows engine applies ``preprocess.soft_whiteness``.
"""

import asyncio
import importlib.util
import re
import threading
from collections.abc import Callable
from typing import Protocol

import numpy as np

from lumi.languages import DEFAULT_LANGUAGE, get_language
from lumi.ocr.plausible import looks_like_text
from lumi.ocr.locate import find_lines
from lumi.ocr.preprocess import soft_whiteness
from lumi.ocr.read_log import READS


class OcrUnavailableError(RuntimeError):
    """The engine cannot run here (package or language pack missing)."""


class OcrEngine(Protocol):
    name: str

    def recognize(self, rgb: np.ndarray) -> str:
        """Return the text found in an ``(H, W, 3)`` uint8 RGB crop ("" if none)."""
        ...


def clean_text(text: str) -> str:
    """One space between words; a newline (a paragraph break) is kept, one per break."""
    rows = (re.sub(r"[^\S\n]+", " ", row).strip() for row in text.split("\n"))
    return "\n".join(row for row in rows if row)


def join_lines(lines: list[tuple[str, float, float]], factor: float) -> str:
    """Join text lines ``(text, top, bottom)``, top to bottom, into paragraphs.

    A line starts a new paragraph (a newline before it) when its centre is further than ``factor``
    times the lines' height below the centre of the line before.
    """
    out: list[str] = []
    previous: tuple[float, float] | None = None
    for text, top, bottom in lines:
        if not text.strip():
            continue
        if previous is not None:
            height = ((bottom - top) + (previous[1] - previous[0])) / 2
            if (top + bottom) / 2 - (previous[0] + previous[1]) / 2 > factor * height:
                out.append("\n")
            else:
                out.append(" ")
        out.append(text)
        previous = (top, bottom)
    return "".join(out)


class WindowsOcr:
    name = "windows"
    GAMMA = 2.0
    PARAGRAPH_FACTOR = 1.9  # word boxes are about as tall as the text; a line is ~1.4x that apart, a paragraph ~2.7x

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

    def recognize(self, rgb: np.ndarray) -> str:
        prepared = soft_whiteness(rgb, self.GAMMA)
        with self._lock:
            return clean_text(asyncio.run(self._recognize(prepared)))

    async def _recognize(self, rgb: np.ndarray) -> str:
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
                lines.append((line.text, min(r.y for r in rects), max(r.y + r.height for r in rects)))
        return join_lines(lines, self.PARAGRAPH_FACTOR)


class RapidOcr:
    """PP-OCR text recognition on ONNX Runtime, run on text lines that Lumi locates itself.

    The RapidOCR library's text detector is the slow part (about a second and a dozen CPU-seconds
    on a 4K crop), so it is not used: ``locate.find_lines`` finds the lines and only the
    recognizer model reads them (about 50-100 ms, one CPU thread). Each line is read from each of its
    candidate boxes and the reading with the most confident text wins. The model and ONNX Runtime
    are an optional download (``components``); see ``recognizer.LineRecognizer``.
    """

    name = "rapidocr"
    THREADS = 1  # one thread keeps the CPU free for the game; more only saves a few ms
    PARAGRAPH_FACTOR = 1.7  # the boxes are padded; a line is ~1.1x its box apart, a paragraph ~2.2x
    MIN_SCORE = 0.6   # below this the "text" is background noise and is dropped

    def __init__(self, recognizer=None, language: str = DEFAULT_LANGUAGE) -> None:
        if language != DEFAULT_LANGUAGE:
            raise OcrUnavailableError(f"The RapidOCR model reads English only; use the Windows engine for {get_language(language).title}.")
        if recognizer is None:
            from lumi.components import ocr_model_path
            from lumi.ocr.recognizer import LineRecognizer

            model = ocr_model_path()
            if model is None:
                raise OcrUnavailableError("The RapidOCR component is not installed (Engines page, Components).")
            try:
                recognizer = LineRecognizer(model, self.THREADS)
            except ImportError as exc:
                raise OcrUnavailableError("ONNX Runtime is not installed (Engines page, Components).") from exc
        self._recognizer = recognizer
        self._lock = threading.Lock()

    def recognize(self, rgb: np.ndarray) -> str:
        return self.recognize_scored(rgb)[0]

    def recognize_scored(self, rgb: np.ndarray) -> tuple[str, float | None]:
        """``recognize`` plus the confidence of the least certain line kept (None without text)."""
        texts, scores = [], []
        for candidates in find_lines(rgb):
            best_text, best_score, best_value, best_rows = "", 0.0, 0.0, (0, 0)
            for x0, x1, y0, y1 in candidates:
                text, score = self._read_line(np.ascontiguousarray(rgb[y0:y1, x0:x1]))
                value = len(text) * score  # a cut-off line reads confidently but short, noise reads long but doubtful
                if value > best_value:
                    best_text, best_score, best_value, best_rows = text, score, value, (y0, y1)
            if best_text:
                READS.info("line score=%.2f %r", best_score, best_text)
            if best_score >= self.MIN_SCORE and looks_like_text(best_text):
                texts.append((best_text, best_rows[0], best_rows[1]))
                scores.append(best_score)
        return clean_text(join_lines(texts, self.PARAGRAPH_FACTOR)), min(scores, default=None)

    def _read_line(self, line: np.ndarray) -> tuple[str, float]:
        with self._lock:
            return self._recognizer.read(line)


def _rapidocr_installed() -> bool:
    from lumi.components import ocr_model_path

    return ocr_model_path() is not None


def _has(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


class EngineRegistry:
    """Creates each engine on first use and keeps it (models are slow to load)."""

    def __init__(
        self,
        factories: dict[str, Callable[[], OcrEngine]],
        availability: dict[str, Callable[[], bool]] | None = None,
    ) -> None:
        self._factories = factories
        self._availability = availability or {}
        self._engines: dict[tuple[str, str], OcrEngine] = {}
        self._lock = threading.Lock()

    @classmethod
    def default(cls) -> "EngineRegistry":
        return cls(
            {"windows": WindowsOcr, "rapidocr": RapidOcr},
            {
                "windows": lambda: _has("winrt.windows.media.ocr"),
                "rapidocr": _rapidocr_installed,
            },
        )

    def get(self, name: str, language: str = DEFAULT_LANGUAGE) -> OcrEngine:
        """Return the engine for ``language``; raises ``KeyError`` (unknown) or ``OcrUnavailableError``.

        A factory is called without arguments for the default language and with the language code otherwise.
        """
        with self._lock:
            key = (name, language)
            if key not in self._engines:
                factory = self._factories[name]
                self._engines[key] = factory() if language == DEFAULT_LANGUAGE else factory(language)
            return self._engines[key]

    def available(self) -> dict[str, bool]:
        """Whether each engine's packages are installed (does not load anything)."""
        return {name: self._availability.get(name, lambda: True)() for name in self._factories}
