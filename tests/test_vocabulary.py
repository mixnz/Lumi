import pytest

from lumi.ocr.vocabulary import english_words, has_real_word

WORDS = english_words()


@pytest.mark.parametrize("noise", ["MIXXADNX", "AMN", "AMMIA", "小MA公", "WA", "AV", "AN", "JAF", "Phn", "Xq Zv Kj"])
def test_texture_noise_has_no_real_word(noise):
    assert not has_real_word(noise, WORDS)


@pytest.mark.parametrize(
    "line",
    ["Arise now, ye Tarnished.", "Thank you.", "Yes", "No.", "Oh!", "I am here.", "You can't go.", "Go on, I'll wait."],
)
def test_real_lines_pass(line):
    assert has_real_word(line, WORDS)


def test_the_profile_own_terms_count_as_words_even_when_short_or_invented():
    assert not has_real_word("Elden", WORDS)
    assert has_real_word("Elden", WORDS, extra=["Elden Ring"])
    assert has_real_word("AV", WORDS, extra=["AV"])


def test_the_ocr_source_drops_noise_and_still_reads_the_real_line_afterwards():
    from tests.test_ocr_source import SUB, _settle, make

    source, grabber, engine, lines = make(text="MIXXADNX")
    t = _settle(source, grabber, 120, 0.0)
    assert lines == [] and source._interval() == source._poll_s  # noise is not "text on screen"
    engine.text = "Arise now, ye Tarnished."
    _settle(source, grabber, 200, t)
    assert [l[0] for l in lines] == ["Arise now, ye Tarnished."]
