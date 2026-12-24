import threading
import time

import numpy as np
import pytest

from lumi.listen.base import RATE, CaptureError, Word
from lumi.listen.model_files import ListenUnavailableError
from lumi.listen.source import AUDIO_SOURCE, ListenError, ListenSource


class FakeCapture:
    def __init__(self):
        self.error = ""
        self.pid = None
        self.on_block = None
        self.refusal = None

    def start(self, pid, on_block):
        if self.refusal:
            raise CaptureError(self.refusal)
        self.pid, self.on_block, self.error = pid, on_block, ""

    def stop(self):
        self.on_block = None

    def play(self, audio):
        for start in range(0, audio.size, RATE // 10):
            self.on_block(audio[start : start + RATE // 10])


class Recognizer:
    def __init__(self):
        self.calls = 0
        self.fail = False
        self.gate = threading.Event()
        self.gate.set()

    def recognize(self, samples):
        self.calls += 1
        self.gate.wait(5)
        if self.fail:
            raise RuntimeError("model broke")
        return [Word("Hello", 0.0, 0.2), Word("there.", 0.3, 0.5)]


class Detector:
    def is_speech(self, samples):
        return bool(np.any(samples))

    def reset(self):
        pass


SENTENCE = np.concatenate([np.ones(RATE // 2, np.float32), np.zeros(RATE, np.float32)])


def until(condition, seconds=3.0):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.01)


@pytest.fixture
def rig():
    class Rig:
        capture = FakeCapture()
        recognizer = Recognizer()
        sent = []
        window_pid = 42

    rig = Rig()
    rig.sent = []
    rig.source = ListenSource(
        rig.capture,
        lambda: (rig.recognizer, Detector()),
        lambda text, speak, source: rig.sent.append((text, speak, source)),
        lambda source_id: rig.window_pid,
        check_s=0.05,
    )
    yield rig
    rig.recognizer.gate.set()
    rig.source.stop()


def test_sentences_are_submitted(rig):
    rig.source.start("window:7")
    assert rig.capture.pid == 42
    assert rig.source.status() == {"watching": True, "error": None}
    rig.capture.play(SENTENCE)
    until(lambda: rig.sent)
    assert rig.sent == [("Hello there.", True, AUDIO_SOURCE)]
    rig.source.stop()
    assert rig.source.status() == {"watching": False, "error": None}


def test_monitor_source_is_refused(rig):
    with pytest.raises(ListenError, match="cửa sổ"):
        rig.source.start("monitor:1")
    assert rig.source.status()["watching"] is False


def test_nothing_picked_is_refused(rig):
    with pytest.raises(ListenError, match="cửa sổ"):
        rig.source.start(None)


def test_missing_window_is_refused_and_closed_window_reports_error(rig):
    rig.window_pid = None
    with pytest.raises(ListenError, match="đã đóng"):
        rig.source.start("window:7")
    assert "đã đóng" in rig.source.status()["error"]
    rig.window_pid = 42
    rig.source.start("window:7")
    rig.window_pid = None
    until(lambda: not rig.source.status()["watching"])
    assert "đã đóng" in rig.source.status()["error"]
    assert rig.capture.on_block is None  # the capture was stopped


def test_capture_that_stops_by_itself_is_reported(rig):
    rig.source.start("window:7")
    rig.capture.error = "device lost"
    until(lambda: not rig.source.status()["watching"])
    assert "device lost" in rig.source.status()["error"]


def test_refused_capture_and_missing_component_are_reported(rig):
    rig.capture.refusal = "access denied"
    with pytest.raises(ListenError, match="access denied"):
        rig.source.start("window:7")

    def missing():
        raise ListenUnavailableError("Chưa cài")

    source = ListenSource(FakeCapture(), missing, lambda *line: None, lambda source_id: 1)
    with pytest.raises(ListenError, match="Chưa cài"):
        source.start("window:7")


def test_reset_drops_waiting_audio_and_buffer(rig):
    rig.source.start("window:7")
    rig.recognizer.gate.clear()
    rig.capture.play(SENTENCE)
    until(lambda: rig.recognizer.calls)
    rig.capture.play(SENTENCE)
    rig.source.reset()
    rig.recognizer.gate.set()
    time.sleep(0.2)
    assert rig.sent == []
    assert rig.source.waiting_seconds == 0
    rig.capture.play(SENTENCE)
    until(lambda: rig.sent)
    assert len(rig.sent) == 1


def test_waiting_audio_is_capped_at_30_seconds(rig):
    rig.source.start("window:7")
    rig.recognizer.gate.clear()
    rig.capture.play(SENTENCE)
    until(lambda: rig.recognizer.calls)
    rig.capture.play(np.ones(60 * RATE, np.float32))
    assert 29 <= rig.source.waiting_seconds <= 30


def test_recognizer_error_is_reported_and_thread_survives(rig):
    rig.source.start("window:7")
    rig.recognizer.fail = True
    rig.capture.play(SENTENCE)
    until(lambda: rig.source.status()["error"])
    assert rig.source.status()["watching"] is True
    assert rig.sent == []
    rig.recognizer.fail = False
    rig.capture.play(SENTENCE)
    until(lambda: rig.sent)
    assert rig.source.status()["error"] is None
