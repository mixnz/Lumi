import pytest

from lumi.ocr.readings.consensus import Deduper, best_reading, similarity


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


GOOD = "A war from which no lord arose."
GARBLED = "A war from whidtnalordaose"


def _quality(text):
    from lumi.languages import get_language

    return get_language("en").quality(text, [])


def test_a_garbled_copy_of_a_sentence_is_dropped_in_whichever_order_it_comes():
    from lumi.ocr.readings.consensus import collapse_repeats

    assert collapse_repeats(f"{GARBLED} {GOOD}", _quality) == "A war from which no lord arose."
    assert collapse_repeats(f"{GOOD} {GARBLED}", _quality) == GOOD
    assert collapse_repeats(f"{GARBLED} {GOOD} {GOOD}", _quality) == GOOD  # three copies, one of them garbled


def test_a_sentence_said_twice_on_purpose_is_not_touched():
    from lumi.ocr.readings.consensus import collapse_repeats

    assert collapse_repeats("I will not go. I will not go home.", _quality) == "I will not go. I will not go home."
    assert collapse_repeats("Run away now! Run away now, please.", _quality) == "Run away now! Run away now, please."
    # without a word list (another language) only near-identical copies are merged
    assert collapse_repeats(f"{GARBLED} {GOOD}") == f"{GARBLED} {GOOD}"


def test_paragraphs_are_collapsed_one_by_one():
    from lumi.ocr.readings.consensus import collapse_repeats

    text = f"{GARBLED} {GOOD}\nThere, you can learn more."
    assert collapse_repeats(text, _quality) == f"{GOOD}\nThere, you can learn more."


def test_a_garbled_reading_loses_even_when_it_looks_like_the_majority():
    garbled_twice = ["A war from whidtnalordaose", "A war from whidtnalordaose", GOOD]
    assert best_reading(garbled_twice, _quality) == GOOD
    assert best_reading(garbled_twice) == "A war from whidtnalordaose"  # without a quality the majority wins as before
    assert best_reading(["Hello there", "Hello"], _quality) == "Hello there"


def test_the_same_line_read_in_other_shapes_is_accepted_once():
    d = Deduper(0.9, 5, _quality)
    assert d.accept(GOOD)
    assert not d.accept(f"{GARBLED} {GOOD}")  # doubled
    assert not d.accept(f"{GOOD} {GOOD} {GOOD}")  # tripled
    assert not d.accept(GARBLED)  # a worse reading of it
    assert not d.accept("A war from which no lord")  # a cut-off part of it


def test_a_line_that_grows_or_a_different_line_is_still_new():
    d = Deduper(0.9, 5, _quality)
    assert d.accept("Welcome")
    assert d.accept("Welcome back, traveler. The road is long.")  # the line finished appearing
    assert d.accept("Nobody knows where the river ends.")
    assert not d.accept("Nobody knows where the river ends.")


def test_a_better_reading_that_comes_later_is_new_text():
    d = Deduper(0.9, 5, _quality)
    assert d.accept(GARBLED)
    assert d.accept(GOOD)  # known limit: the garbled one was already shown, the good one follows it
