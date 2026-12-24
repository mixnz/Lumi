"""A doubtful reading waits for a better one instead of being spoken at once."""

from lumi.ocr.hold import LineHold
from lumi.ocr_source import OcrSource
from lumi.regions import Region
from tests.test_ocr_source import SUB, Grabber, Registry, _frame

GARBLE_1 = "The grear Zorvath Rung wab shutered"
GARBLE_2 = "The yrear Zorvath Ring was shrartered"
GOOD = "The great Zorvath Ring was shattered."
NAMES = "The Zorvath Yrsa Vashti"
OTHER = "Welcome home, traveler."


def test_a_sure_reading_is_released_at_once():
    hold = LineHold()
    assert hold.offer(GOOD, 1.0, 1.0, 0.0) == [GOOD] and not hold.pending
    assert hold.offer(OTHER, None, 1.0, 1.0) == [OTHER]  # an engine without a confidence
    assert hold.offer(GOOD, 0.92, 1.0, 2.0) == [GOOD]  # every word known: a fair confidence is enough


def test_doubtful_readings_are_replaced_by_the_sure_one():
    hold = LineHold()
    assert hold.offer(GARBLE_1, 0.84, 0.43, 0.0) == [] and hold.pending
    assert hold.offer(GARBLE_2, 0.93, 0.5, 0.3) == []
    assert hold.offer(GOOD, 1.0, 1.0, 0.6) == [GOOD] and not hold.pending


def test_a_doubtful_reading_that_stays_the_same_for_a_second_is_released():
    hold = LineHold()
    assert hold.offer(NAMES, 0.98, 0.0, 0.0) == []
    assert hold.offer(NAMES + ".", 0.98, 0.0, 0.9) == []  # punctuation is not a change
    assert hold.offer(NAMES, 0.98, 0.0, 1.0) == [NAMES]


def test_one_wrong_word_is_held_however_confident_the_engine_is():
    hold = LineHold()
    assert hold.offer("The grear Zorvath Ring was shattered.", 0.98, 0.83, 0.0) == [] and hold.pending


def test_between_readings_read_as_often_the_best_is_released_not_the_latest():
    better, worse = "The great Zorvath Ring was shartered", "The grear Zorvath Ring was shartered"
    hold = LineHold()
    assert hold.offer(better, 0.92, 0.69, 0.0) == []
    assert hold.offer(worse, 0.99, 0.52, 0.3) == []
    assert hold.flush() == [better]


def test_among_equally_good_readings_the_most_frequent_wins():
    often, once = "Hoarah Loux chieftain of the badlands", "Hoarah Loux chieftain of the badlanbs"
    hold = LineHold()
    for step, text in enumerate([often, often, once]):
        assert hold.offer(text, 0.99, 0.44, step * 0.3) == []
    assert hold.offer(once, 0.99, 0.44, 1.6) != [] and not hold.pending


def test_the_logged_reads_speak_the_right_line_once():
    """The reads of a real fade-in: the right line first, with less confidence than a later wrong one."""
    reads = [(GOOD, 0.93), (GOOD, 0.94), (GOOD, 0.94), ("The great Zorvath Ring was shartered.", 0.92),
             ("The grear Zorvath Ring was shartered.", 0.95), ("The grear Zorvath Ring was shattered.", 0.98),
             ("The great Zorvath Ring was shattered.", 0.99)]
    engine = Scripted(*reads)
    source, grabber, lines = _source(engine, keep=["Zorvath Ring"])  # as in the profile of that run
    for step in range(60):
        grabber.frame = _frame(120 if step % 20 < 10 else 200)  # a picture that keeps changing
        source.tick(step * 0.3)
    assert engine.calls >= 5 and lines == [GOOD]  # the wrong reads came after it


def test_when_the_text_goes_away_only_a_confident_reading_is_released():
    hold = LineHold()
    hold.offer(NAMES, 0.98, 0.0, 0.0)
    assert hold.blank(0.3) == [] and hold.pending  # one empty read may be a flicker
    assert hold.blank(0.9) == [NAMES] and not hold.pending
    hold.offer(GARBLE_1, 0.84, 0.43, 2.0)
    assert hold.blank(2.3) == [] and hold.blank(2.9) == [] and not hold.pending


def test_a_different_line_does_not_swallow_a_confident_held_one():
    hold = LineHold()
    hold.offer(NAMES, 0.98, 0.0, 0.0)
    assert hold.offer(OTHER, 1.0, 1.0, 0.3) == [NAMES, OTHER]


def test_readings_that_keep_changing_are_given_up_after_a_while():
    hold = LineHold()
    for step in range(20):
        assert hold.offer(GARBLE_1 if step % 2 else GARBLE_2, 0.84, 0.43, step * 0.3) == []
    assert hold.offer(GARBLE_1, 0.84, 0.43, 6.0) == [] and not hold.pending


class Scripted:
    """An engine with a confidence, answering one reading after another (the last one forever)."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0

    def recognize_scored(self, rgb):
        self.calls += 1
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    def recognize(self, rgb):
        return self.recognize_scored(rgb)[0]


def _source(engine, region=SUB, keep=()):
    grabber, lines = Grabber(), []
    source = OcrSource(grabber, Registry({"windows": engine, "rapidocr": engine}), lambda *a: lines.append(a[0]))
    source.configure([region], poll_ms=100, stable_ms=200, keep=list(keep))
    grabber.frame = _frame(120)
    return source, grabber, lines


def test_the_source_reads_a_still_picture_again_until_the_line_is_sure():
    engine = Scripted((GARBLE_1, 0.84), (GARBLE_2, 0.93), (GOOD, 1.0))
    source, _, lines = _source(engine, keep=["Zorvath Ring"])
    for step in range(20):
        source.tick(step * 0.1)
    assert lines == [GOOD] and engine.calls == 3  # read every 0.3 s while held, then left alone


def test_a_line_already_spoken_is_not_held_again():
    engine = Scripted((GOOD, 1.0), (GARBLE_1, 0.84))
    source, grabber, lines = _source(engine, keep=["Zorvath Ring"])
    for step in range(5):
        source.tick(step * 0.1)
    grabber.frame = _frame(200)
    for step in range(5, 40):
        source.tick(step * 0.1)
    assert lines == [GOOD]


def test_a_scan_that_ends_while_a_line_is_held_still_speaks_it():
    source, _, lines = _source(Scripted((NAMES, 0.9)), Region("Menu", 0.1, 0.1, 0.5, 0.5, mode="manual"))
    assert source.scan("Menu", 0.8, now=0.0)  # ends before the line has settled
    for step in range(20):
        source.tick(step * 0.1)
    assert lines == [NAMES]
