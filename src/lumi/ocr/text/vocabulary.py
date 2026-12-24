"""Tells real text from texture noise: grass, rocks and edges make an OCR engine invent letters
("MIXXADNX", "AMN", "WA"), but a subtitle always holds at least one real word.

The word list (``words_en.txt``, about 43,000 common English words from the SCOWL database, see its
header for the licence) is only used to recognise words; the text itself is never changed.
"""

import re
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

_TOKEN = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
MIN_SOLO_LETTERS = 3  # one known word this long is enough ("Now", "Arise")
INTERJECTIONS = frozenset({"no", "ok", "oh", "ah", "hi", "go", "so", "yo", "eh", "hey"})  # one short word can be a whole line


@lru_cache(maxsize=1)
def english_words() -> frozenset[str]:
    path = Path(__file__).with_name("words_en.txt")
    lines = path.read_text(encoding="utf-8").splitlines()
    return frozenset(line for line in lines if line and not line.startswith("#"))


def _tokens(text: str) -> list[str]:
    return [t.replace("’", "'").casefold() for t in _TOKEN.findall(text)]


def known_letter_share(text: str, words: frozenset[str], extra: Iterable[str] = ()) -> float:
    """0..1: the share of the letters of ``text`` that belong to known words (or to ``extra``).

    Weighted by letters, so one long invented "word" outweighs the short real ones around it.
    Only meant for comparing two readings of the same text: a proper name counts against both alike.
    """
    own = {w for term in extra for w in _tokens(term)}
    total = known = 0
    for token in _tokens(text):
        total += len(token)
        if token in words or token in own:
            known += len(token)
    return known / total if total else 0.0


def has_real_word(text: str, words: frozenset[str], extra: Iterable[str] = ()) -> bool:
    """True when ``text`` holds a word of ``words`` (or of ``extra``: the profile's own terms).

    One known word of 3 letters or more is enough; shorter ones count only when most of the line
    is known, or when the whole line is a single interjection. Words of ``extra`` always count.
    """
    tokens = _tokens(text)
    if not tokens:
        return False
    own = {w for term in extra for w in _tokens(term)}
    if any(t in own for t in tokens):
        return True
    known = [t for t in tokens if t in words]
    if any(len(t) >= MIN_SOLO_LETTERS for t in known):
        return True
    if len(tokens) == 1:
        return tokens[0] in INTERJECTIONS
    return len(known) >= 2 and len(known) * 2 >= len(tokens)
