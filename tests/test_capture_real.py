"""Real capture on this PC. Run with: pytest -m slow"""

import sys
import time

import pytest

from lumi.capture.grabber import CaptureError, WindowsGrabber
from lumi.capture.sources import WindowsSourceLister

pytestmark = [pytest.mark.slow, pytest.mark.skipif(sys.platform != "win32", reason="Windows only")]


def wait_for_frame(grabber, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        frame = grabber.latest()
        if frame is not None:
            return frame
        time.sleep(0.05)
    return None


def test_monitor_one_is_listed_and_delivers_a_frame():
    sources = WindowsSourceLister().list_sources()
    monitor = next(s for s in sources if s.id == "monitor:1")
    assert monitor.width > 0 and monitor.height > 0
    grabber = WindowsGrabber()
    try:
        grabber.start("monitor:1")
        frame = wait_for_frame(grabber)
        assert frame is not None
        assert frame.rgb.shape == (monitor.height, monitor.width, 3)
        assert grabber.source_id == "monitor:1"
    finally:
        grabber.stop()
    assert grabber.latest() is None


def test_window_frame_is_cropped_to_the_client_area():
    tk = pytest.importorskip("tkinter")
    root = tk.Tk()
    try:
        root.geometry("640x360+120+120")
        tk.Label(root, text="capture test", font=("Arial", 30)).pack(expand=True)
        root.update()
        hwnd = int(root.frame(), 16)
        grabber = WindowsGrabber()
        try:
            grabber.start(f"window:{hwnd}")
            deadline = time.monotonic() + 5
            frame = None
            while time.monotonic() < deadline and frame is None:
                root.update()
                frame = grabber.latest()
                time.sleep(0.02)
            assert frame is not None
            # tkinter's geometry is in the same (DPI-aware) pixels once the process is aware.
            assert frame.rgb.shape[2] == 3
            assert frame.rgb.shape[0] < 360 + 80 and frame.rgb.shape[1] < 640 + 20
            assert frame.rgb.shape[0] >= 300 and frame.rgb.shape[1] >= 600
        finally:
            grabber.stop()
    finally:
        root.destroy()


def test_unknown_or_closed_sources_raise_capture_error():
    grabber = WindowsGrabber()
    with pytest.raises(CaptureError):
        grabber.start("banana")
    with pytest.raises(CaptureError):
        grabber.start("window:1")  # no such window


def test_closing_the_captured_window_ends_the_capture():
    tk = pytest.importorskip("tkinter")
    root = tk.Tk()
    grabber = WindowsGrabber()
    try:
        root.geometry("640x360+120+120")
        root.update()
        grabber.start(f"window:{int(root.frame(), 16)}")
        root.update()
        root.destroy()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and grabber.source_id is not None:
            time.sleep(0.05)
        assert grabber.source_id is None
        assert grabber.latest() is None
    finally:
        grabber.stop()
