"""Text that fades in over a still picture is read once it is fully shown."""

import numpy as np

from lumi.ocr.image.tracker import RegionTracker

TICK = 0.1


def _text_frame(visibility: float) -> np.ndarray:
    """A dark still picture with a block of "text" shown at ``visibility`` (0..1)."""
    frame = np.full((64, 256, 3), 20, np.uint8)
    frame[24:40, 40:216] = int(20 + 215 * visibility)
    return frame


def _reads(tracker: RegionTracker, fade_s: float, total_s: float) -> list[float]:
    """The visibility of the text at every read of a fade-in that lasts ``fade_s``."""
    tracker.update(_text_frame(0.0), 0.0)
    seen = []
    for step in range(1, int(total_s / TICK)):
        now = step * TICK
        visibility = min(now / fade_s, 1.0)
        if tracker.update(_text_frame(visibility), now):
            seen.append(visibility)
    return seen


def test_a_slow_fade_in_is_not_read_before_the_text_is_fully_shown():
    assert _reads(RegionTracker(stable_s=0.35), fade_s=1.4, total_s=4.0) == [1.0]


def test_a_fade_longer_than_the_max_wait_ends_with_a_read_of_the_full_text():
    seen = _reads(RegionTracker(stable_s=0.35, max_wait_s=1.5), fade_s=1.7, total_s=5.0)
    assert seen[-1] == 1.0 and len(seen) == 2  # one forced read on the way, one of the finished line


def test_faint_noise_on_a_still_picture_does_not_delay_the_read():
    noise = np.random.default_rng(0)
    tracker = RegionTracker(stable_s=0.35)
    fired = []
    for step in range(20):
        frame = np.clip(_text_frame(1.0).astype(int) + noise.integers(-4, 5, (64, 256, 1)), 0, 255).astype(np.uint8)
        if tracker.update(frame, step * TICK):
            fired.append(step * TICK)
    assert len(fired) == 1 and fired[0] <= 0.5
