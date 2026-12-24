"""An engine whose confidence cannot mark a reading as sure (VietOCR): what it read must not be lost."""

from lumi.ocr.readings.hold import LineHold


def hold():
    return LineHold(keep_confidence=0.6)


def test_a_line_read_once_before_it_faded_is_still_spoken():
    line = hold()
    assert line.offer("Kẻ đã chết, nhưng vẫn sống", 0.82, 1.0, 0.0) == []
    assert line.blank(0.4) == []
    assert line.blank(1.1) == ["Kẻ đã chết, nhưng vẫn sống"]


def test_readings_that_differ_in_marks_give_the_most_confident_one_when_the_line_leaves():
    line = hold()
    for now, text, confidence in [(0.0, "Tiếng gọi da mat vọng lên", 0.80), (0.5, "Tiếng gọi đã mất vọng lên", 0.86),
                                  (1.0, "Tiếng goi đa mất vọng lên", 0.78)]:
        assert line.offer(text, confidence, 1.0, now) == []
    line.blank(1.2)
    assert line.blank(1.9) == ["Tiếng gọi đã mất vọng lên"]


def test_the_score_alone_never_releases_and_a_repeated_line_waits_to_collect_readings():
    line = hold()
    assert line.offer("Xin chào các bạn", 0.95, 1.0, 0.0) == []
    assert line.offer("Xin chào các bạn.", 0.8, 1.0, 0.5) == []
    assert line.offer("Xin chào các bạn", 0.8, 1.0, 1.5) == []  # text that just appeared still reads badly
    assert line.offer("Xin chào các bạn", 0.8, 1.0, 2.0) == ["Xin chào các bạn."]


def test_the_released_line_is_voted_word_by_word_from_all_its_readings():
    line = hold()
    line.offer("Tiếng gọi đa mất vọng lên", 0.86, 1.0, 0.0)
    line.offer("Tiếng goi đã mất vọng lên", 0.80, 1.0, 0.3)
    line.offer("Tiếng gọi đã mát vọng lên", 0.79, 1.0, 0.6)
    assert line.flush() == ["Tiếng gọi đã mất vọng lên"]
    assert line.confidences["Tiếng gọi đã mất vọng lên"] == 0.86


def test_the_votes_of_one_line_do_not_reach_the_next():
    line = hold()
    line.offer("kẻ thắng cuộc chiến", 0.9, 1.0, 0.0)
    line.flush()
    line.offer("kẻ tháng cuộc chiến", 0.7, 1.0, 0.3)
    assert line.flush() == ["kẻ tháng cuộc chiến"]


def test_a_garbled_last_look_at_a_line_that_was_just_spoken_is_dropped():
    line = hold()
    spoken = "Cho dù con đường đó có dẫn các ngươi xuống mồ"
    line.offer(spoken, 0.84, 1.0, 0.0)
    assert line.offer(spoken, 0.84, 1.0, 2.0) == [spoken]
    line.clear()  # the source does this when it sees the spoken line again
    line.offer("Chơ du con đường đó có dân các nguonxuongmon", 0.74, 1.0, 3.0)  # read while fading out
    line.blank(3.2)
    assert line.blank(3.9) == []
