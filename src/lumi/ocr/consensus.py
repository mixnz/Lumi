"""Choosing the best of several OCR readings of one line, and skipping repeated lines."""

import re
from collections import deque
from collections.abc import Callable
from difflib import SequenceMatcher

_NON_WORD = re.compile(r"[\W_]+")


def _normalize(text: str) -> str:
    return _NON_WORD.sub(" ", text.lower()).strip()


def _compact(text: str) -> str:
    return _normalize(text).replace(" ", "")


def similarity(a: str, b: str) -> float:
    """0..1 likeness of two texts, ignoring case, spaces and punctuation."""
    na, nb = _compact(a), _compact(b)  # the engine often misreads only the spaces
    if not na and not nb:
        return 1.0
    if not na or not nb:
        return 0.0
    return SequenceMatcher(None, na, nb, autojunk=False).ratio()


Quality = Callable[[str], float]  # 0..1, higher is a better reading of the same text
QUALITY_MARGIN = 0.15  # a reading this much worse than the best one is a misread, whatever the others say


def full_quality(text: str) -> float:
    return 1.0


def best_reading(readings: list[str], quality: Quality = full_quality) -> str:
    """The reading closest to all the others (the medoid): independent misreads differ from
    each other, correct readings agree. Readings clearly worse by ``quality`` (garbled words) are left out
    first. Ties go to the longer text."""
    candidates = [r.strip() for r in readings if r.strip()]
    if len(candidates) > 1:
        scores = [quality(c) for c in candidates]
        candidates = [c for c, score in zip(candidates, scores) if score >= max(scores) - QUALITY_MARGIN]
    if len(candidates) <= 2:
        return max(candidates, key=len, default="")

    def score(index: int) -> tuple[float, int]:
        total = sum(similarity(candidates[index], other) for j, other in enumerate(candidates) if j != index)
        return total, len(candidates[index])

    return candidates[max(range(len(candidates)), key=score)]


PART_MIN_CHARS = 12  # a shorter text could be inside any line by chance
PART_COVER = 0.9  # share of the shorter text found inside the longer one
REPEAT_RATIO = 1.6  # a line said twice is about twice as long
REPEAT_LIKE = 0.75  # each half of a doubled line is this alike the line
WORSE_COPY_SIMILARITY = 0.8  # alike enough to be the same line read badly


def _covered(short: str, long: str) -> float:
    """The share of ``short`` that appears in ``long`` (both compact)."""
    if not short:
        return 0.0
    blocks = SequenceMatcher(None, long, short, autojunk=False).get_matching_blocks()
    return sum(block.size for block in blocks) / len(short)


def _repeats(new: str, old: str) -> bool:
    """Is ``new`` (compact) ``old`` said again and again? Both halves must look like it, so a line that
    only grew longer ("Welcome" then "Welcome back, traveler") does not count."""
    middle = len(new) // 2
    return min(
        SequenceMatcher(None, new[:middle], old, autojunk=False).ratio(),
        SequenceMatcher(None, new[middle:], old, autojunk=False).ratio(),
    ) >= REPEAT_LIKE


class Deduper:
    """Accepts a line unless it is (nearly) the same as one of the last ``memory`` accepted."""

    def __init__(self, threshold: float = 0.9, memory: int = 5, quality: Quality = full_quality) -> None:
        if not 0.0 < threshold <= 1.0:
            raise ValueError("threshold must be in (0, 1]")
        self._threshold = threshold
        self._quality = quality
        self._recent: deque[str] = deque(maxlen=memory)

    def accept(self, text: str) -> bool:
        if not _normalize(text) or self.seen(text):
            return False
        self._recent.append(text)
        return True

    def seen(self, text: str) -> bool:
        """Is ``text`` one of the accepted lines again (without accepting it)?"""
        return any(self._is_copy(text, seen) for seen in self._recent)

    def _is_copy(self, text: str, seen: str) -> bool:
        """The same line again: alike, a cut-off part of it, the line said twice, or a worse reading of it."""
        likeness = similarity(text, seen)
        if likeness >= self._threshold:
            return True
        new, old = _compact(text), _compact(seen)
        if len(new) >= PART_MIN_CHARS and _covered(new, old) >= PART_COVER:
            return True  # a part of a line that was already accepted (a cut-off reading)
        if len(new) >= REPEAT_RATIO * len(old) and _repeats(new, old):
            return True  # the accepted line, twice or more in a row
        return likeness >= WORSE_COPY_SIMILARITY and self._quality(text) < self._quality(seen) - QUALITY_MARGIN

    def clear(self) -> None:
        self._recent.clear()


MIN_REPEAT_WORDS = 3  # "No, no." can be said twice on purpose; a whole sentence twice is a misread


def collapse_repeats(text: str, quality: Quality = full_quality) -> str:
    """``"A b c. A b c."`` -> ``"A b c."``: a text that is one run of words said twice or more in a row.

    Words are compared ignoring case and punctuation, so a second copy read slightly differently still counts.
    A copy that is a bad reading of the other ("A war from whidtnalordaose A war from which no lord arose") is
    dropped too, keeping the better one.
    """
    words = text.split()
    keys = [re.sub(r"\W+", "", word).casefold() for word in words]
    count = len(words)
    for size in range(MIN_REPEAT_WORDS, count // 2 + 1):
        if count % size == 0 and all(keys[i] == keys[i % size] for i in range(count)):
            return " ".join(words[:size])
    return "\n".join(_collapse_copies(row, quality) for row in text.split("\n"))


COPY_LIKE = 0.75  # copies this alike, one of them clearly worse read
COPY_SAME = 0.95  # copies this alike are the same text even when both read well


def _collapse_copies(row: str, quality: Quality) -> str:
    """One line of text that starts with its own opening words again further on: the copies in between are
    one sentence read two or three times. Keeps the best copy; leaves alone anything that may be said twice on purpose."""
    words = row.split()
    keys = [re.sub(r"\W+", "", word).casefold() for word in words]
    opening = keys[:MIN_REPEAT_WORDS]
    if len(words) < 2 * MIN_REPEAT_WORDS:
        return row
    starts = [0] + [i for i in range(MIN_REPEAT_WORDS, len(words) - MIN_REPEAT_WORDS + 1) if keys[i : i + MIN_REPEAT_WORDS] == opening]
    if len(starts) < 2:
        return row
    copies = [" ".join(words[a:b]) for a, b in zip(starts, starts[1:] + [len(words)])]
    if any(len(copy.split()) < MIN_REPEAT_WORDS for copy in copies):
        return row
    likeness = min(similarity(copies[0], other) for other in copies[1:])
    scores = [quality(copy) for copy in copies]
    clearly_worse = max(scores) - min(scores) >= QUALITY_MARGIN
    if likeness >= COPY_SAME or (likeness >= COPY_LIKE and clearly_worse):
        return max(copies, key=lambda copy: (round(quality(copy), 2), len(copy)))
    return row
