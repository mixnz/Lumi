"""The Vietnamese engine: VietOCR recognition (``vietocr_model``), marks corrected by ``text.syllables``."""

import numpy as np

from lumi.languages import DEFAULT_LANGUAGE
from lumi.ocr.engines.common import OcrUnavailableError
from lumi.ocr.engines.located_lines import LocatedLinesOcr
from lumi.ocr.text.syllables import TABLE_FILE, SyllableTable, correct_words


class VietOcr(LocatedLinesOcr):
    """VietOCR text recognition on ONNX Runtime for Vietnamese, on lines that Lumi locates itself."""

    name = "vietocr"
    # Right lines score about 0.8, far under the hold's "sure" mark; noise stays under 0.4 (``readings/hold.py``).
    keep_confidence = 0.6
    THREADS = 1  # as for RapidOCR: the CPU belongs to the game
    STRAY = 0.3         # an end word read this doubtfully may come from the box's margin, not the text
    MARGIN = 0.7        # of the box height: what is cut off that end to check; the margin is wider

    def __init__(self, recognizer=None, language: str = DEFAULT_LANGUAGE, table=None) -> None:
        if language != "vi":
            raise OcrUnavailableError("The VietOCR model reads Vietnamese only.")
        if recognizer is None:
            from lumi.ocr.engines.model_files import ocr_vi_model_dir
            from lumi.ocr.engines.vietocr_model import VietLineRecognizer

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


def installed() -> bool:
    from lumi.ocr.engines.model_files import ocr_vi_model_dir

    return ocr_vi_model_dir() is not None
