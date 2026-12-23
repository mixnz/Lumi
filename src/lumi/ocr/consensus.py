"""Choosing the best of several OCR readings of one line, and skipping repeated lines."""

import re
from collections import deque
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


def best_reading(readings: list[str]) -> str:
    """The reading closest to all the others (the medoid): independent misreads differ from
    each other, correct readings agree. Ties go to the longer text."""
    candidates = [r.strip() for r in readings if r.strip()]
    if len(candidates) <= 2:
        return max(candidates, key=len, default="")

    def score(index: int) -> tuple[float, int]:
        total = sum(similarity(candidates[index], other) for j, other in enumerate(candidates) if j != index)
        return total, len(candidates[index])

    return candidates[max(range(len(candidates)), key=score)]


class Deduper:
    """Accepts a line unless it is (nearly) the same as one of the last ``memory`` accepted."""

    def __init__(self, threshold: float = 0.9, memory: int = 5) -> None:
        if not 0.0 < threshold <= 1.0:
            raise ValueError("threshold must be in (0, 1]")
        self._threshold = threshold
        self._recent: deque[str] = deque(maxlen=memory)

    def accept(self, text: str) -> bool:
        if not _normalize(text):
            return False
        if any(similarity(text, seen) >= self._threshold for seen in self._recent):
            return False
        self._recent.append(text)
        return True

    def clear(self) -> None:
        self._recent.clear()


MIN_REPEAT_WORDS = 3  # "No, no." can be said twice on purpose; a whole sentence twice is a misread


def collapse_repeats(text: str) -> str:
    """``"A b c. A b c."`` -> ``"A b c."``: a text that is one run of words said twice or more in a row.

    Words are compared ignoring case and punctuation, so a second copy read slightly differently still counts.
    """
    words = text.split()
    keys = [re.sub(r"\W+", "", word).casefold() for word in words]
    count = len(words)
    for size in range(MIN_REPEAT_WORDS, count // 2 + 1):
        if count % size == 0 and all(keys[i] == keys[i % size] for i in range(count)):
            return " ".join(words[:size])
    return text

