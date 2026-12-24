"""What all OCR engines share. An engine turns pixels into lines; the rest happens here.

To add an engine, subclass ``BaseOcr``, set ``name`` and implement ``read_lines``. Everything built on
the text (noise filter, paragraphs, cleaning, holding doubtful readings, dedupe) then applies to it.
"""

import re
from dataclasses import dataclass

import numpy as np

from lumi.ocr.text.plausible import looks_like_text
from lumi.ocr.readings.read_log import READS


@dataclass(frozen=True)
class OcrLine:
    text: str
    top: float
    bottom: float
    confidence: float | None = None  # 0..1; None when the engine gives none


@dataclass(frozen=True)
class OcrReading:
    text: str
    confidence: float | None  # of the least certain line; None when the engine gives none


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


class BaseOcr:
    name: str
    readings = 1              # readings of one picture, shifted a few pixels, to pick the best from
    min_confidence = 0.0      # a line scored below this is background noise (lines without a score are kept)
    paragraph_factor = 1.8    # see ``join_lines``; depends on how tall the engine's line boxes are

    def read_lines(self, rgb: np.ndarray) -> list[OcrLine]:
        """The text lines found in an ``(H, W, 3)`` uint8 RGB crop, top to bottom."""
        raise NotImplementedError

    def read(self, rgb: np.ndarray) -> OcrReading:
        kept = []
        for line in self.read_lines(rgb):
            score = line.confidence
            READS.info("line score=%s %r", "-" if score is None else f"{score:.2f}", line.text)
            if (score is None or score >= self.min_confidence) and looks_like_text(line.text):
                kept.append(line)
        text = clean_text(join_lines([(line.text, line.top, line.bottom) for line in kept], self.paragraph_factor))
        scores = [line.confidence for line in kept if line.confidence is not None]
        return OcrReading(text, min(scores, default=None))

    def recognize(self, rgb: np.ndarray) -> str:
        return self.read(rgb).text
