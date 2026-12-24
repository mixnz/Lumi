"""Holds back a doubtful reading until a sure one replaces it, or it proves to be the line.

Text that is still appearing reads as a garbled line first and as the right one a moment later;
once a line is spoken it cannot be taken back, so only a sure reading goes out at once. The
engine's confidence alone cannot tell them apart (a wrong word can score higher than the right
line), so a reading is sure only when every word of it is known. An engine without a confidence
has to read the same letters twice instead.
"""

import re
from collections.abc import Callable

from lumi.ocr.consensus import similarity
from lumi.ocr.spacing import merge_spacing

SURE_QUALITY = 0.999    # every word known (a share of letters, so compared just below 1)
SURE_CONFIDENCE = 0.9   # and the engine not doubting it
KEEP_CONFIDENCE = 0.95  # a doubtful line that left the screen is spoken only if read this confidently
SEEN_TWICE = 2          # without a confidence, the same letters read this often are trusted
SAME_LINE = 0.6         # held and new reading this alike are two readings of one line
SETTLED_S = 1.0         # readings unchanged this long: the line will not get any better
GIVE_UP_S = 6.0         # readings that keep changing longer than this are noise or unreadable
GONE_S = 0.6            # empty this long means the text left the screen (less may be a flicker)


class _Reading:
    """The readings with the same letters; they differ in spaces and punctuation only."""

    def __init__(self) -> None:
        self.texts: dict[str, tuple[float, int]] = {}  # text -> quality, times read
        self.confidence: float | None = None

    def add(self, text: str, confidence: float | None, quality: float) -> None:
        _, times = self.texts.pop(text, (quality, 0))
        self.texts[text] = (quality, times + 1)  # the latest text goes last
        if confidence is not None:
            self.confidence = max(confidence, self.confidence or 0.0)

    @property
    def times(self) -> int:
        return sum(times for _, times in self.texts.values())

    @property
    def rank(self) -> tuple[int, float]:
        """Times read, then the most known words."""
        return self.times, max(quality for quality, _ in self.texts.values())

    def trusted(self, confidence_needed: float) -> bool:
        """Confident enough, or, without a confidence, read often enough."""
        return self.times >= SEEN_TWICE if self.confidence is None else self.confidence >= confidence_needed

    def text(self, quality: Callable[[str], float] | None) -> str:
        """The best spaced text, completed with the spaces the others have."""
        best = max(reversed(self.texts), key=self.texts.__getitem__)
        return best if quality is None else merge_spacing(best, self.texts, quality)


class LineHold:
    def __init__(self, quality: Callable[[str], float] | None = None) -> None:
        self._quality = quality  # to judge a text put together from several readings
        self.confidences: dict[str, float | None] = {}  # of the lines released so far
        self.clear()

    def clear(self) -> None:
        self._readings: dict[str, _Reading] = {}  # by letters (case, spaces and punctuation aside)
        self._since = 0.0  # when the line was first held
        self._latest, self._latest_since = "", 0.0
        self._blank_since: float | None = None

    @property
    def pending(self) -> bool:
        return bool(self._readings)

    def offer(self, text: str, confidence: float | None, quality: float, now: float) -> list[str]:
        """Take a new reading; returns the lines to submit now (often none)."""
        self._blank_since = None
        released = []
        if self._readings and similarity(text, self._best().text(None)) < SAME_LINE:
            released = self.flush(confident_only=True)  # another line: the held one had its chance
        if confidence is not None and confidence >= SURE_CONFIDENCE and quality >= SURE_QUALITY:
            self.clear()
            self.confidences[text] = confidence
            return [*released, text]
        if not self._readings:
            self._since = now
        key = re.sub(r"[\W_]+", "", text).casefold()
        reading = self._readings.pop(key, None) or _Reading()
        reading.add(text, confidence, quality)
        self._readings[key] = reading  # the latest letters go last
        if reading is self._best() and reading.trusted(SURE_CONFIDENCE):
            merged = reading.text(self._quality)
            if (quality if self._quality is None else self._quality(merged)) >= SURE_QUALITY:
                self.confidences[merged] = reading.confidence
                self.clear()
                return [*released, merged]
        if key != self._latest:
            self._latest, self._latest_since = key, now
        if now - self._latest_since >= SETTLED_S - 1e-6:
            return [*released, *self.flush()]
        if now - self._since >= GIVE_UP_S:
            return [*released, *self.flush(confident_only=True)]
        return released

    def blank(self, now: float) -> list[str]:
        """The region read as empty; returns the held line if it is gone and was confidently read."""
        if not self._readings:
            return []
        if self._blank_since is None:
            self._blank_since = now
        return self.flush(confident_only=True) if now - self._blank_since >= GONE_S else []

    def flush(self, confident_only: bool = False) -> list[str]:
        """Stop holding; returns the best reading (only a trusted one if ``confident_only``)."""
        if not self._readings:
            return []
        best = self._best()
        text = best.text(self._quality)
        self.clear()
        if confident_only and not best.trusted(KEEP_CONFIDENCE):
            return []
        self.confidences[text] = best.confidence
        return [text]

    def _best(self) -> _Reading:
        """The letters read most often, then with the most known words, then the latest."""
        return max(reversed(self._readings.values()), key=lambda reading: reading.rank)
