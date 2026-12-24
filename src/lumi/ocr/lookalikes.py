"""Characters an OCR engine returns in place of the English letters they look like ("ß" for "B").

The recognizer models know many scripts and symbols, English text uses few of them.
"""

import re
from collections.abc import Iterable


def _table(groups: dict[str, str]) -> dict[int, str]:
    return {ord(char): target for target, chars in groups.items() for char in chars}


# Letters of other alphabets: never English, so always replaced.
_LETTERS = _table({
    "A": "ΑΛ", "B": "ßΒβϐ", "D": "ÐĐƊ", "E": "ΕƐΣ", "F": "Ƒ", "H": "ΗĦ", "I": "ΙǀⅠ", "K": "Κ", "k": "κĸ", "L": "ŁĿ",
    "M": "Μ", "N": "ΝŊΠ", "O": "ΟØΘθ", "P": "ΡÞþ", "R": "ʀ", "T": "ΤŦ", "u": "μµ", "v": "ν", "w": "ω", "X": "ΧⅩ",
    "Y": "Υ", "y": "γ", "Z": "ΖƵ",
})
# Math signs and shapes: replaced only inside a word, alone they can be a button or a bullet.
_SIGNS = _table({"A": "∆∀", "E": "∑∈", "I": "⊥", "N": "∏", "O": "○〇", "v": "∨", "X": "╳✕"})
# Symbols that real text uses: replaced only between two letters, in the case of those letters.
_BETWEEN = {"@": "a", "€": "e", "£": "l", "$": "s", "¢": "c", "©": "c", "®": "r", "|": "l", "¦": "l",
            "°": "o", "º": "o", "¥": "y", "₩": "w", "₱": "p", "₮": "t"}
_CAPITALS = {"|": "I", "¦": "I"}  # a bar among capitals is an "I", among small letters an "l"
_SYMBOLS = "".join(map(chr, _SIGNS)) + "".join(_BETWEEN)
_RUN = re.compile(f"(?<=[^\\W\\d_])[{re.escape(''.join(_BETWEEN))}]+(?=([^\\W\\d_]))")
_TOKEN = re.compile(rf"(?:[^\W_]|[{re.escape(_SYMBOLS)}])+(?:['’](?:[^\W_]|[{re.escape(_SYMBOLS)}])+)*")
# An "@" with a domain after it belongs to an email address. The ending is all small or all capitals,
# so "C@ll.Then" (a missed space) is not one.
_DOMAIN = re.compile(r"@(?:[\w-]+\.)+(?:[a-z]{2,}|[A-Z]{2,})(?![\w-])")
_FULL_WIDTH = {code: chr(code - 0xFEE0) for code in range(0xFF01, 0xFF5F)} | {0x3000: " "}


def _between(match: re.Match) -> str:
    before, after = match.string[match.start() - 1], match.group(1)
    small = before.islower() or after.islower()
    return "".join(_BETWEEN[c] if small else _CAPITALS.get(c, _BETWEEN[c].upper()) for c in match.group(0))


def _fix_token(token: str) -> str:
    token = token.translate(_LETTERS)
    if any(c.isalpha() for c in token):
        token = token.translate(_SIGNS)
    return _RUN.sub(_between, token)


def fix_lookalikes(text: str, keep: Iterable[str] = ()) -> str:
    """``text`` with lookalike characters replaced; the words of the ``keep`` terms stay as read."""
    protected = {word.casefold() for term in keep for word in _TOKEN.findall(term)}

    def fix(match: re.Match) -> str:
        token = match.group(0)
        if token.casefold() in protected:
            return token
        at = token.find("@")
        if at >= 0 and _DOMAIN.match(match.string, match.start() + at):
            return "@".join(map(_fix_token, token.split("@")))
        return _fix_token(token)

    return _TOKEN.sub(fix, text.translate(_FULL_WIDTH))
