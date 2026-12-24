"""Lost spaces: voted on by letters, put back from other readings, or split around a function word."""

import pytest

from lumi.languages import clean_english, get_language
from lumi.ocr.readings.hold import LineHold

TRUE_LINE = "Now, Queen Zorvath the Eternal is nowhere to be found,"
GLUED_A = "Now, Queen Zorvath the Eternal isnowhere to be found,"
GLUED_B = "Now, Queen Zorvath the Eternalis nowhere to be found,"
GLUED_ALL = "Now, Queen Zorvath the Eternalisnowhere to be found,"
WRONG = "Now, Queen Zorvath the Eterml is nowhere to be found,"


def _quality(text: str) -> float:
    return get_language("en").quality(text, ["Zorvath"])


def _offer(hold: LineHold, text: str, now: float) -> list[str]:
    return hold.offer(text, 0.97, _quality(text), now)


def test_the_letters_read_most_often_beat_one_reading_with_more_known_words():
    hold = LineHold(_quality)
    for step, text in enumerate([GLUED_A, GLUED_A, GLUED_A, WRONG]):
        assert _offer(hold, text, step * 0.3) == []
    assert hold.flush() == [GLUED_A]


@pytest.mark.parametrize("first, second", [(GLUED_A, GLUED_B), (GLUED_B, GLUED_A), (GLUED_ALL, TRUE_LINE.replace(" is ", "is "))])
def test_spaces_seen_in_other_readings_are_put_back(first, second):
    hold = LineHold(_quality)
    assert _offer(hold, first, 0.0) == []
    released = _offer(hold, second, 0.3)
    if first == GLUED_ALL:  # only one of the two spaces has been seen
        assert released == [] and hold.flush() == [GLUED_B]
    else:
        assert released == [TRUE_LINE] and not hold.pending


def test_the_logged_reads_of_a_line_with_lost_spaces_give_the_right_line():
    reads = [GLUED_A, GLUED_A, GLUED_A, GLUED_A.replace("isnowhere", "istnowhere"), WRONG.replace("Eterml", "Eternnl"), WRONG,
             WRONG.replace("Eterml is nowhere", "Eternml is gowhere"), GLUED_A.replace("isnowhere", "isgowhere"),
             GLUED_ALL.replace("isnowhere", "isgowhere"), GLUED_B, GLUED_B, GLUED_ALL, GLUED_B]
    hold, released = LineHold(_quality), []
    for step, text in enumerate(reads):
        released += _offer(hold, text, step * 0.35)
        if released:
            break
    assert released == [TRUE_LINE]


@pytest.mark.parametrize(
    "raw, fixed",
    [
        ("Eternal isnowhere to be found", "Eternal is nowhere to be found"),
        ("the Eternalis nowhere", "the Eternal is nowhere"),
        ("one ofthe captains, andin the night", "one of the captains, and in the night"),
        ("fog acrossthe land wasfirst seen", "fog across the land was first seen"),
        ("Nightof the Long Road", "Night of the Long Road"),
    ],
)
def test_a_word_glued_to_a_function_word_is_split(raw, fixed):
    assert clean_english(raw) == fixed


@pytest.mark.parametrize(
    "text",
    [
        "the badlands, a newfound strength",                     # real words the list lacks
        "Stonemask, Greatoak, Stormcrest and the Roundtable",     # names made of two words
        "Raya Velmora, Theon and Ofzir",                         # "a" and short remainders do not count
    ],
)
def test_other_unknown_words_are_not_split(text):
    assert clean_english(text) == text


def test_protected_words_are_never_split():
    assert clean_english("Torin waits", keep=["Torin"]) == "Torin waits"
