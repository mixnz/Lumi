import numpy as np

from lumi.ocr.readings.reader import read_region
from lumi.ocr.image.tracker import RegionTracker, signature


def _img(value, shape=(40, 200, 3)):
    return np.full(shape, value, np.uint8)


def test_signature_is_small_and_size_independent():
    a = signature(_img(100, (40, 200, 3)))
    b = signature(_img(100, (400, 2000, 3)))
    assert a.shape == b.shape and np.allclose(a, b, atol=1)


def test_reads_once_after_the_region_settles():
    t = RegionTracker(stable_s=0.3)
    assert t.update(_img(0), 0.0) is False  # first sight
    assert t.update(_img(0), 0.1) is False  # not stable long enough
    assert t.update(_img(0), 0.35) is True  # stable -> read
    assert t.update(_img(0), 0.5) is False  # already read


def test_changing_content_waits_for_it_to_stop():
    t = RegionTracker(stable_s=0.3)
    t.update(_img(0), 0.0)
    assert t.update(_img(80), 0.2) is False  # changed
    assert t.update(_img(160), 0.4) is False  # still changing (typing effect)
    assert t.update(_img(160), 0.6) is False
    assert t.update(_img(160), 0.75) is True


def test_a_new_line_is_read_again_but_a_flicker_back_is_not_a_new_read_of_same_pixels():
    t = RegionTracker(stable_s=0.1)
    t.update(_img(0), 0.0)
    assert t.update(_img(0), 0.2) is True
    t.update(_img(200), 0.3)
    assert t.update(_img(200), 0.5) is True  # different content: read
    t.update(_img(200), 0.6)
    assert t.update(_img(200), 0.9) is False


def test_tiny_noise_is_not_a_change():
    t = RegionTracker(stable_s=0.1)
    t.update(_img(100), 0.0)
    assert t.update(_img(101), 0.2) is True  # settled despite +1 noise, read once
    assert t.update(_img(100), 0.5) is False


def test_scenery_that_never_settles_is_read_every_max_wait():
    t = RegionTracker(stable_s=0.3, max_wait_s=1.0)
    t.update(_img(0), 0.0)
    fired = []
    for step in range(1, 16):
        now = step * 0.2
        if t.update(_img(0 if step % 2 else 200), now):
            fired.append(round(now, 1))
    assert fired and fired[0] >= 1.0 and len(fired) <= 3


class Engine:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), 0

    def recognize(self, rgb):
        self.calls += 1
        return self.answers.pop(0) if self.answers else self.answers_last

    answers_last = ""


def test_read_region_picks_the_consensus_and_stops_early_when_two_agree():
    frame = _img(0, (100, 400, 3))
    engine = Engine(["Hello there friend.", "Hello there friend.", "Hxllo thxre"])
    text = read_region(engine, frame, (50, 20, 350, 60), readings=3)
    assert text == "Hello there friend." and engine.calls == 2


def test_read_region_takes_the_medoid_of_disagreeing_readings():
    frame = _img(0, (100, 400, 3))
    engine = Engine(["The falle laes", "The fallen leaves", "The fallen leaves."])
    assert read_region(engine, frame, (50, 20, 350, 60), readings=3).startswith("The fallen leaves")


def test_blank_first_reading_ends_at_once():
    engine = Engine([""])
    assert read_region(engine, _img(0, (100, 400, 3)), (0, 0, 100, 50), readings=3) == ""
    assert engine.calls == 1


def test_single_reading_engines_read_once():
    engine = Engine(["only"])
    assert read_region(engine, _img(0, (100, 400, 3)), (0, 0, 100, 50), readings=1) == "only"
    assert engine.calls == 1


def test_jittered_crops_stay_inside_the_frame():
    seen = []

    class Spy:
        def recognize(self, rgb):
            seen.append(rgb.shape)
            return "x"

    read_region(Spy(), _img(0, (50, 100, 3)), (0, 0, 100, 50), readings=3)
    assert all(h > 0 and w > 0 and h <= 50 and w <= 100 for h, w, _ in seen)


def test_read_region_cuts_a_doubled_reading_down_to_the_good_copy():
    from lumi.languages import get_language

    def quality(text):
        return get_language("en").quality(text, [])

    good = "A war from which no lord arose."
    doubled = f"A war from whidtnalordaose {good}"
    engine = Engine([doubled, good, doubled])
    assert read_region(engine, _img(0, (100, 400, 3)), (50, 20, 350, 60), readings=3, quality=quality) == good
