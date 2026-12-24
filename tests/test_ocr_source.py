import numpy as np
import pytest

from lumi.screen.grabber import Frame
from lumi.ocr.base import OcrReading
from lumi.ocr.readings.consensus import Deduper
from lumi.ocr.engines import OcrUnavailableError
from lumi.screen.ocr_source import OcrSource
from lumi.screen.regions import Region


class Grabber:
    def __init__(self):
        self.frame = None
        self.source_id = "monitor:1"

    def latest(self):
        return self.frame


class Engine:
    def __init__(self, text=""):
        self.text, self.calls = text, 0

    def recognize(self, rgb):
        self.calls += 1
        return self.text

    def read(self, rgb):
        return OcrReading(self.recognize(rgb), 1.0)


class Registry:
    def __init__(self, engines):
        self.engines = engines

    def get(self, name, language="en"):
        engine = self.engines[name]
        if isinstance(engine, Exception):
            raise engine
        return engine


def _frame(value=0, shape=(200, 400, 3)):
    return Frame(np.full(shape, value, np.uint8), 0.0)


SUB = Region("Subtitle", 0.1, 0.7, 0.8, 0.2)
NOTE = Region("Notes", 0.1, 0.1, 0.3, 0.2, action="subtitle")


def make(regions=(SUB,), text="Hello there."):
    grabber, engine, lines = Grabber(), Engine(text), []
    source = OcrSource(grabber, Registry({"windows": engine, "rapidocr": engine}), lambda *a: lines.append(a))
    source.configure(list(regions), poll_ms=100, stable_ms=200)
    return source, grabber, engine, lines


def _settle(source, grabber, value, start, steps=4):
    grabber.frame = _frame(value)
    for i in range(steps):
        source.tick(start + i * 0.1)
    return start + steps * 0.1


def test_nothing_happens_without_a_frame():
    source, grabber, engine, lines = make()
    assert source.tick(0.0) == 0 and lines == [] and engine.calls == 0


def test_a_settled_region_is_read_once_and_submitted_with_its_action_and_name():
    source, grabber, engine, lines = make()
    _settle(source, grabber, 120, 0.0)
    assert lines == [("Hello there.", True, "Subtitle")]
    _settle(source, grabber, 120, 1.0)  # nothing changed: no new read
    assert len(lines) == 1


def test_subtitle_action_is_not_spoken():
    source, grabber, engine, lines = make(regions=(NOTE,))
    _settle(source, grabber, 120, 0.0)
    assert lines == [("Hello there.", False, "Notes")]


def test_the_same_text_after_a_redraw_is_skipped_but_new_text_is_not():
    source, grabber, engine, lines = make()
    t = _settle(source, grabber, 120, 0.0)
    t = _settle(source, grabber, 220, t)  # redraw with identical text
    assert len(lines) == 1
    engine.text = "Something else entirely."
    _settle(source, grabber, 30, t)
    assert [l[0] for l in lines] == ["Hello there.", "Something else entirely."]


def test_the_same_line_can_return_after_the_region_was_blank_for_a_while():
    source, grabber, engine, lines = make()
    t = _settle(source, grabber, 120, 0.0)
    engine.text = ""
    t = _settle(source, grabber, 250, t)  # blank
    engine.text = "Hello there."
    _settle(source, grabber, 120, t + 3.0)
    assert [l[0] for l in lines] == ["Hello there.", "Hello there."]


def test_a_short_blank_read_does_not_make_the_same_line_new_again():
    source, grabber, engine, lines = make()
    t = _settle(source, grabber, 120, 0.0)
    engine.text = ""
    t = _settle(source, grabber, 250, t)  # one empty read, e.g. a flicker behind the text
    engine.text = "Hello there."
    _settle(source, grabber, 120, t)
    assert [l[0] for l in lines] == ["Hello there."]


def test_noise_text_with_almost_no_letters_is_ignored():
    source, grabber, engine, lines = make(text="| .")
    _settle(source, grabber, 120, 0.0)
    assert lines == []


def test_each_region_is_tracked_separately():
    source, grabber, engine, lines = make(regions=(SUB, NOTE))
    _settle(source, grabber, 120, 0.0)
    # identical text in two regions is deduplicated per region, not globally
    assert sorted(l[2] for l in lines) == ["Notes", "Subtitle"]


