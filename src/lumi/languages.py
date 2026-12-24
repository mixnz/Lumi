"""Source languages: what Lumi reads from the screen, and how raw OCR text is tidied first.

``translate=False`` means the text is already in the target language: it is shown and spoken
as read, with no translation step.
"""

import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from lumi.ocr.text.lookalikes import fix_lookalikes
from lumi.ocr.text.spacing import split_glued

DEFAULT_LANGUAGE = "en"
_WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*", re.UNICODE)
_LONE_BAR = re.compile(r"(?<![\w|])\|(?![\w|])")
_LONE_L = re.compile(r"(?<![\w'’])l(?![\w'’])")
_DIGIT_IN_WORD = re.compile(r"(?<=[a-z])([01])(?=[a-z])")


def _plain(char: str) -> str:
    """``char`` without its accent mark ("é" -> "e"); other characters are unchanged."""
    if not char.isalpha() or not unicodedata.name(char, "").startswith("LATIN"):
        return char
    base = unicodedata.normalize("NFD", char)[0]
    return base if base.isascii() else char


def _protected(terms: Iterable[str]) -> set[str]:
    words: set[str] = set()
    for term in terms:
        words.update(w.casefold() for w in _WORD.findall(term))
    return words


def clean_english(text: str, keep: Iterable[str] = ()) -> str:
    """Fix the mistakes OCR makes on English text, only where the fix is near certain.

    Characters that only look like English letters are replaced first (``ocr/text/lookalikes.py``).
    English has no accented letters, so an accent on a Latin letter ("Thé") is a misread; a lone
    "|" or "l" is a capital "I"; a 0 or 1 between lowercase letters is an "o" or an "l"; a function
    word glued to another word ("ofthe") is split off (``ocr/text/spacing.py``).
    Words of ``keep`` (never-translate terms, glossary words) are left exactly as read.
    """
    keep = tuple(keep)  # read twice
    protected = _protected(keep)

    def fix_word(match: re.Match) -> str:
        word = match.group(0)
        if word.casefold() in protected:
            return word
        word = "".join(_plain(c) for c in word)
        return _DIGIT_IN_WORD.sub(lambda m: "o" if m.group(1) == "0" else "l", word)

    text = _WORD.sub(fix_word, fix_lookalikes(text, keep))
    text = _LONE_BAR.sub("I", text)
    from lumi.ocr.text.vocabulary import english_words

    return split_glued(_LONE_L.sub("I", text), english_words(), protected)


def clean_vietnamese(text: str, keep: Iterable[str] = ()) -> str:
    """Split the English words the reader glued together ("Bookof"); Vietnamese is left as read.

    Only tokens of plain Latin letters are looked at, so a word with a Vietnamese mark is never touched.
    """
    from lumi.ocr.text.vocabulary import english_words

    return split_glued(text, english_words(), _protected(keep))


def real_english(text: str, keep: Iterable[str] = ()) -> bool:
    from lumi.ocr.text.vocabulary import english_words, has_real_word

    return has_real_word(text, english_words(), keep)


def english_quality(text: str, keep: Iterable[str] = ()) -> float:
    from lumi.ocr.text.vocabulary import english_words, known_letter_share

    return known_letter_share(text, english_words(), keep)


def full_quality(text: str, keep: Iterable[str] = ()) -> float:
    return 1.0  # no word list for this language: every reading is as good as another


def any_text(text: str, keep: Iterable[str] = ()) -> bool:
    return True  # no word list for this language yet


@dataclass(frozen=True)
class Language:
    code: str
    title: str
    windows_tag: str  # the Windows OCR language pack
    translate: bool
    clean: Callable[[str, Iterable[str]], str]
    is_real: Callable[[str, Iterable[str]], bool]  # does the text hold a real word (else it is noise)
    quality: Callable[[str, Iterable[str]], float] = full_quality  # 0..1, to tell a good reading from a garbled one
    ocr_engine: str | None = None  # the only engine that reads this language; None: the region chooses

    def engine(self, region_engine: str) -> str:
        return self.ocr_engine or region_engine


LANGUAGES: dict[str, Language] = {
    "en": Language("en", "English", "en-US", True, clean_english, real_english, english_quality),
    "vi": Language("vi", "Tiếng Việt (chỉ đọc)", "vi", False, clean_vietnamese, any_text, ocr_engine="vietocr"),
}


def get_language(code: str) -> Language:
    """The language for ``code``; raises ``KeyError`` for an unknown one."""
    return LANGUAGES[code]
