"""Cheaper frames: a BGRA copy is kept and only what is read gets converted to RGB."""

import sys
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from lumi.capture.grabber import Frame, WindowsGrabber
from lumi.ocr.readings.reader import read_region, reading_area
from lumi.ocr.image.tracker import signature


def _bgra(height=60, width=90, seed=1):
    return np.random.default_rng(seed).integers(0, 256, (height, width, 4), dtype=np.uint8)


def test_a_bgra_frame_gives_the_same_rgb_as_converting_everything():
    bgra = _bgra()
    expected = bgra[:, :, 2::-1]
    frame = Frame.from_bgra(bgra, 0.0)
    assert (frame.width, frame.height) == (90, 60)
    crop = frame.rgb_of((5, 7, 45, 30))
    np.testing.assert_array_equal(crop, expected[7:30, 5:45])
    assert crop.flags.c_contiguous
    np.testing.assert_array_equal(frame.rgb, expected)
    assert frame.rgb is frame.rgb  # converted once


def test_an_rgb_frame_keeps_working():
    rgb = _bgra()[:, :, :3]
    frame = Frame(rgb, 0.0)
    assert (frame.width, frame.height) == (90, 60)
    assert frame.rgb is rgb
    np.testing.assert_array_equal(frame.rgb_of((1, 2, 11, 12)), rgb[2:12, 1:11])


def test_the_fingerprint_of_the_raw_channels_equals_the_rgb_one():
    bgra = _bgra(120, 400)
    frame = Frame.from_bgra(bgra, 0.0)
    rgb = bgra[:, :, 2::-1]
    expected = np.asarray(Image.fromarray(rgb.min(axis=2)).resize((128, 32), Image.BOX), dtype=np.int16)
    np.testing.assert_array_equal(signature(frame.channels[10:110, 20:380]), signature(rgb[10:110, 20:380]))
    np.testing.assert_array_equal(signature(frame.channels), expected)


class _Recorder:
    def __init__(self):
        self.seen = []

    def recognize(self, rgb):
        self.seen.append(rgb.copy())
        return f"reading number {len(self.seen)}"  # never agree: every shift is read


@pytest.mark.parametrize("box", [(20, 20, 60, 40), (0, 0, 40, 20), (50, 40, 90, 60), (0, 0, 90, 60), (3, 1, 88, 59)])
def test_reading_the_area_around_a_box_gives_the_engine_the_same_pixels(box):
    frame = Frame.from_bgra(_bgra(), 0.0)
    whole, part = _Recorder(), _Recorder()
    read_region(whole, frame.rgb, box, 5)
    area = reading_area(box, frame.width, frame.height)
    left, top = area[0], area[1]
    read_region(part, frame.rgb_of(area), (box[0] - left, box[1] - top, box[2] - left, box[3] - top), 5)
    assert len(whole.seen) == len(part.seen) == 5
    for expected, got in zip(whole.seen, part.seen):
        np.testing.assert_array_equal(got, expected)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_a_stored_frame_survives_the_reuse_of_the_capture_buffer():
    buffer = _bgra(6, 8)
    expected = buffer[:, :, 2::-1].copy()
    grabber = WindowsGrabber()
    grabber._store(grabber._generation, "monitor", 1, SimpleNamespace(frame_buffer=buffer))
    buffer[:] = 0
    np.testing.assert_array_equal(grabber.latest().rgb, expected)
