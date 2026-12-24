import pytest

from lumi.overlay.overlay_model import (
    ENTER_SHIFT, FADE_OUT_S, GAP, HOLD_MAX_S, SLIDE_S, OverlayModel, hold_seconds,
)

H = 40


def rows(model, now, source="Sub"):
    return model.frame(now).get(source, [])


def test_longer_text_stays_longer_up_to_a_limit():
    assert hold_seconds("Hi") < hold_seconds("A much longer sentence that takes time to read.")
    assert hold_seconds("x" * 1000) == HOLD_MAX_S


def test_a_new_line_fades_in_and_rises_into_place():
    model = OverlayModel()
    model.add("Sub", "One", H, 0.0)
    start = rows(model, 0.0)[0]
    assert start.alpha == 0 and start.up == -ENTER_SHIFT
    end = rows(model, 1.0)[0]
    assert end.alpha == 1 and end.up == 0


def test_a_new_line_pushes_the_older_one_up_with_a_slide():
    model = OverlayModel()
    model.add("Sub", "One", H, 0.0)
    model.add("Sub", "Two", H, 1.0)
    middle = rows(model, 1.0 + SLIDE_S / 2)
    settled = rows(model, 2.0)
    assert [r.text for r in settled] == ["One", "Two"]
    assert settled[0].up == H + GAP and settled[1].up == 0
    assert 0 < middle[0].up < H + GAP  # still on its way
    assert model.busy(1.0 + SLIDE_S / 2) and not model.busy(2.0)


def test_each_line_hides_on_its_own_and_the_last_one_stays():
    model = OverlayModel()
    model.add("Sub", "Short", H, 0.0)
    model.add("Sub", "A second line that is quite a lot longer than the first.", H, 1.0)
    first_gone = 0.0 + hold_seconds("Short") + FADE_OUT_S + 0.01
    assert [r.text for r in rows(model, first_gone)] == ["A second line that is quite a lot longer than the first."]
    assert rows(model, first_gone)[0].up == 0 and rows(model, first_gone)[0].alpha == 1  # did not move
    assert model.frame(1.0 + hold_seconds("A second line that is quite a lot longer than the first.") + FADE_OUT_S + 0.1) == {}


def test_when_a_newer_line_expires_first_the_older_one_slides_down_to_the_bottom():
    model = OverlayModel()
    long_text = "A long first line that keeps being readable for quite a while longer."
    model.add("Sub", long_text, H, 0.0)
    model.add("Sub", "Ok", H, 0.1)
    after = 0.1 + hold_seconds("Ok") + FADE_OUT_S + SLIDE_S + 0.05
    assert after < hold_seconds(long_text)
    (row,) = rows(model, after)
    assert row.text == long_text and row.up == 0


def test_the_next_deadline_is_the_soonest_hide_time():
    model = OverlayModel()
    assert model.next_deadline(0.0) is None
    model.add("Sub", "Short", H, 0.0)
    model.add("Sub", "Another one that is longer", H, 0.5)
    assert model.next_deadline(0.6) == pytest.approx(hold_seconds("Short"))


def test_regions_have_their_own_stacks():
    model = OverlayModel()
    model.add("Sub", "One", H, 0.0)
    model.add("Notes", "Other", H, 0.0)
    model.add("Sub", "Two", H, 1.0)
    frame = model.frame(2.0)
    assert [r.text for r in frame["Sub"]] == ["One", "Two"] and [r.text for r in frame["Notes"]] == ["Other"]
    assert frame["Notes"][0].up == 0


from lumi.overlay.overlay_model import AFTER_SPEECH_S, FAILED_HOLD_S, SPEECH_SLACK_S, WAITING_CAP_S  # noqa: E402


def test_a_spoken_line_waits_for_its_audio_then_stays_two_seconds_after_it():
    model = OverlayModel()
    model.add("Sub", "Xin chào bạn", H, 0.0, spoken=True)
    assert [r.text for r in rows(model, 20.0)] == ["Xin chào bạn"]  # a long wait for its turn does not hide it
    model.speech_started("Xin chào bạn", 3.0, 20.0)
    assert rows(model, 20.0 + 3.0 + 1.0)[0].alpha == 1  # still playing
    model.speech_finished("Xin chào bạn", 23.0)
    assert rows(model, 23.0 + AFTER_SPEECH_S - 0.1)[0].alpha == 1
    assert model.frame(23.0 + AFTER_SPEECH_S + FADE_OUT_S + 0.1) == {}


