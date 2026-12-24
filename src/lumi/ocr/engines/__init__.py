"""The OCR engines behind one interface.

``windows``: the OCR built into Windows (fast, no model; needs the language pack of the source language).
``rapidocr``: PaddleOCR recognition on ONNX Runtime for English, on lines Lumi finds itself.
``vietocr``: the same for Vietnamese, with the VietOCR model.
An engine only returns lines; what they share is in ``lumi.ocr.base.BaseOcr``.
"""

from lumi.ocr.base import BaseOcr, OcrLine, OcrReading, clean_text, join_lines
from lumi.ocr.engines.common import OcrEngine, OcrUnavailableError
from lumi.ocr.engines.located_lines import LocatedLinesOcr
from lumi.ocr.engines.rapidocr import RapidOcr
from lumi.ocr.engines.registry import EngineRegistry
from lumi.ocr.engines.vietocr import VietOcr
from lumi.ocr.engines.windows import WindowsOcr

__all__ = [
    "BaseOcr", "EngineRegistry", "LocatedLinesOcr", "OcrEngine", "OcrLine", "OcrReading", "OcrUnavailableError",
    "RapidOcr", "VietOcr", "WindowsOcr", "clean_text", "join_lines",
]
