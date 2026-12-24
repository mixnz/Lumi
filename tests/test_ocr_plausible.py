import pytest

from lumi.ocr.text.plausible import looks_like_text


@pytest.mark.parametrize("text", [
    "_1xiciaxicxxicavcstcxxastoxy",
    "1xiciaxicxxicavcstcxxastoxy",
    "_1xiciaxicxxicavcstcxxastoxy, 1xiciaxicxxicavcstcxxastoxy",
    "abcdefghijklmnopqrstuvwxyzabc",
    "a1b2c3d4e5f6",
    "",
    "12345 / 678",
])
def test_invented_strings_are_rejected(text):
    assert not looks_like_text(text)


@pytest.mark.parametrize("text", [
    "The great Elden Ring was shattered.",
    "Now, Queen Marika the Eternal is nowhere to be found,",
    "and in the Night of the Black Knives, Godwyn the Golden was first to perish.",
    "4K HDR 60 FPS",
    "Press 1st button, HP 1250/1500",
    "Level 12: Incomprehensibilities!",
])
def test_ordinary_subtitles_are_kept(text):
    assert looks_like_text(text)


def test_letters_of_another_script_are_not_english_text():
    assert not looks_like_text("海公")
    assert looks_like_text("Café au lait.")
