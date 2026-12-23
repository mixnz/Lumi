"""Words with a fixed result, kept safe through any translator.

Two kinds: never-translate words (they stay as written in the source) and glossary terms
(they always become one given Vietnamese wording). Each match is put into the sentence as
``<keep>result</keep>`` before translation and the answer is checked: every result must come
back unchanged. If the translator drops or alters one, the text is translated piece by piece
around the matches instead, so the fixed wording survives by construction.
"""

import re
from collections import Counter

from lumi.translator import Translator

_TAG = re.compile(r"</?keep>", re.IGNORECASE)
_KEPT = re.compile(r"<keep>(.*?)</keep>", re.DOTALL | re.IGNORECASE)
_HAS_LETTER = re.compile(r"[^\W\d_]")


def find_terms(text: str, never: list[str], fixed: dict[str, str] | None = None) -> list[tuple[str | None, str]]:
    """Split ``text`` into ``(result, piece)`` parts. ``result`` is None for ordinary text;
    for a match it is the wording that must appear: the matched piece itself for a
    never-translate word (source casing kept), the glossary target for a glossary term.
    Matches are whole words, longest first, and a never-translate word beats a glossary term."""
    targets: dict[str, str | None] = {k.strip().casefold(): v.strip() for k, v in (fixed or {}).items() if k.strip()}
    for word in never:
        if word.strip():
            targets[word.strip().casefold()] = None
    if not targets:
        return [(None, text)]
    names = sorted(targets, key=len, reverse=True)
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(n) for n in names) + r")(?!\w)", re.IGNORECASE)
    parts: list[tuple[str | None, str]] = []
    position = 0
    for match in pattern.finditer(text):
        if match.start() > position:
            parts.append((None, text[position : match.start()]))
        piece = match.group()
        parts.append((targets[piece.casefold()] or piece, piece))
        position = match.end()
    if position < len(text):
        parts.append((None, text[position:]))
    return parts


def restore_terms(answer: str, kept: list[str]) -> str | None:
    """The answer without ``<keep>`` tags if every kept result is in it unchanged, else None."""
    tagged = Counter(_KEPT.findall(answer))
    if tagged == Counter(kept):
        return _KEPT.sub(lambda m: m.group(1), answer)
    plain = _TAG.sub("", answer)
    if all(plain.count(term) >= count for term, count in Counter(kept).items()):
        return plain
    return None


def translate_keeping(
    translator: Translator,
    text: str,
    never_translate: list[str],
    glossary: dict[str, str],
    recent: list[tuple[str, str]],
) -> str:
    text = _TAG.sub("", text)
    parts = find_terms(text, never_translate, glossary)
    kept = [result for result, _ in parts if result is not None]
    if not kept:
        return translator.translate(text, {}, recent)
    if not any(_HAS_LETTER.search(piece) for result, piece in parts if result is None):
        return "".join(result or piece for result, piece in parts)  # only fixed words and punctuation

    marked = "".join(piece if result is None else f"<keep>{result}</keep>" for result, piece in parts)
    restored = restore_terms(translator.translate(marked, {}, recent), kept)
    if restored is not None:
        return restored

    out = []
    for result, piece in parts:
        if result is not None:
            out.append(result)
        elif not _HAS_LETTER.search(piece):
            out.append(piece)
        else:
            lead, trail = piece[: len(piece) - len(piece.lstrip())], piece[len(piece.rstrip()) :]
            out.append(lead + translator.translate(piece.strip(), {}, recent) + trail)
    return "".join(out)
