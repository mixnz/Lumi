"""Is a recognized line believable subtitle text? Rejects the long letter-and-digit strings that
a text recognizer sometimes invents from textures, noise or edges (it is sure of itself anyway)."""

import unicodedata

MAX_WORD = 24  # the longest real English words are about 20 letters
MIXED_WORD = 8  # a word this long that mixes letters and digits is not a word ("4K", "1st", "HP100" are short)


def _is_latin(char: str) -> bool:
    return unicodedata.name(char, "").startswith("LATIN")


def looks_like_text(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    # The text read is English: Han, Hangul or similar "letters" come from textures, not from a subtitle.
    if sum(_is_latin(c) for c in letters) * 2 < len(letters):
        return False
    if "_" in text:
        return False
    for word in text.split():
        core = word.strip(".,:;!?\"'()[]{}-")
        if len(core) > MAX_WORD:
            return False
        if len(core) >= MIXED_WORD and any(c.isdigit() for c in core) and any(c.isalpha() for c in core):
            return False
    return True
