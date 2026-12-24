import pytest

from lumi.ocr.text.vocabulary import english_words, has_real_word

WORDS = english_words()


@pytest.mark.parametrize("noise", ["MIXXADNX", "AMN", "AMMIA", "小MA公", "WA", "AV", "AN", "JAF", "Phn", "Xq Zv Kj"])
def test_texture_noise_has_no_real_word(noise):
    assert not has_real_word(noise, WORDS)


@pytest.mark.parametrize(
    "line",
    ["Arise now, ye Zorvath.", "Thank you.", "Yes", "No.", "Oh!", "I am here.", "You can't go.", "Go on, I'll wait."],
)
def test_real_lines_pass(line):
    assert has_real_word(line, WORDS)


def test_the_profile_own_terms_count_as_words_even_when_short_or_invented():
    assert not has_real_word("Elden", WORDS)
    assert has_real_word("Elden", WORDS, extra=["Elden Ring"])
    assert has_real_word("AV", WORDS, extra=["AV"])


def test_the_ocr_source_drops_noise_and_still_reads_the_real_line_afterwards():
    from tests.test_ocr_source import _settle, make

    source, grabber, engine, lines = make(text="MIXXADNX")
    t = _settle(source, grabber, 120, 0.0)
    assert lines == [] and source._interval() == source._poll_s  # noise is not "text on screen"
    engine.text = "Arise now, ye Zorvath."
    _settle(source, grabber, 200, t, steps=30)  # an unknown name: held for 1 s before it is spoken
    assert [l[0] for l in lines] == ["Arise now, ye Zorvath."]


def test_known_letter_share_weighs_a_long_invented_word_heavily():
    from lumi.ocr.text.vocabulary import known_letter_share

    assert known_letter_share("A war from which no lord arose.", WORDS) == 1.0
    assert known_letter_share("A war from whidtnalordaose", WORDS) < 0.5
    assert known_letter_share("Zorvath", WORDS) == 0.0 and known_letter_share("Zorvath", WORDS, ["zorvath"]) == 1.0
    assert known_letter_share("1234 !!", WORDS) == 0.0
