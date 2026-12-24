"""Re-chooses the doubtful syllables of a Vietnamese line by what usually stands next to what.

The recognizer's mistakes are mostly marks ("lia" for "lìa"), and it is unsure of them. A syllable it
read with a low probability may be swapped for another with the same letters; the whole clause is chosen
at once, so confident syllables anchor the doubtful ones. Names and English words are left alone.
The counts are built on the user's machine from film subtitles (``build_table``).
"""

import gzip
import math
import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import numpy as np

from lumi.ocr.text.vocabulary import english_words

TABLE_FILE = "syllables.npz"
START = "<s>"            # stands before the first syllable of a clause
DOUBTFUL = 0.9           # under this a syllable's weakest character lets it be swapped (the model peaks near 0.94)
CONTEXT_WEIGHT = 0.6     # of the neighbours against what was read
ALTERNATIVE = 0.15       # a form the recognizer did not read gets this share of its doubt
MAX_FORMS = 14           # per spelling without marks, the commonest
MIN_ENGLISH = 4          # shorter "English" words are mostly Vietnamese syllables without marks
_PARTS = re.compile(r"^([^\w]*)(.*?)([^\w]*)$", re.DOTALL)


def _plain(word: str) -> str:
    decomposed = unicodedata.normalize("NFD", word.replace("đ", "d"))
    return "".join(c for c in decomposed if c.isalnum())


class SyllableTable:
    """How often each syllable and each adjacent pair occurs, kept in arrays to stay small in memory."""

    def __init__(self, words: list[str], counts: np.ndarray, pairs: np.ndarray, pair_counts: np.ndarray) -> None:
        self._words = words
        self._counts = counts
        self._pairs = pairs  # first index * len(words) + second index, sorted
        self._pair_counts = pair_counts
        self._index = {word: index for index, word in enumerate(words)}
        self._total = int(counts.sum()) or 1
        self._forms: dict[str, list[str]] = {}
        for index in np.argsort(-counts.astype(np.int64), kind="stable"):
            word = words[index]
            if word != START:
                forms = self._forms.setdefault(_plain(word), [])
                if len(forms) < MAX_FORMS:
                    forms.append(word)

    @classmethod
    def from_counts(cls, unigrams: dict[str, int], bigrams: dict[tuple[str, str], int]) -> "SyllableTable":
        words = list(unigrams)
        index = {word: position for position, word in enumerate(words)}
        known = [(index[a] * len(words) + index[b], n) for (a, b), n in bigrams.items() if a in index and b in index]
        known.sort()
        return cls(
            words,
            np.array([unigrams[word] for word in words], np.uint32),
            np.array([key for key, _ in known], np.int64),
            np.array([n for _, n in known], np.uint32),
        )

    def save(self, path: Path) -> None:
        text = np.frombuffer("\n".join(self._words).encode("utf-8"), np.uint8)
        np.savez_compressed(path, words=text, counts=self._counts, pairs=self._pairs, pair_counts=self._pair_counts)

    @classmethod
    def load(cls, path: Path) -> "SyllableTable":
        with np.load(path, allow_pickle=False) as data:
            words = data["words"].tobytes().decode("utf-8").split("\n")
            return cls(words, data["counts"], data["pairs"], data["pair_counts"])

    def forms(self, word: str) -> list[str]:
        """The commonest syllables spelled like ``word`` apart from the marks."""
        return self._forms.get(_plain(word), [])

    def log_pair(self, before: str, word: str) -> float:
        first, second = self._index.get(before), self._index.get(word)
        alone = 0.0 if second is None else self._counts[second] / self._total
        together = 0.0
        if first is not None and second is not None:
            key = first * len(self._words) + second
            place = int(np.searchsorted(self._pairs, key))
            if place < len(self._pairs) and self._pairs[place] == key:
                together = self._pair_counts[place] / max(int(self._counts[first]), 1)
        return math.log(0.8 * together + 0.2 * alone + 1e-12)


def _shaped(form: str, like: str) -> str:
    """``form`` with the capitals of ``like``."""
    if len(like) > 1 and like.isupper():
        return form.upper()
    return form[:1].upper() + form[1:] if like[:1].isupper() else form


