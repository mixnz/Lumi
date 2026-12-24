"""Read one region of a frame, using several slightly shifted readings for accuracy."""

import numpy as np

from lumi.ocr.readings.consensus import Quality, best_reading, collapse_repeats, full_quality, similarity
from lumi.ocr.base import clean_text
from lumi.ocr.engines import OcrEngine

JITTER = ((0, 0), (4, 2), (-4, -2), (8, -3), (-8, 3))  # (dx, dy) pixels; independent-ish reads
AGREE = 0.95  # two readings this alike end the reading early
_REACH_X = max(abs(dx) for dx, _ in JITTER)
_REACH_Y = max(abs(dy) for _, dy in JITTER)


def reading_area(box: tuple[int, int, int, int], width: int, height: int) -> tuple[int, int, int, int]:
    """The part of a ``width`` x ``height`` frame that reading ``box`` can look at: the box and its shifts."""
    left, top, right, bottom = box
    return max(left - _REACH_X, 0), max(top - _REACH_Y, 0), min(right + _REACH_X, width), min(bottom + _REACH_Y, height)


def _shifted(box: tuple[int, int, int, int], dx: int, dy: int, width: int, height: int):
    left, top, right, bottom = box
    left, right = max(left + dx, 0), min(right + dx, width)
    top, bottom = max(top + dy, 0), min(bottom + dy, height)
    if right <= left or bottom <= top:
        return box
    return left, top, right, bottom


def read_region(
    engine: OcrEngine, frame: np.ndarray, box: tuple[int, int, int, int], readings: int = 3, quality: Quality = full_quality
) -> str:
    """The text in ``box`` of ``frame``: the best of up to ``readings`` readings.

    A blank first reading ends it at once (most polls see no text); two readings that agree
    end it early. A reading with its text twice (a shadow or outline read as a second line) is cut down to one
    copy first, so the readings can agree. Measured: 3 readings raise the worst case a lot for ~75 ms per line.
    """
    height, width = frame.shape[:2]
    results: list[str] = []
    for dx, dy in JITTER[: max(readings, 1)]:
        left, top, right, bottom = _shifted(box, dx, dy, width, height)
        results.append(collapse_repeats(clean_text(engine.recognize(np.ascontiguousarray(frame[top:bottom, left:right]))), quality))
        if not results[0]:
            return ""
        if len(results) == 2 and similarity(results[0], results[1]) >= AGREE:
            break
    return best_reading(results, quality)
