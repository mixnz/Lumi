"""What the page's history is built from: each line's English, Vietnamese and audio, under one number."""

import time

import numpy as np

from lumi.events import AudioEvent, LineEvent, SubtitleEvent
from lumi.listen.base import RATE, Word
from lumi.listen.source import ListenSource
from lumi.pipeline import Pipeline
from lumi.speech.speech_queue import SpeechQueue


def until(condition):
    end = time.monotonic() + 3
    while not condition():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.01)


class Translator:
    def translate(self, text, recent):
        return "Xin chào."


class Synth:
    sample_rate = 100

    def synthesize(self, text, voice_key):
        return np.zeros(10, np.float32)


class Player:
    def play(self, audio, rate):
        pass


def test_one_number_from_the_english_to_the_audio():
    events = []
    speech = SpeechQueue(Synth(), Player(), "v", 0.1, 1.5, on_audio=lambda line: events.append(AudioEvent(line)))
    pipeline = Pipeline(Translator(), speech, events.append, glossary={}, context_lines=0)
    speech.start()
    pipeline.submit("Hello.", True, "audio")
    assert isinstance(events[0], LineEvent)  # at once, before anything is translated
    pipeline.start()
    until(lambda: len(events) == 3)
    pipeline.stop()
    speech.stop()
    first, subtitle, audio = events
    assert first.to_dict() == {"type": "line", "line": first.line, "english": "Hello."}
    assert isinstance(subtitle, SubtitleEvent) and subtitle.to_dict()["line"] == first.line
    assert audio.to_dict() == {"type": "audio", "line": first.line}


def test_the_sentence_being_heard_is_reported_before_it_is_sent():
    heard, sent = [], []

    class Recognizer:
        def recognize(self, samples):
            return [Word("Hello", 0.0, 0.2), Word("there.", 0.3, 0.5)]

    class Detector:
        def is_speech(self, block):
            return bool(np.any(block))

        def reset(self):
            pass

    class Capture:
        error = ""

        def start(self, pid, on_block):
            self.on_block = on_block

        def stop(self):
            pass

    capture = Capture()
    source = ListenSource(
        capture, lambda kind: (Recognizer(), Detector()), lambda text, speak, where: sent.append(text), lambda source_id: 1,
        check_s=0.05, hearing=heard.append,
    )
    source.start("window:7")
    try:
        capture.on_block(np.ones(RATE, np.float32))
        until(lambda: heard)
        assert heard == ["Hello there."] and sent == []
        capture.on_block(np.zeros(RATE, np.float32))
        until(lambda: sent)
        until(lambda: heard[-1] == "")  # the sentence moved to its own line
    finally:
        source.stop()