def _options(table: SyllableTable, word: str, confidence: float, name: bool) -> list[tuple[str, float, str]]:
    """``(syllable, log of how well it matches what was read, text to write)`` for one word."""
    head, core, tail = _PARTS.match(word).groups()
    low = core.casefold()
    options = [(low, math.log(max(confidence, 0.02)), word)]
    english = len(low) >= MIN_ENGLISH and low in english_words()
    if core and confidence < DOUBTFUL and not name and not english:
        chance = math.log(max((1.0 - confidence) * ALTERNATIVE, 0.001))
        options += [(form, chance, head + _shaped(form, core) + tail) for form in table.forms(low) if form != low]
    return options


def _choose(table: SyllableTable, clause: list[list[tuple[str, float, str]]]) -> list[str]:
    """The best path through the options of a clause (Viterbi)."""
    best: dict[str, tuple[float, list[str]]] = {START: (0.0, [])}
    for options in clause:
        following = {}
        for syllable, match, shown in options:
            score, path = max(
                ((score + CONTEXT_WEIGHT * table.log_pair(before, syllable), path) for before, (score, path) in best.items()),
                key=lambda item: item[0])
            following[syllable] = (score + match, [*path, shown])
        best = following
    return max(best.values(), key=lambda item: item[0])[1]


def correct_words(words: list[tuple[str, float]], table: SyllableTable) -> str:
    """The line made of ``(word, confidence)``, doubtful syllables re-chosen clause by clause."""
    out: list[str] = []
    clause: list[list[tuple[str, float, str]]] = []
    previous = ""

    def close() -> None:
        if clause:
            out.extend(_choose(table, clause))
            clause.clear()

    for word, confidence in words:
        word = unicodedata.normalize("NFC", word)
        head, core, tail = _PARTS.match(word).groups()
        name = core[:1].isupper() and previous != "" and not previous.endswith((".", "?", "!"))
        if head:
            close()
        clause.append(_options(table, word, confidence, name))
        if tail:
            close()
        previous = word
    close()
    return " ".join(out)


MIN_SYLLABLE = 20  # rarer than this is mostly foreign words and typos
MIN_PAIR = 3
BREAK = re.compile(r"[.,!?;:\"()\[\]…\-–]+")  # pairs are not counted across these
SYLLABLE = re.compile(r"[^\W\d_]+")
NOTE = """syllables.npz: syllable and syllable-pair counts from OpenSubtitles, http://www.opensubtitles.org,
as packaged by OPUS (P. Lison and J. Tiedemann, OpenSubtitles2016, LREC 2016). Built for use on this
machine; do not publish it.
"""


def _count(corpus: Path, progress: Callable[[float], None]) -> tuple[dict[str, int], dict[tuple[str, str], int]]:
    unigrams: Counter = Counter()
    bigrams: Counter = Counter()
    size = max(corpus.stat().st_size, 1)
    with corpus.open("rb") as raw, gzip.open(raw, "rt", encoding="utf-8", errors="replace") as lines:
        for number, line in enumerate(lines):
            if number % 100_000 == 0:
                progress(raw.tell() / size)
            for clause in BREAK.split(unicodedata.normalize("NFC", line).casefold()):
                words = SYLLABLE.findall(clause)
                if words:
                    words = [START, *words]
                    unigrams.update(words)
                    bigrams.update(zip(words, words[1:]))
    kept = {word: n for word, n in unigrams.items() if n >= MIN_SYLLABLE}
    pairs = {pair: n for pair, n in bigrams.items() if n >= MIN_PAIR and pair[0] in kept and pair[1] in kept}
    return kept, pairs


def build_table(corpus: Path, folder: Path, progress: Callable[[float], None] = lambda done: None) -> None:
    """Count ``corpus`` (gzipped text, a sentence per line) into ``folder``'s table; ``progress`` gets 0..1."""
    unigrams, bigrams = _count(corpus, progress)
    SyllableTable.from_counts(unigrams, bigrams).save(folder / TABLE_FILE)
    (folder / "syllables.LICENSE.txt").write_text(NOTE, encoding="utf-8", newline="\n")
