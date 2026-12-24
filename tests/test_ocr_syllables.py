"""Doubtful Vietnamese syllables are re-chosen from how often syllables stand next to each other."""

import numpy as np

from lumi.ocr.engines import VietOcr
from lumi.ocr.text.syllables import SyllableTable, correct_words

PAIRS = {
    ("<s>", "tôi"): 50,
    ("<s>", "hãy"): 40,
    ("<s>", "hay"): 10,
    ("phải", "lìa"): 30,
    ("lìa", "đời"): 40,
    ("hãy", "đi"): 30,
    ("tôi", "phải"): 60,
    ("thấy", "rằng"): 20,
}
COUNTS = {"<s>": 500, "tôi": 100, "phải": 80, "phái": 5, "lìa": 50, "lia": 20, "đời": 90, "hãy": 60,
          "hay": 200, "đi": 300, "thấy": 70, "rằng": 40, "răng": 90}


def table():
    return SyllableTable.from_counts(COUNTS, PAIRS)


def words(text, doubtful=(), confidence=0.3):
    return [(word, confidence if word in doubtful else 0.99) for word in text.split()]


def test_a_doubtful_syllable_takes_the_form_that_fits_its_neighbours():
    text = "Tôi phái lia đời"
    assert correct_words(words(text, {"phái", "lia"}), table()) == "Tôi phải lìa đời"


def test_a_confidently_read_syllable_is_never_changed():
    assert correct_words(words("Tôi phải lia đời"), table()) == "Tôi phải lia đời"


def test_capitals_and_punctuation_stay_as_read():
    assert correct_words(words("Hay đi!", {"Hay"}), table()) == "Hãy đi!"
    assert correct_words(words("...lia đời,", {"...lia"}), SyllableTable.from_counts(
        COUNTS, {**PAIRS, ("<s>", "lìa"): 30})) == "...lìa đời,"


def test_a_pair_is_not_counted_across_punctuation():
    assert correct_words(words("Tôi phải, lia đời", {"lia"}), table()) == "Tôi phải, lìa đời"
    assert correct_words(words("thấy. răng", {"răng"}), table()) == "thấy. răng"  # "rằng" follows "thấy" only


def test_names_and_english_words_are_left_alone():
    assert correct_words(words("Tôi Lia đời", {"Lia"}), table()) == "Tôi Lia đời"  # a capital inside a sentence
    assert correct_words(words("phải ring đời", {"ring"}), table()) == "phải ring đời"


def test_a_saved_table_reads_back_the_same(tmp_path):
    path = tmp_path / "syllables.npz"
    table().save(path)
    loaded = SyllableTable.load(path)
    assert correct_words(words("Tôi phái lia đời", {"phái", "lia"}), loaded) == "Tôi phải lìa đời"


class Recognizer:
    def read(self, crop):
        return "Tôi phái lia đời", 0.8

    def read_words(self, crop):
        return words("Tôi phái lia đời", {"phái", "lia"}), 0.8


def test_vietocr_corrects_its_lines_when_it_has_a_table():
    crop = np.zeros((40, 200, 3), np.uint8)
    assert VietOcr(Recognizer(), language="vi", table=table())._read_line(crop) == ("Tôi phải lìa đời", 0.8)
    assert VietOcr(Recognizer(), language="vi")._read_line(crop) == ("Tôi phái lia đời", 0.8)
