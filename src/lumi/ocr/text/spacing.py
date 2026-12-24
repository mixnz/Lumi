"""Spaces the recognizer loses ("isnowhere"): split around a function word, or taken from another reading."""

import re
from collections.abc import Callable, Container, Iterable

# Short grammar words that get glued to a neighbour. Splitting around any two known words would break
# real words the list lacks ("badlands") and names made of two words ("Stonemask").
FUNCTION_WORDS = frozenset({"and", "in", "is", "of", "the", "to", "was"})
MIN_OTHER = 3  # the other part must be this long, unless it is a function word too
_TOKEN = re.compile(r"(?<![\w'’])[A-Za-z]+(?![\w'’])")


def split_glued(text: str, words: Container[str], protected: Container[str] = ()) -> str:
    """``text`` with each unknown token that is a function word glued to a known word split in two.

    Left alone: known words, ``protected`` words (casefolded) and tokens with more than one equally
    good cut.
    """
    def split(match: re.Match) -> str:
        token = match.group(0)
        low = token.casefold()
        if low in words or low in protected:
            return token
        cuts: dict[int, int] = {}  # position -> number of function words
        for at in range(1, len(low)):
            left, right = low[:at], low[at:]
            functions = (left in FUNCTION_WORDS) + (right in FUNCTION_WORDS)
            if not functions or left not in words or right not in words:
                continue
            if functions == 2 or max(len(part) for part in (left, right) if part not in FUNCTION_WORDS) >= MIN_OTHER:
                cuts[at] = functions
        best = [at for at, functions in cuts.items() if functions == max(cuts.values())]
        return f"{token[:best[0]]} {token[best[0]:]}" if len(best) == 1 else token

    return _TOKEN.sub(split, text)


def _breaks(text: str) -> set[int]:
    """Where the words of ``text`` end, counted in letters and digits."""
    found, count = set(), 0
    for char in text:
        if char.isalnum():
            count += 1
        elif char.isspace() and count:
            found.add(count)
    return found


def _with_break(text: str, position: int) -> str:
    """``text`` with a space before its letter or digit number ``position`` (from 0)."""
    at = [index for index, char in enumerate(text) if char.isalnum()][position]
    return text if text[at - 1].isspace() else f"{text[:at]} {text[at:]}"


def merge_spacing(base: str, others: Iterable[str], quality: Callable[[str], float]) -> str:
    """``base`` with the spaces other readings of the same letters have, where they make more known words."""
    letters = sum(char.isalnum() for char in base)
    missing = set().union(*(_breaks(other) for other in others), set()) - _breaks(base)
    missing = {position for position in missing if position < letters}
    while missing:
        best = max(sorted(missing), key=lambda position: quality(_with_break(base, position)))
        candidate = _with_break(base, best)
        if quality(candidate) <= quality(base):
            break
        base = candidate
        missing.discard(best)
    return base
