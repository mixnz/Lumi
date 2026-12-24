"""OCR engines behind one interface.

``windows``: the OCR built into Windows (fast, no model; needs the language pack of the source language).
``rapidocr``: PaddleOCR recognition on ONNX Runtime (CPU, ~50 ms per line, portable); it reads
the lines found by ``locate.find_lines``.
``vietocr``: the same for Vietnamese, with the VietOCR model (``vietocr.py``).
The Windows engine applies ``preprocess.soft_whiteness``.
An engine only returns lines; what they share is in ``base.BaseOcr``.
"""

import asyncio
import importlib.util
import threading
from collections.abc import Callable
from typing import Protocol

import numpy as np

from lumi.languages import DEFAULT_LANGUAGE, get_language
from lumi.ocr.base import BaseOcr, OcrLine, OcrReading, clean_text, join_lines  # noqa: F401  (re-exported)
from lumi.ocr.locate import find_lines
from lumi.ocr.preprocess import soft_whiteness
from lumi.ocr.syllables import TABLE_FILE, SyllableTable, correct_words


class OcrUnavailableError(RuntimeError):
    """The engine cannot run here (package or language pack missing)."""


class OcrEngine(Protocol):
    name: str

    def recognize(self, rgb: np.ndarray) -> str:
        """Return the text found in an ``(H, W, 3)`` uint8 RGB crop ("" if none)."""
        ...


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


class LocatedLinesOcr(BaseOcr):
    """For a recognizer that reads one line of text: Lumi finds the lines and hands them over.

    ``recognizer.read(crop)`` returns ``(text, confidence)``. ``locate.find_lines`` gives several
    candidate boxes per line, and the reading with the most confident text wins.
    """

    min_confidence = 0.6    # below this the "text" is background noise
    paragraph_factor = 1.7  # the boxes are padded; a line is ~1.1x its box apart, a paragraph ~2.2x

    def __init__(self, recognizer) -> None:
        self._recognizer = recognizer
        self._lock = threading.Lock()

    def read_lines(self, rgb: np.ndarray) -> list[OcrLine]:
        lines = []
        for candidates in find_lines(rgb):
            best_text, best_score, best_value, best_rows = "", 0.0, 0.0, (0, 0)
            for x0, x1, y0, y1 in candidates:
                text, score = self._read_line(np.ascontiguousarray(rgb[y0:y1, x0:x1]), (x0 > 0, x1 < rgb.shape[1]))
                value = len(text) * score  # a cut-off line reads confidently but short, noise reads long but doubtful
                if value > best_value:
                    best_text, best_score, best_value, best_rows = text, score, value, (y0, y1)
            if best_text:
                lines.append(OcrLine(best_text, best_rows[0], best_rows[1], best_score))
        return lines

    def _read_line(self, line: np.ndarray, margins: tuple[bool, bool] = (True, True)) -> tuple[str, float]:
        """``margins``: whether the box has its margin left and right (it has none against the region's edge)."""
        with self._lock:
            return self._recognizer.read(line)


class RapidOcr(LocatedLinesOcr):
    """PP-OCR text recognition on ONNX Runtime, run on text lines that Lumi locates itself.

    The RapidOCR library's text detector is the slow part (about a second and a dozen CPU-seconds
    on a 4K crop), so it is not used: only the recognizer model reads the lines (about 50-100 ms,
    one CPU thread). The model and ONNX Runtime are an optional download (``components``); see
    ``recognizer.LineRecognizer``.
    """

    name = "rapidocr"
    THREADS = 1  # one thread keeps the CPU free for the game; more only saves a few ms

    def __init__(self, recognizer=None, language: str = DEFAULT_LANGUAGE) -> None:
        if language != DEFAULT_LANGUAGE:
            raise OcrUnavailableError(f"The RapidOCR model reads English only; it cannot read {get_language(language).title}.")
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
        super().__init__(recognizer)


class VietOcr(LocatedLinesOcr):
    """VietOCR text recognition on ONNX Runtime for Vietnamese, on lines that Lumi locates itself."""

    name = "vietocr"
    # Right lines score about 0.8, far under the hold's "sure" mark; noise stays under 0.4 (``ocr/hold.py``).
    keep_confidence = 0.6
    THREADS = 1  # as for RapidOCR: the CPU belongs to the game
    STRAY = 0.3         # an end word read this doubtfully may come from the box's margin, not the text
    MARGIN = 0.7        # of the box height: what is cut off that end to check; the margin is wider

    def __init__(self, recognizer=None, language: str = DEFAULT_LANGUAGE, table=None) -> None:
        if language != "vi":
            raise OcrUnavailableError("The VietOCR model reads Vietnamese only.")
        if recognizer is None:
            from lumi.components import ocr_vi_model_dir
            from lumi.ocr.vietocr import VietLineRecognizer

            folder = ocr_vi_model_dir()
            if folder is None:
                raise OcrUnavailableError("The Vietnamese OCR model was not found (put encoder.onnx and decoder.onnx in models/vietocr beside Lumi).")
            try:
                recognizer = VietLineRecognizer.load(folder, self.THREADS)
            except ImportError as exc:
                raise OcrUnavailableError("ONNX Runtime is not installed (Engines page, Components).") from exc
            if table is None and (folder / TABLE_FILE).is_file():
                table = SyllableTable.load(folder / TABLE_FILE)  # optional: without it, marks are not corrected
        super().__init__(recognizer)
        self._table = table

    def _read_line(self, line: np.ndarray, margins: tuple[bool, bool] = (True, True)) -> tuple[str, float]:
        # On a busy background the model loops into a very long junk text with a low score, which
        # would win the choice by length over the line read well. A doubtful candidate never competes.
        with self._lock:
            words, score = self._recognizer.read_words(line)
            if score < self.min_confidence:
                return "", 0.0
            words, score = self._without_stray_ends(line, words, score, margins)
        if self._table is None:
            return " ".join(word for word, _ in words), score
        return correct_words(words, self._table), score

    def _without_stray_ends(self, line: np.ndarray, words: list, score: float, margins) -> tuple[list, float]:
        """Drop a doubtful first or last word that is gone once that end's margin is cut off."""
        cut = int(line.shape[0] * self.MARGIN)
        for margin, end, inner, part in ((margins[0], 0, 1, np.s_[:, cut:]), (margins[1], -1, -2, np.s_[:, :-cut])):
            if not margin or len(words) < 2 or words[end][1] >= self.STRAY or line.shape[1] <= 2 * cut:
                continue
            again, again_score = self._recognizer.read_words(np.ascontiguousarray(line[part]))
            if again and again_score >= self.min_confidence and again[end][0] == words[inner][0]:
                words, score, line = again, again_score, line[part]
        return words, score


def _vietocr_installed() -> bool:
    from lumi.components import ocr_vi_model_dir

    return ocr_vi_model_dir() is not None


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
            {  # the registry passes the language positionally; these two take a recognizer first
                "windows": WindowsOcr,
                "rapidocr": lambda language=DEFAULT_LANGUAGE: RapidOcr(language=language),
                "vietocr": lambda language=DEFAULT_LANGUAGE: VietOcr(language=language),
            },
            {
                "windows": lambda: _has("winrt.windows.media.ocr"),
                "rapidocr": _rapidocr_installed,
                "vietocr": _vietocr_installed,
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
