import pytest

from lumi.languages import clean_english


@pytest.mark.parametrize(
    "raw, fixed",
    [
        ("ß", "B"),
        ("ßOß is back", "BOB is back"),
        ("ΑΒΕΗΙΚΜΝΟΡΤΧΥΖ", "ABEHIKMNOPTXYZ"),  # Greek capitals
        ("ĐARK ŁAND, FØRGE", "DARK LAND, FORGE"),
        ("B⊥G ∆LL ∑ND", "BIG ALL END"),
        ("Ｈｅｌｌｏ！　１０", "Hello! 10"),  # full-width forms and the ideographic space
    ],
)
def test_lookalike_characters_become_english_letters(raw, fixed):
    assert clean_english(raw) == fixed


@pytest.mark.parametrize(
    "raw, fixed",
    [
        ("Mi$$ion", "Mission"),
        ("MI$$ION", "MISSION"),
        ("c@ll w°rld Le©t", "call world Lect"),
        ("he|p HE¦P", "help HEIP"),
    ],
)
def test_a_symbol_between_letters_becomes_a_letter_of_the_same_case(raw, fixed):
    assert clean_english(raw) == fixed


@pytest.mark.parametrize(
    "text",
    [
        "Pay $5 or €10, £3, ¥7.",
        "© 2024, Lumi® 20° @ home",
        "○ Continue ✕ Cancel",  # button prompts
        "word(s) Wait!what",
        "“No…” — he said, ’tis done.",
    ],
)
def test_real_symbols_are_left_alone(text):
    assert clean_english(text) == text


def test_protected_words_keep_their_lookalike_characters():
    assert clean_english("Straße and Ca$h, ßut", keep=["Straße", "Ca$h"]) == "Straße and Ca$h, But"


@pytest.mark.parametrize(
    "raw, fixed",
    [
        ("Mail a@b.com now", "Mail a@b.com now"),
        ("first.last@game.co.uk, SUPPORT@GAME.NET.", "first.last@game.co.uk, SUPPORT@GAME.NET."),
        ("C@ll.Then w@it.", "Call.Then wait."),  # a missing space after a full stop is not a domain
    ],
)
def test_the_at_sign_of_an_email_address_is_kept(raw, fixed):
    assert clean_english(raw) == fixed
