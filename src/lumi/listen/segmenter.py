"""Cut a live stream of speech into sentences worth translating.

The recognizer only reads whole pieces of audio, so the growing buffer is recognized again
and again, and a part is sent once it came out the same twice.
"""

import re

import numpy as np

from lumi import timing

from .base import RATE, SpeechRecognizer, VoiceDetector, Word

_BLOCK = RATE // 10
_END = re.compile(r"[.?!]$")
_LEAD = 0.04  # seconds kept before the first word that stays in the buffer
_WORDS_BEFORE_COMMA = 3
_WORDS_AFTER_COMMA = 2


def _plain(words: list[Word]) -> str:
    """The words without punctuation and case, which flip between runs."""
    return "".join(re.sub(r"[^a-z0-9']", "", word.text.lower()) + " " for word in words)


def _sentences(words: list[Word]) -> list[list[Word]]:
    groups: list[list[Word]] = [[]]
    for word in words:
        groups[-1].append(word)
        if _END.search(word.text):
            groups.append([])
    return [group for group in groups if group]


def _text(words: list[Word]) -> str:
    return " ".join(word.text for word in words)


def _last_comma(words: list[Word], before: int) -> int:
    """How many words the part up to the last usable comma holds; 0 without one."""
    for index in range(len(words) - 1 - _WORDS_AFTER_COMMA, before - 2, -1):
        if words[index].text.endswith(","):
            return index + 1
    return 0


class Segmenter:
    def __init__(
        self,
        recognizer: SpeechRecognizer,
        detector: VoiceDetector,
        step_s: float = 1.0,
        silence_s: float = 0.6,
        soft_s: float = 5.0,
        force_s: float = 10.0,
    ):
        self._recognizer = recognizer
        self._detector = detector
        self._step = round(step_s * RATE)
        self._silence = round(silence_s * RATE)
        self._soft = round(soft_s * RATE)
        self._force = round(force_s * RATE)
        self.reset()

    @property
    def step_s(self) -> float:
        return self._step / RATE

    @step_s.setter
    def step_s(self, seconds: float) -> None:
        self._step = round(seconds * RATE)

    @property
    def partial(self) -> str:
        """The words heard so far that are not part of a sent line yet."""
        return self._partial

    def reset(self) -> None:
        """Forget everything heard so far."""
        self._detector.reset()
        self._pending = np.zeros(0, np.float32)  # less than a block
        self._buffer = np.zeros(0, np.float32)  # not sent yet
        self._time = 0  # samples processed
        self._next = self._step  # when to recognize again
        self._quiet = 0  # samples since speech
        self._heard = False
        self._holding = False  # an unfinished line was already looked at in this pause
        self._previous: list[Word] = []
        self._partial = ""

    def feed(self, samples: np.ndarray) -> list[str]:
        """Take the next audio and return the lines that are ready.

        A long piece (audio that piled up while the recognizer was busy) is recognized once,
        apart from the pauses inside it.
        """
        self._pending = np.concatenate([self._pending, samples])
        lines: list[str] = []
        while self._pending.size >= _BLOCK:
            block, self._pending = self._pending[:_BLOCK], self._pending[_BLOCK:]
            self._hear(block, lines)
        if self._heard and self._quiet < self._silence and self._time >= self._next:
            self._recognize(lines)
        return lines

    def _hear(self, block: np.ndarray, lines: list[str]) -> None:
        self._time += block.size
        self._buffer = np.concatenate([self._buffer, block])
        speaking = self._detector.is_speech(block)
        self._quiet = 0 if speaking else self._quiet + block.size
        self._heard = self._heard or speaking
        if not self._heard:
            self._buffer = self._buffer[-RATE // 2 :]  # keep a little lead-in
            self._next = self._time + self._step // 2
        elif self._quiet < self._silence:
            self._holding = False
        elif not self._holding or self._quiet >= 2 * self._silence:
            self._recognize(lines)

    def _recognize(self, lines: list[str]) -> None:
        self._next = self._time + self._step
        heard = self._buffer.size / RATE
        began = timing.clock()
        words = self._recognizer.recognize(self._buffer)
        took = timing.clock() - began
        timing.TIMING.info('heard %.2fs of audio in %.2fs: "%s"', heard, took, _text(words))
        before = len(lines)
        groups = _sentences(words)
        closing = self._quiet >= self._silence
        if closing and words and not _END.search(words[-1].text) and self._quiet < 2 * self._silence:
            closing = False  # probably a short pause inside a sentence: wait longer
            self._holding = True
        if closing:
            lines.extend(_text(group) for group in groups)
            self._log_sent(words, lines[before:], heard + took, "pause")
            self._buffer = self._buffer[:0]
            self._previous = []
            self._partial = ""
            self._heard = self._holding = False
            return
        cut = self._cut(words, groups, lines)
        why = "10s limit" if heard >= self._force / RATE else "sentence or comma, same twice"
        self._log_sent(words, lines[before:], heard + took, why)
        self._partial = _text(words[cut:]) if self._buffer.size else ""
        if cut:
            self._buffer = self._buffer[max(0, int((words[cut].start - _LEAD) * RATE)) :]
            self._previous = []
        else:
            self._previous = words

    def _log_sent(self, words: list[Word], sent: list[str], until: float, why: str) -> None:
        """``until``: seconds of the buffer heard by now, the recognizing included."""
        count = 0
        for line in sent:
            count = min(len(words), count + len(line.split()))
            timing.TIMING.info('sent "%s" %.2fs after its last word (%s)', line, until - words[count - 1].end, why)

    def _cut(self, words: list[Word], groups: list[list[Word]], lines: list[str]) -> int:
        """Send what is ready while speech goes on; the number of words that leave the buffer."""
        before = _plain(self._previous)
        age = self._buffer.size
        if len(groups) > 1 and before.startswith(_plain(groups[0])):
            lines.append(_text(groups[0]))
            return len(groups[0])
        if age >= self._force:
            if len(groups) > 1:  # whole sentences first, never cut inside one
                lines.extend(_text(group) for group in groups[:-1])
                return len(words) - len(groups[-1])
            comma = _last_comma(words, 1)
            cut = comma or len(words) - _WORDS_AFTER_COMMA
            if cut > 0:
                lines.append(_text(words[:cut]))
                return cut
            lines.extend(_text(group) for group in groups)  # a word or two: nothing to keep
            self._buffer = self._buffer[:0]
            return 0
        if age >= self._soft:
            comma = _last_comma(words, _WORDS_BEFORE_COMMA)
            if comma and before.startswith(_plain(words[:comma])):
                lines.append(_text(words[:comma]))
                return comma
        return 0
