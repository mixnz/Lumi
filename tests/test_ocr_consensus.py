import pytest

from lumi.ocr.consensus import Deduper, best_reading, similarity


def test_similarity_ignores_case_spacing_and_punctuation_noise():
    assert similarity("Hello,  World!", "hello world") == 1.0
    assert similarity("", "") == 1.0
    assert similarity("abc", "") == 0.0
    assert 0.0 < similarity("The fallen leaves", "The falle laes") < 1.0


def test_best_reading_picks_the_reading_closest_to_the_others():
    readings = ["The fallen leaves tell a story.", "The falle laes tell a styry.", "The fallen leaves tell a story"]
    assert best_reading(readings) == "The fallen leaves tell a story."


def test_best_reading_single_and_empty():
    assert best_reading(["only"]) == "only"
    assert best_reading([]) == ""
    assert best_reading(["", "  "]) == ""


def test_best_reading_ignores_empty_readings_and_breaks_ties_by_length():
    assert best_reading(["", "Hello there", "Hello"]) == "Hello there"


def test_best_reading_outvotes_a_noisy_majority_pair():
    good = "Unfortunately for you, however, you are alone."
    bad = "Unfortunately for you, hmvever, you are alone."
    assert best_reading([bad, good, good]) == good


def test_deduper_accepts_new_text_and_drops_near_repeats():
    d = Deduper(threshold=0.9)
    assert d.accept("The fallen leaves tell a story.") is True
    assert d.accept("The fallen leaves tell a story.") is False
    assert d.accept("The fallen leaves tell a story") is False  # punctuation only
    assert d.accept("The fallen leaves tell a styry.") is False  # one wrong character
    assert d.accept("Now, the old king is nowhere to be found.") is True


def test_deduper_remembers_a_few_recent_lines():
    d = Deduper(threshold=0.9, memory=3)
    for text in ("alpha line one", "beta line two", "gamma line three"):
        assert d.accept(text)
    assert d.accept("alpha line one") is False  # still remembered
    for text in ("delta line four", "epsilon line five", "zeta line six"):
        assert d.accept(text)
    assert d.accept("alpha line one") is True  # forgotten


def test_deduper_rejects_empty_text():
    assert Deduper().accept("   ") is False


def test_deduper_threshold_must_be_a_fraction():
    with pytest.raises(ValueError):
        Deduper(threshold=1.5)


def test_a_misread_with_lost_spaces_still_counts_as_the_same_line():
    assert similarity("Thewarriorwalkstotnegate", "The warrior walks to the gate") >= 0.9
    d = Deduper()
    assert d.accept("The warrior walks to the gate")
    assert not d.accept("Thewarriorwalkstotnegate")
