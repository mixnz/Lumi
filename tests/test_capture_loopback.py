import os
import sys

import numpy as np
import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows audio capture")

if sys.platform == "win32":
    from lumi.listen import loopback_windows
    from lumi.screen import win32


def test_start_failure_raises_capture_error(monkeypatch):
    def refuse(pid):
        raise OSError("access denied")

    monkeypatch.setattr(loopback_windows, "_activate", refuse)
    capture = loopback_windows.LoopbackCapture()
    with pytest.raises(loopback_windows.CaptureError, match="access denied"):
        capture.start(1234, lambda block: None)
    capture.stop()


def test_stop_twice_and_without_start_is_safe():
    capture = loopback_windows.LoopbackCapture()
    capture.stop()
    capture.stop()
    assert capture.error == ""


def test_silent_packet_becomes_zeros():
    block = loopback_windows._block(None, 4, loopback_windows.SILENT)
    assert block.dtype == np.float32 and block.tolist() == [0, 0, 0, 0]


def test_packet_is_copied():
    data = np.array([0.5, -0.5], np.float32)
    block = loopback_windows._block(data.ctypes.data, 2, 0)
    data[0] = 0
    assert block.tolist() == [0.5, -0.5]


def test_window_pid():
    assert win32.window_pid(0) is None
    desktop = win32.user32.GetDesktopWindow()
    assert win32.window_pid(desktop) not in (None, 0, os.getpid())
