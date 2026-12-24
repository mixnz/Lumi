import logging

import numpy as np
import pytest

from lumi import timing
from lumi.listen.base import RATE, Word
from lumi.listen.segmenter import Segmenter
from lumi.pipeline import Pipeline
from lumi.speech.speech_queue import SKIPPED, SpeechQueue
from lumi.translate.translator import TranslationError


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock(monkeypatch, caplog):
    fake = Clock()
    monkeypatch.setattr(timing, "clock", fake)
    caplog.set_level(logging.INFO, logger="lumi.timing")
    return fake


def logged(caplog):
    return [record.getMessage() for record in caplog.records if record.name == "lumi.timing"]


class Translator:
    def __init__(self, clock, fail=False):
        self.clock, self.fail = clock, fail

    def translate(self, text, recent):
        self.clock.now += 1.2
        if self.fail:
            raise TranslationError("quota")
        return "Xin chào."


class Synth:
    sample_rate = 100

    def __init__(self, clock):
        self.clock = clock

    def synthesize(self, text, voice_key):
        self.clock.now += 0.7
        return np.zeros(230, np.float32)


class Player:
    def play(self, audio, rate):
        pass


def run_line(clock, fail=False, max_waiting=None):
    speech = SpeechQueue(Synth(clock), Player(), "v", 0.1, 1.5)
    speech.max_waiting = max_waiting
    pipeline = Pipeline(Translator(clock, fail), speech, lambda event: None, glossary={}, context_lines=0)
    speech.start()
    pipeline.submit("Hello there.", True, "audio")
    clock.now += 0.5  # waiting for the translator
    pipeline.start()
    pipeline.stop()
    deadline = 200
    while speech.waiting and deadline:
        deadline -= 1
        __import__("time").sleep(0.01)
    speech.stop()


def test_every_step_from_english_to_audio_is_timed(clock, caplog):
    run_line(clock)
    lines = logged(caplog)
    number = lines[0].split()[0]
    assert all(line.startswith(number + " ") for line in lines)
    text = "\n".join(lines)
    assert 'received from audio: "Hello there."' in text
    assert "translating after waiting 0.50s" in text
    assert 'translated in 1.20s: "Xin chào."' in text
    assert "making the voice after waiting 0.00s" in text
    assert "AUDIO READY 2.40s after the English = wait 0.50 + translate 1.20 + queue 0.00 + voice 0.70 (2.3s of audio)" in text
    assert "playing" in text and "finished playing" in text


def test_a_failed_translation_and_a_skipped_line_are_logged(clock, caplog):
    run_line(clock, fail=True)
    assert any("translation failed after 1.20s: quota" in line for line in logged(caplog))
    caplog.clear()
    run_line(clock, max_waiting=0)
    assert any(f"not spoken: {SKIPPED}" in line for line in logged(caplog))


def test_each_recognition_and_each_sent_line_are_logged(clock, caplog):
    class Recognizer:
        def recognize(self, samples):
            clock.now += 0.4
            return [Word("Hello", 0.1, 0.3), Word("there.", 0.4, 0.6)]

    class Detector:
        def is_speech(self, block):
            return bool(np.any(block))

        def reset(self):
            pass

    segmenter = Segmenter(Recognizer(), Detector())
    segmenter.feed(np.ones(RATE, np.float32))
    segmenter.feed(np.zeros(RATE, np.float32))
    text = "\n".join(logged(caplog))
    assert "heard 1.00s of audio in 0.40s: \"Hello there.\"" in text
    # the last word ended at 0.6 s of 1.6 s heard, and recognizing took another 0.4 s
    assert "sent \"Hello there.\" 1.40s after its last word (pause)" in text


def test_the_file_is_written_only_while_switched_on(tmp_path):
    path = tmp_path / "timing.log"
    timing.write_timing_to(path)
    timing.TIMING.info("one")
    timing.write_timing_to(None)
    timing.TIMING.info("two")
    text = path.read_text(encoding="utf-8")
    assert "one" in text and "two" not in text
