import numpy as np
import pytest
from PIL import Image

from lumi.capture.grabber import CaptureError, ImageFileGrabber
from lumi.capture.sources import SourceInfo, parse_source_id


@pytest.mark.parametrize(
    "source_id, expected",
    [("monitor:1", ("monitor", 1)), ("monitor:12", ("monitor", 12)), ("window:132668", ("window", 132668))],
)
def test_parse_source_id(source_id, expected):
    assert parse_source_id(source_id) == expected


@pytest.mark.parametrize("bad", ["", "monitor", "monitor:", "monitor:0", "monitor:-1", "screen:1", "window:abc", "window:1:2"])
def test_parse_source_id_rejects_malformed_ids(bad):
    with pytest.raises(ValueError):
        parse_source_id(bad)


def test_source_info_to_dict():
    info = SourceInfo("monitor:1", "monitor", "Screen 1", 3840, 2160)
    assert info.to_dict() == {"id": "monitor:1", "kind": "monitor", "title": "Screen 1", "width": 3840, "height": 2160, "minimized": False}


def test_image_file_grabber_serves_the_image_as_rgb(tmp_path):
    path = tmp_path / "frame.png"
    Image.fromarray(np.full((20, 30, 4), 200, dtype=np.uint8)).save(path)  # RGBA input
    grabber = ImageFileGrabber({"monitor:1": path})
    assert grabber.latest() is None and grabber.source_id is None
    grabber.start("monitor:1")
    frame = grabber.latest()
    assert frame.rgb.shape == (20, 30, 3) and frame.rgb.dtype == np.uint8
    assert grabber.source_id == "monitor:1"
    grabber.stop()
    assert grabber.latest() is None and grabber.source_id is None


def test_image_file_grabber_rejects_unknown_sources(tmp_path):
    with pytest.raises(CaptureError):
        ImageFileGrabber({}).start("monitor:9")


@pytest.mark.skipif(__import__("sys").platform != "win32", reason="Windows only")
def test_a_bad_frame_does_not_break_the_grabber():
    from types import SimpleNamespace

    from lumi.capture.grabber import WindowsGrabber

    grabber = WindowsGrabber()
    grabber._store(grabber._generation, "monitor", 1, SimpleNamespace(frame_buffer=None))  # must not raise
    assert grabber.latest() is None
    good = SimpleNamespace(frame_buffer=np.zeros((6, 8, 4), dtype=np.uint8))
    grabber._store(grabber._generation, "monitor", 1, good)
    assert grabber.latest().rgb.shape == (6, 8, 3)


def test_minimized_flag_is_reported():
    assert SourceInfo("window:5", "window", "App", 800, 600, True).to_dict()["minimized"] is True
