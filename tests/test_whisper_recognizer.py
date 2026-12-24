from types import SimpleNamespace

import numpy as np

from lumi.listen.base import Word
from lumi.listen.whisper import WhisperRecognizer


class Model:
    def __init__(self, *texts):
        self.texts = texts
        self.options = None

    def transcribe(self, samples, **options):
        self.options = options
        words = [SimpleNamespace(word=text, start=i * 0.5, end=i * 0.5 + 0.4) for i, text in enumerate(self.texts)]
        return iter([SimpleNamespace(words=words)]), None


def recognize(*texts):
    return WhisperRecognizer(Model(*texts)).recognize(np.zeros(16000, np.float32))


def test_words_with_their_times():
    assert recognize(" Hello", " there.") == [Word("Hello", 0.0, 0.4), Word("there.", 0.5, 0.9)]


def test_dots_of_an_unfinished_phrase_do_not_end_a_sentence():
    assert [w.text for w in recognize(" kind", " of...", " so\u2026", " ...")] == ["kind", "of", "so"]


def test_english_with_word_times_and_no_retries():
    model = Model(" Hi.")
    WhisperRecognizer(model).recognize(np.zeros(16000, np.float32))
    assert model.options["language"] == "en"
    assert model.options["word_timestamps"] is True
    assert model.options["temperature"] == 0.0
    assert model.options["condition_on_previous_text"] is False


def test_silence_gives_no_words():
    class Silent:
        def transcribe(self, samples, **options):
            return iter([]), None

    assert WhisperRecognizer(Silent()).recognize(np.zeros(16000, np.float32)) == []
