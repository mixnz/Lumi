from lumi.ocr.engines import clean_text, join_lines


def test_lines_close_together_join_with_a_space_and_a_wide_gap_starts_a_paragraph():
    lines = [("Jump down the hole", 0, 40), ("Knowledge.", 62, 102), ("There, you can", 183, 223), ("actions.", 245, 285)]
    assert join_lines(lines, 1.9) == "Jump down the hole Knowledge.\nThere, you can actions."


def test_a_single_line_and_empty_lines():
    assert join_lines([("Only", 0, 40)], 1.9) == "Only"
    assert join_lines([("", 0, 40), ("  ", 50, 90)], 1.9) == ""


def test_clean_text_keeps_one_newline_per_paragraph_break():
    assert clean_text("  a   b \n\n  c\t d \n") == "a b\nc d"
