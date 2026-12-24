"""One line put together word by word from several readings of it.

A recognizer that reads a line over a moving background gets a different word wrong each time. The
reading that was read best gives the words and their order; every reading then votes on each of them,
weighted by its confidence, so a wrong mark or letter is outvoted. Words are never added or removed.
Punctuation is not voted on: the reader tends to lose it, so a mark any reading saw after a word stays.
"""

import re
import unicodedata
from difflib import SequenceMatcher

ALIKE = 0.5  # a differing word this alike (marks aside) is another reading of the same word
_SPACE = re.compile(r"(\s+)")
_TRAILING = re.compile(r"[^\w\s]*$")


def _key(word: str) -> str:
    """``word`` without case, marks and punctuation: readings of one word mostly share it."""
    plain = unicodedata.normalize("NFD", word.casefold().replace("đ", "d"))
    return "".join(c for c in plain if c.isalnum())


def vote_words(readings: list[tuple[str, float]]) -> str:
    """The text of the best-supported reading, each word replaced by the one most readings have there."""
    support: dict[str, float] = {}
    for text, confidence in readings:
        support[text] = support.get(text, 0.0) + confidence
    base = max(support, key=support.__getitem__)
    pieces = _SPACE.split(base)  # words at even places, the spacing between them at odd ones
    words = pieces[::2]
    keys = [_key(word) for word in words]
    votes: list[dict[str, float]] = [{} for _ in words]
    for text, confidence in readings:
        others = text.split()
        matcher = SequenceMatcher(None, keys, [_key(word) for word in others], autojunk=False)
        for tag, start, end, other_start, other_end in matcher.get_opcodes():
            if tag not in ("equal", "replace") or end - start != other_end - other_start:
                continue
            for place, word in zip(range(start, end), others[other_start:other_end]):
                if tag == "equal" or SequenceMatcher(None, keys[place], _key(word)).ratio() >= ALIKE:
                    votes[place][word] = votes[place].get(word, 0.0) + confidence
    for place, ballot in enumerate(votes):
        pieces[2 * place] = _winner(words[place], ballot)
    return "".join(pieces)


def _winner(word: str, ballot: dict[str, float]) -> str:
    """The word with the most support (``word`` on a tie), with the longest punctuation seen after it."""
    totals: dict[str, float] = {}
    marks: dict[str, str] = {}
    for form, weight in [(word, 0.0), *ballot.items()]:
        mark = _TRAILING.search(form).group(0)
        stem = form[: len(form) - len(mark)]
        totals[stem] = totals.get(stem, 0.0) + weight
        marks[stem] = max(marks.get(stem, ""), mark, key=len)
    own = word[: len(word) - len(_TRAILING.search(word).group(0))]
    best = max(totals, key=lambda stem: (totals[stem], stem == own))
    return best + marks[best]