def test_an_unavailable_engine_is_reported_and_does_not_stop_the_source():
    grabber = Grabber()
    source = OcrSource(grabber, Registry({"rapidocr": OcrUnavailableError("no engine")}), lambda *a: None)
    source.configure([SUB], poll_ms=100, stable_ms=200)
    grabber.frame = _frame(120)
    for i in range(4):
        source.tick(i * 0.1)
    assert "no engine" in source.status()["error"]


def test_configure_resets_what_was_seen():
    source, grabber, engine, lines = make()
    t = _settle(source, grabber, 120, 0.0)
    source.configure([SUB], poll_ms=100, stable_ms=200)
    _settle(source, grabber, 120, t)
    assert len(lines) == 2


def test_start_and_stop_run_a_thread():
    source, grabber, engine, lines = make()
    assert source.status()["watching"] is False
    source.start()
    try:
        assert source.status()["watching"] is True
    finally:
        source.stop()
    assert source.status()["watching"] is False


def test_deduper_clear_forgets_lines():
    d = Deduper()
    assert d.accept("one line here")
    d.clear()
    assert d.accept("one line here")


def test_poll_ms_is_validated():
    source, *_ = make()
    with pytest.raises(ValueError):
        source.configure([SUB], poll_ms=0, stable_ms=100)


def test_the_source_looks_faster_while_a_region_holds_text_and_slows_down_when_it_is_empty():
    source, grabber, engine, lines = make()
    source.configure([SUB], poll_ms=250, stable_ms=200, fast_poll_ms=100)
    assert source._interval() == 0.25
    t = _settle(source, grabber, 120, 0.0)
    assert source._interval() == 0.1
    engine.text = ""
    _settle(source, grabber, 0, t)
    assert source._interval() == 0.25


def test_a_repeated_line_still_counts_as_text_on_screen():
    source, grabber, engine, lines = make()
    source.configure([SUB], poll_ms=250, stable_ms=200, fast_poll_ms=100)
    t = _settle(source, grabber, 120, 0.0)
    _settle(source, grabber, 200, t)  # same words again: deduped, but still on screen
    assert len(lines) == 1 and source._interval() == 0.1


def test_the_fast_interval_is_validated_and_never_slower_than_the_normal_one():
    source, *_ = make()
    with pytest.raises(ValueError):
        source.configure([SUB], poll_ms=250, stable_ms=100, fast_poll_ms=0)
    source.configure([SUB], poll_ms=100, stable_ms=100, fast_poll_ms=500)
    assert source._fast_poll_s == 0.1


def test_a_sentence_read_twice_in_a_row_is_one_line_and_does_not_come_back():
    from lumi.ocr.readings.consensus import collapse_repeats

    assert collapse_repeats("Arise now, ye Tarnished. Arise now, ye Tarnished.") == "Arise now, ye Tarnished."
    assert collapse_repeats("Arise now ye Tarnished Arise now, ye tarnished. Arise now, ye Tarnished.") == "Arise now ye Tarnished"
    assert collapse_repeats("No, no.") == "No, no."
    assert collapse_repeats("Go home. Go away.") == "Go home. Go away."
    source, grabber, engine, lines = make(text="Arise now, ye Tarnished. Arise now, ye Tarnished.")
    t = _settle(source, grabber, 120, 0.0)
    engine.text = "Arise now, ye Tarnished."
    _settle(source, grabber, 200, t, steps=15)  # "ye" is not a known word: held for 1 s
    assert [l[0] for l in lines] == ["Arise now, ye Tarnished."]


MANUAL = Region("Hints", 0.1, 0.1, 0.3, 0.2, action="subtitle", mode="manual")


def test_a_manual_region_is_not_read_until_it_is_scanned():
    source, grabber, engine, lines = make(regions=(SUB, MANUAL), text="Hello there.")
    _settle(source, grabber, 120, 0.0)
    assert [l[2] for l in lines] == ["Subtitle"]  # the manual region stayed quiet


