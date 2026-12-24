import numpy as np

from lumi.listen.base import RATE, Word
from lumi.listen.segmenter import Segmenter


def words(text):
    return [Word(token, i * 0.3, i * 0.3 + 0.2) for i, token in enumerate(text.split())]


class FakeRecognizer:
    """Returns the scripted results one per call, repeating the last ones in ``loop``."""

    def __init__(self, *results, loop=False):
        self.results = [words(r) for r in results]
        self.loop = loop
        self.lengths = []

    def recognize(self, samples):
        index = len(self.lengths)
        self.lengths.append(samples.size)
        if not self.results:
            return []
        if self.loop:
            return self.results[index % len(self.results)]
        return self.results[min(index, len(self.results) - 1)]


class FakeDetector:
    def is_speech(self, samples):
        return bool(np.any(samples))

    def reset(self):
        pass


def speech(seconds):
    return np.ones(round(seconds * RATE), np.float32)


def quiet(seconds):
    return np.zeros(round(seconds * RATE), np.float32)


def make(*results, **options):
    recognizer = FakeRecognizer(*results, **options)
    return Segmenter(recognizer, FakeDetector()), recognizer


def play(segmenter, audio):
    """Feed like a capture does: small blocks."""
    sent = []
    for start in range(0, audio.size, RATE // 10):
        sent += segmenter.feed(audio[start : start + RATE // 10])
    return sent


def test_no_speech_never_calls_recognizer():
    segmenter, recognizer = make("Ghost words.")
    assert play(segmenter, quiet(60)) == []
    assert recognizer.lengths == []
    play(segmenter, speech(1.0))
    assert recognizer.lengths[0] <= 1.6 * RATE  # only a short lead-in of the silence was kept


def test_sentence_sent_once_when_stable_and_followed():
    segmenter, _ = make("Take this key.", "Take this key. Then", "Then go")
    assert play(segmenter, speech(4)) == ["Take this key."]


def test_unstable_sentence_waits():
    segmenter, _ = make("Take this tea. Then", "Take this key. Then", "Take the key. Then")
    assert play(segmenter, speech(3)) == []


def test_punctuation_change_still_counts_as_stable():
    segmenter, _ = make("take this key? Then", "Take this key. Then", "Then go")
    assert play(segmenter, speech(2)) == ["Take this key."]


def test_silence_closes_and_sends_all():
    segmenter, _ = make("Hello there.")
    assert play(segmenter, np.concatenate([speech(1), quiet(0.7)])) == ["Hello there."]
    assert play(segmenter, quiet(5)) == []


def test_unfinished_line_waits_double_silence():
    segmenter, _ = make("Hello there")
    assert play(segmenter, np.concatenate([speech(1), quiet(0.9)])) == []
    assert play(segmenter, quiet(0.4)) == ["Hello there"]


def test_pause_is_looked_at_once():
    segmenter, recognizer = make("Hello there")
    play(segmenter, np.concatenate([speech(0.3), quiet(0.8)]))
    assert len(recognizer.lengths) == 1


def test_long_buffer_cut_at_stable_comma():
    segmenter, _ = make("So I had wanted this, but I was poor")
    assert play(segmenter, speech(4.5)) == []
    assert play(segmenter, speech(1.0)) == ["So I had wanted this,"]


def test_comma_cut_waits_until_the_part_is_stable():
    segmenter, _ = make("So I had wanted this, but I", "So I had wanted these, but I", loop=True)
    assert play(segmenter, speech(8)) == []


def test_comma_cut_needs_three_words_before():
    segmenter, _ = make("Yes, I had wanted this for a while")
    assert play(segmenter, speech(8)) == []


def test_forced_cut_keeps_sentences_whole():
    segmenter, _ = make("Go north now. Then", "Go south now. Then", loop=True)
    assert play(segmenter, speech(10)) == ["Go south now."]


def test_forced_cut_single_sentence_at_last_comma():
    segmenter, _ = make("one two three four, five six seven", "one two tree four, five six seven", loop=True)
    assert play(segmenter, speech(10)) == ["one two tree four,"]


def test_forced_cut_without_words_drops_buffer():
    segmenter, recognizer = make()
    assert play(segmenter, speech(12)) == []
    assert recognizer.lengths[-1] <= 2 * RATE


def test_a_long_chunk_is_recognized_once():
    segmenter, recognizer = make("still talking")
    segmenter.feed(speech(6))
    assert len(recognizer.lengths) == 1


def test_a_pause_inside_a_long_chunk_is_still_seen():
    segmenter, _ = make("First one.", "Second")
    assert segmenter.feed(np.concatenate([speech(1), quiet(2), speech(0.5)])) == ["First one."]


def test_reset_forgets_buffer():
    segmenter, recognizer = make("Take this key.", "Take this key. Then")
    play(segmenter, speech(1.5))
    segmenter.reset()
    assert play(segmenter, speech(1.0)) == []
    assert recognizer.lengths[-1] == RATE


def test_partial_is_what_is_heard_and_not_sent_yet():
    segmenter, _ = make("Take this", "Take this key.", "Take this key. Then", "Then go")
    play(segmenter, speech(1.0))
    assert segmenter.partial == "Take this"
    play(segmenter, speech(2.0))
    assert segmenter.partial == "Then"  # the finished sentence left
    play(segmenter, quiet(2.0))
    assert segmenter.partial == ""


def test_step_can_be_shortened_while_running():
    segmenter, recognizer = make("Hello")
    segmenter.step_s = 0.5
    play(segmenter, speech(2.0))
    assert len(recognizer.lengths) >= 3
