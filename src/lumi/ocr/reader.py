"""Read one region of a frame, using several slightly shifted readings for accuracy."""

import numpy as np

from lumi.ocr.consensus import best_reading, similarity
from lumi.ocr.engines import OcrEngine, clean_text

JITTER = ((0, 0), (4, 2), (-4, -2), (8, -3), (-8, 3))  # (dx, dy) pixels; independent-ish reads
AGREE = 0.95  # two readings this alike end the reading early


def _shifted(box: tuple[int, int, int, int], dx: int, dy: int, width: int, height: int):
    left, top, right, bottom = box
    left, right = max(left + dx, 0), min(right + dx, width)
    top, bottom = max(top + dy, 0), min(bottom + dy, height)
    if right <= left or bottom <= top:
        return box
    return left, top, right, bottom


def read_region(
    engine: OcrEngine, frame: np.ndarray, box: tuple[int, int, int, int], readings: int = 3
) -> str:
    """The text in ``box`` of ``frame``: the best of up to ``readings`` readings.

    A blank first reading ends it at once (most polls see no text); two readings that agree
    end it early. Measured: 3 readings raise the worst case a lot for ~75 ms per line.
    """
    height, width = frame.shape[:2]
    results: list[str] = []
    for dx, dy in JITTER[: max(readings, 1)]:
        left, top, right, bottom = _shifted(box, dx, dy, width, height)
        results.append(clean_text(engine.recognize(np.ascontiguousarray(frame[top:bottom, left:right]))))
        if not results[0]:
            return ""
        if len(results) == 2 and similarity(results[0], results[1]) >= AGREE:
            break
    return best_reading(results)