def test_scanning_reads_what_is_already_on_screen_and_only_that_region_for_the_given_time():
    source, grabber, engine, lines = make(regions=(SUB, MANUAL), text="Hello there.")
    grabber.frame = _frame(120)
    assert source.scan("Hints", 3.0, now=0.0) is True
    for i in range(8):  # the picture never changes: it is read once it has settled
        source.tick(i * 0.1)
    assert [l[2] for l in lines] == ["Hints"]  # the automatic region rests during the scan
    assert source.scanning(1.0)[0] == "Hints" and source.scanning(4.0) is None
    source.tick(3.5)
    source.tick(3.7)
    assert [l[2] for l in lines] == ["Hints", "Subtitle"]  # afterwards the automatic region wakes up, the manual one rests


def test_scanning_again_reads_the_same_line_again_and_an_unknown_region_is_refused():
    source, grabber, engine, lines = make(regions=(MANUAL,), text="Press X to jump.")
    grabber.frame = _frame(120)
    for start in (0.0, 10.0):
        assert source.scan("Hints", 2.0, now=start)
        for i in range(18):  # "X" is not a known word: held for 1 s
            source.tick(start + i * 0.1)
    assert len(lines) == 2
    assert source.scan("Subtitle", 2.0) is False and source.scan("Nope", 2.0) is False


def test_each_paragraph_is_submitted_on_its_own_in_order_and_read_once():
    text = "Jump down the hole ahead.\nThere, you can learn more.\nHave a good journey."
    source, grabber, engine, lines = make(text=text)
    _settle(source, grabber, 120, 0.0)
    assert [line[0] for line in lines] == ["Jump down the hole ahead.", "There, you can learn more.", "Have a good journey."]
    assert all(line[1:] == (True, "Subtitle") for line in lines)
    _settle(source, grabber, 120, 1.0)
    assert len(lines) == 3  # the same screen is not submitted again


def test_a_line_that_the_engine_reads_in_changing_shapes_is_submitted_once():
    good = "A war from which no lord arose."
    doubled = f"A war from whidtnalordaose {good}"
    source, grabber, engine, lines = make(text=doubled)
    t = _settle(source, grabber, 120, 0.0)
    for text, value in ((good, 160), (doubled, 200), ("A war from whidtnalordaose", 80), (good, 240)):
        engine.text = text
        t = _settle(source, grabber, value, t + 1.0)
    assert [l[0] for l in lines] == [good]


def test_watching_a_source_that_has_closed_reports_it():
    source, grabber, engine, lines = make()
    grabber.source_id = "window:1"
    source.start()
    try:
        assert source.status() == {"watching": True, "error": None}
        grabber.source_id = None  # the window was closed
        assert "closed" in source.status()["error"]
    finally:
        source.stop()
    assert source.status() == {"watching": False, "error": None}


def test_an_engine_whose_confidence_runs_low_is_trusted_after_waiting_for_more_readings():
    class LowScores(Engine):
        keep_confidence = 0.6

        def read(self, rgb):
            return OcrReading(self.recognize(rgb), 0.8)

    grabber, engine, lines = Grabber(), LowScores("Xin chào các bạn."), []
    source = OcrSource(grabber, Registry({"vietocr": engine}), lambda *a: lines.append(a))
    source.configure([SUB], 100, 200, 100, "vi", [])
    _settle(source, grabber, 120, 0.0, steps=25)  # past the time a low-scoring line waits
    assert [line[0] for line in lines] == ["Xin chào các bạn."] and engine.calls >= 3


def test_a_vietnamese_line_read_once_is_spoken_after_it_leaves():
    class Once(Engine):
        keep_confidence = 0.6

        def read(self, rgb):
            text, self.text = self.text, ""  # readable once, then faded away
            return OcrReading(text, 0.82 if text else None)

    grabber, engine, lines = Grabber(), Once("Kẻ đã chết, nhưng vẫn sống"), []
    source = OcrSource(grabber, Registry({"vietocr": engine}), lambda *a: lines.append(a))
    source.configure([SUB], 100, 200, 100, "vi", [])
    _settle(source, grabber, 120, 0.0, steps=20)
    assert [line[0] for line in lines] == ["Kẻ đã chết, nhưng vẫn sống"]
