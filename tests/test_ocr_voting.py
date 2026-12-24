import pytest

from lumi.languages import get_language
from lumi.ocr.readings.voting import vote_words


def test_each_word_comes_from_what_most_readings_say():
    readings = [("Tiếng gọi của Linh đa mất vọng lên", 0.86),
                ("Tiếng goi của Linh đã mất vọng lên", 0.82),
                ("Tiếng gọi của Linh đã mát vọng lên", 0.80)]
    assert vote_words(readings) == "Tiếng gọi của Linh đã mất vọng lên"


def test_the_most_confident_reading_wins_a_tie():
    assert vote_words([("kẻ tháng cuộc", 0.80), ("kẻ thắng cuộc", 0.87)]) == "kẻ thắng cuộc"


def test_a_word_read_twice_beats_one_more_confident_reading():
    readings = [("bị đập với", 0.85), ("bị đập vỡ", 0.80), ("bị đập vỡ", 0.80)]
    assert vote_words(readings) == "bị đập vỡ"


def test_words_missing_or_extra_in_other_readings_do_not_change_the_base():
    readings = [("Kẻ đã chết nhưng vẫn sống", 0.9), ("Viên Kẻ đã chết nhưng sống", 0.7), ("Kẻ đã chết", 0.7)]
    assert vote_words(readings) == "Kẻ đã chết nhưng vẫn sống"


def test_an_unrelated_word_is_not_voted_into_place():
    readings = [("đi về phía bắc", 0.9), ("đi về phía xyzw", 0.8), ("đi vè phía xyzw", 0.8)]
    assert vote_words(readings) == "đi về phía bắc"


def test_punctuation_one_reading_saw_is_not_voted_away():
    assert vote_words([("Xin chào các bạn", 0.95), ("Xin chào các bạn.", 0.8)]) == "Xin chào các bạn."
    assert vote_words([("Ai đó cứu với", 0.9), ("Ai đó, cứu với!", 0.7), ("Ai đó cứu với", 0.9)]) == "Ai đó, cứu với!"


def test_paragraph_breaks_stay():
    assert vote_words([("câu một\ncâu hai", 0.9), ("câu mot câu hai", 0.8)]) == "câu một\ncâu hai"


@pytest.mark.parametrize("raw, fixed", [
    ("Và trong Bookof Blue Birds, là kẻ đầu tiên", "Và trong Book of Blue Birds, là kẻ đầu tiên"),
    ("trong Book ofBlue Birds", "trong Book of Blue Birds"),
])
def test_english_words_glued_inside_vietnamese_text_are_split(raw, fixed):
    assert get_language("vi").clean(raw, []) == fixed


def test_vietnamese_words_without_marks_are_never_split():
    text = ("Anh ta cho con tin than van, trong khi chin ngon tay toan lo sang ngang. "
            "Xin thoi, quan chanh nhin thin, sin ganh khoan tong")
    assert get_language("vi").clean(text, []) == text


def test_a_never_translate_term_is_not_split_in_vietnamese_text():
    assert get_language("vi").clean("thanh gươm Bookof", ["Bookof"]) == "thanh gươm Bookof"