def test_a_line_whose_audio_never_ends_hides_after_its_length_plus_five_seconds():
    model = OverlayModel()
    model.add("Sub", "Câu bị kẹt", H, 0.0, spoken=True)
    model.speech_started("Câu bị kẹt", 2.0, 0.0)
    assert model.frame(2.0 + SPEECH_SLACK_S + FADE_OUT_S + 0.1) == {}


def test_a_line_that_cannot_be_spoken_hides_after_five_seconds():
    model = OverlayModel()
    model.add("Sub", "Không đọc được", H, 0.0, spoken=True)
    model.speech_failed("Không đọc được", 1.0)
    assert rows(model, 1.0 + FAILED_HOLD_S - 0.1)[0].alpha == 1
    assert model.frame(1.0 + FAILED_HOLD_S + FADE_OUT_S + 0.1) == {}


def test_a_spoken_line_nobody_reports_on_hides_at_the_waiting_cap():
    model = OverlayModel()
    model.add("Sub", "Mất tín hiệu", H, 0.0, spoken=True)
    assert rows(model, WAITING_CAP_S - 0.1)
    assert model.frame(WAITING_CAP_S + FADE_OUT_S + 0.1) == {}


def test_the_reports_belong_to_the_line_with_the_same_text_in_the_order_it_came():
    model = OverlayModel()
    model.add("Sub", "Chào", H, 0.0, spoken=True)
    model.add("Sub", "Chào", H, 1.0, spoken=True)
    model.speech_started("Chào", 1.0, 2.0)
    model.speech_finished("Chào", 3.0)  # the first one is done; the second still waits for its turn
    late = rows(model, 3.0 + AFTER_SPEECH_S + FADE_OUT_S + 0.1)
    assert [r.text for r in late] == ["Chào"] and late[0].alpha == 1


def test_only_three_lines_show_and_the_rest_wait_for_a_free_place():
    model = OverlayModel()
    for n in range(5):
        model.add("Sub", f"Line {n}", H, 0.0)
    assert [r.text for r in rows(model, 0.5)] == ["Line 0", "Line 1", "Line 2"]
    first_hide = hold_seconds("Line 0")
    shown = [r.text for r in rows(model, first_hide + FADE_OUT_S + 0.01)]  # the three first lines hid together
    assert shown == ["Line 3", "Line 4"]


def test_a_waiting_line_appears_when_one_shown_line_hides_and_keeps_its_own_hold_time():
    model = OverlayModel()
    model.add("Sub", "A", H, 0.0)
    model.add("Sub", "B" * 100, H, 0.0)
    model.add("Sub", "C" * 100, H, 0.0)
    model.add("Sub", "D", H, 0.0)  # waits: three are shown
    assert "D" not in [r.text for r in rows(model, 0.5)]
    at = hold_seconds("A")  # "A" hides first: D takes its place
    texts = [r.text for r in rows(model, at + 0.1)]
    assert "D" in texts and "B" * 100 in texts
    assert model.next_deadline(at + 0.1) == pytest.approx(at + hold_seconds("D"))  # its time starts when it appears


def test_a_waiting_spoken_line_reported_before_it_is_shown_stays_for_its_audio():
    model = OverlayModel()
    for n in range(3):
        model.add("Sub", f"Shown {n}", H, 0.0)
    model.add("Sub", "Câu chờ", H, 0.0, spoken=True)
    model.speech_started("Câu chờ", 4.0, 1.0)  # the audio began while the line still waited
    at = hold_seconds("Shown 0")
    texts = [r.text for r in rows(model, at + 0.1)]
    assert "Câu chờ" in texts
    assert model.next_deadline(at + 0.1) == pytest.approx(1.0 + 4.0 + 5.0)


def test_a_caption_is_rewritten_in_place_until_it_is_final():
    model = OverlayModel()
    model.caption("audio", "Take", 30, 0.0, final=False)
    model.caption("audio", "Take this key", 30, 0.5, final=False)
    assert [r.text for r in model.frame(1.0)["audio"]] == ["Take this key"]
    model.caption("audio", "Take this key.", 30, 1.0, final=True)
    model.caption("audio", "Then", 30, 1.0, final=False)
    assert [r.text for r in model.frame(2.0)["audio"]] == ["Take this key.", "Then"]


def test_captions_never_wait_for_a_place():
    model = OverlayModel()
    for number in range(6):
        model.caption("audio", f"line {number}", 30, number * 0.1, final=True)
    assert [r.text for r in model.frame(2.0)["audio"]] == ["line 3", "line 4", "line 5"]


def test_a_caption_line_fades_when_nothing_follows():
    model = OverlayModel()
    model.caption("audio", "Hm", 30, 0.0, final=False)
    assert model.frame(60.0) == {}
