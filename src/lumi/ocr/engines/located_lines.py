"""The base of the engines whose recognizer reads one line: Lumi finds the lines for it."""

import threading

import numpy as np

from lumi.ocr.base import BaseOcr, OcrLine
from lumi.ocr.image.locate import find_lines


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
