"""The English engine: PP-OCR recognition (``rapidocr_model``)."""

from lumi.languages import DEFAULT_LANGUAGE, get_language
from lumi.ocr.engines.common import OcrUnavailableError
from lumi.ocr.engines.located_lines import LocatedLinesOcr


class RapidOcr(LocatedLinesOcr):
    """PP-OCR text recognition on ONNX Runtime, run on text lines that Lumi locates itself.

    The RapidOCR library's text detector is the slow part (about a second and a dozen CPU-seconds
    on a 4K crop), so it is not used: only the recognizer model reads the lines (about 50-100 ms,
    one CPU thread). The model and ONNX Runtime are an optional download (``components``); see
    ``rapidocr_model.LineRecognizer``.
    """

    name = "rapidocr"
    THREADS = 1  # one thread keeps the CPU free for the game; more only saves a few ms

    def __init__(self, recognizer=None, language: str = DEFAULT_LANGUAGE) -> None:
        if language != DEFAULT_LANGUAGE:
            raise OcrUnavailableError(f"The RapidOCR model reads English only; it cannot read {get_language(language).title}.")
        if recognizer is None:
            from lumi.ocr.engines.model_files import ocr_model_path
            from lumi.ocr.engines.rapidocr_model import LineRecognizer

            model = ocr_model_path()
            if model is None:
                raise OcrUnavailableError("The RapidOCR component is not installed (Engines page, Components).")
            try:
                recognizer = LineRecognizer(model, self.THREADS)
            except ImportError as exc:
                raise OcrUnavailableError("ONNX Runtime is not installed (Engines page, Components).") from exc
        super().__init__(recognizer)


def installed() -> bool:
    from lumi.ocr.engines.model_files import ocr_model_path

    return ocr_model_path() is not None
