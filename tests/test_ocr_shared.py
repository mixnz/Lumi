"""What every OCR engine gets from the shared layer: an engine only has to return lines."""

import numpy as np

from lumi.ocr.base import BaseOcr, OcrLine
from lumi.ocr.engines import LocatedLinesOcr, RapidOcr, WindowsOcr
from lumi.ocr.readings.hold import LineHold
from tests.test_ocr_source import SUB, Grabber, Registry, _frame
from lumi.screen.ocr_source import OcrSource

GOOD = "Welcome home, traveler."
PARTIAL = "Welcome, traveler."
FRAME = np.zeros((10, 10, 3), np.uint8)


class Lines(BaseOcr):
    name = "lines"

    def __init__(self, *lines: OcrLine) -> None:
        self.lines, self.calls = list(lines), 0

    def read_lines(self, rgb):
        self.calls += 1
        return self.lines


def test_an_engine_that_only_returns_lines_gets_paragraphs_noise_filter_and_confidence():
    engine = Lines(OcrLine("Hello  there,", 0, 10, 0.99), OcrLine("_1xiciaxicxxicavcstcxx", 11, 21, 0.99),
                   OcrLine("my friend.", 12, 22, 0.97), OcrLine("Press  on.", 80, 90, 0.98))
    reading = engine.read(FRAME)
    assert reading.text == "Hello there, my friend.\nPress on." and reading.confidence == 0.97
    assert engine.recognize(FRAME) == reading.text


def test_lines_below_the_engine_minimum_are_dropped_and_no_score_stays_none():
    engine = Lines(OcrLine("Hello there.", 0, 10, 0.3))
    engine.min_confidence = 0.6
    assert engine.read(FRAME).text == ""
    assert Lines(OcrLine("Hello there.", 0, 10)).read(FRAME).confidence is None


def test_the_built_in_engines_share_the_base_and_say_how_often_to_read():
    assert issubclass(WindowsOcr, BaseOcr) and issubclass(RapidOcr, LocatedLinesOcr) and issubclass(LocatedLinesOcr, BaseOcr)
    assert WindowsOcr.readings == 3 and RapidOcr.readings == 1 and Lines.readings == 1


def test_without_a_confidence_a_line_must_be_read_twice():
    hold = LineHold()
    assert hold.offer(GOOD, None, 1.0, 0.0) == []
    assert hold.offer(GOOD, None, 1.0, 0.3) == [GOOD]


def test_without_a_confidence_a_line_that_left_is_spoken_only_if_read_twice():
    hold = LineHold()
    hold.offer(PARTIAL, None, 1.0, 0.0)
    assert hold.blank(0.3) == [] and hold.blank(0.9) == [] and not hold.pending
    hold.offer("The Zorvath waits", None, 0.6, 1.0)
    hold.offer("The Zorvath waits", None, 0.6, 1.3)
    assert hold.blank(1.6) == [] and hold.blank(2.2) == ["The Zorvath waits"]


def test_the_source_reads_a_line_twice_before_speaking_it_when_the_engine_has_no_confidence():
    engine = Lines(OcrLine(GOOD, 0, 10))
    grabber, spoken = Grabber(), []
    source = OcrSource(grabber, Registry({"windows": engine, "rapidocr": engine}), lambda *a: spoken.append(a[0]))
    source.configure([SUB], poll_ms=100, stable_ms=200)
    grabber.frame = _frame(120)
    for step in range(12):
        source.tick(step * 0.1)
    assert spoken == [GOOD] and engine.calls == 2


def test_the_source_asks_the_engine_how_many_readings_to_take():
    class Jittered(Lines):
        readings = 3

        def read_lines(self, rgb):
            self.calls += 1
            return [OcrLine(f"Hello there number {'one two three four'.split()[self.calls % 4]}", 0, 10, 0.99)]

    engine = Jittered()
    grabber = Grabber()
    source = OcrSource(grabber, Registry({"windows": engine, "rapidocr": engine}), lambda *a: None)
    source.configure([SUB], poll_ms=100, stable_ms=200)
    grabber.frame = _frame(120)
    for step in range(3):
        source.tick(step * 0.1)
    assert engine.calls >= 2
