

import sys
import types

import numpy as np
import pytest

from lumi.capture.grabber import Frame, WindowsGrabber


def test_opencv_stand_in_is_installed_only_when_opencv_is_missing(monkeypatch):
    import importlib.util
    import sys

    from lumi.capture import grabber

    monkeypatch.delitem(sys.modules, "cv2", raising=False)
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    grabber._stub_opencv_if_missing()
    assert sys.modules["cv2"].__name__ == "cv2"
    grabber._stub_opencv_if_missing()  # a second capture must not fail on the stand-in
    assert sys.modules["cv2"].__name__ == "cv2"
    monkeypatch.delitem(sys.modules, "cv2")


class _FakeCapture:
    """Stands in for ``windows_capture.WindowsCapture``: keeps the handlers so a test can fire them."""

    made: list["_FakeCapture"] = []

    def __init__(self, **options):
        _FakeCapture.made.append(self)

    def event(self, handler):
        setattr(self, handler.__name__, handler)
        return handler

    def start_free_threaded(self):
        return types.SimpleNamespace(stop=lambda: None)


@pytest.fixture
def fake_capture(monkeypatch):
    from lumi.capture import win32

    _FakeCapture.made = []
    monkeypatch.setitem(sys.modules, "windows_capture", types.SimpleNamespace(WindowsCapture=_FakeCapture))
    monkeypatch.setattr(win32, "ensure_dpi_aware", lambda: None)
    return _FakeCapture.made


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_a_source_that_closes_is_no_longer_captured(fake_capture):
    grabber = WindowsGrabber()
    grabber.start("monitor:1")
    grabber._frame = Frame(np.zeros((2, 2, 3), dtype=np.uint8), 0.0)
    fake_capture[0].on_closed()
    assert grabber.source_id is None and grabber.latest() is None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_a_late_close_of_the_previous_source_does_not_end_the_new_one(fake_capture):
    grabber = WindowsGrabber()
    grabber.start("monitor:1")
    grabber.start("monitor:2")
    fake_capture[0].on_closed()
    assert grabber.source_id == "monitor:2"
