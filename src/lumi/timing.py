"""How long each step takes, from speech heard to the voice played: ``data/timing.log``."""

import itertools
import logging
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

TIMING = logging.getLogger("lumi.timing")
MAX_BYTES = 5_000_000  # one older file is kept beside the current one
clock = time.monotonic
_numbers = itertools.count(1)
_current: logging.Handler | None = None


def write_timing_to(path: Path | None) -> None:
    """Write the times to ``path``, or stop (None)."""
    global _current
    if _current is not None:
        TIMING.removeHandler(_current)
        _current.close()
        _current = None
    TIMING.propagate = path is None  # not into the console window as well
    TIMING.setLevel(logging.NOTSET if path is None else logging.INFO)
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        _current = RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=1, encoding="utf-8")
        _current.setFormatter(logging.Formatter("%(asctime)s.%(msecs)03d %(message)s", "%H:%M:%S"))
        TIMING.addHandler(_current)


class Trace:
    """One line of text on its way to the voice. Each step logs how long it took."""

    def __init__(self, english: str, source: str | None) -> None:
        self.number = next(_numbers)
        self.received = self._last = clock()
        self.waited = self.translated_in = self.queued = 0.0
        self.log(f'received from {source or "screen"}: "{english}"')

    def log(self, text: str) -> None:
        TIMING.info("#%d %s", self.number, text)

    def _step(self) -> float:
        now = clock()
        took, self._last = now - self._last, now
        return took

    def translating(self, waiting: int) -> None:
        self.waited = self._step()
        self.log(f"translating after waiting {self.waited:.2f}s ({waiting} more lines waiting)")

    def translated(self, vietnamese: str) -> None:
        self.translated_in = self._step()
        self.log(f'translated in {self.translated_in:.2f}s: "{vietnamese}"')

    def translation_failed(self, error: str) -> None:
        self.log(f"translation failed after {self._step():.2f}s: {error}")

    def making_voice(self, waiting: int) -> None:
        self.queued = self._step()
        self.log(f"making the voice after waiting {self.queued:.2f}s ({waiting} lines not yet played)")

    def audio_ready(self, seconds: float) -> None:
        made = self._step()
        self.log(
            f"AUDIO READY {self._last - self.received:.2f}s after the English = wait {self.waited:.2f}"
            f" + translate {self.translated_in:.2f} + queue {self.queued:.2f} + voice {made:.2f} ({seconds:.1f}s of audio)"
        )

    def playing(self, waiting: int, speed: float) -> None:
        self.log(
            f"playing after waiting {self._step():.2f}s for the line before, {self._last - self.received:.2f}s"
            f" after the English, speed {speed:.2f}, {waiting} lines waiting"
        )

    def finished(self) -> None:
        self.log(f"finished playing, {clock() - self.received:.2f}s after the English")


class Traced(str):
    """A line to speak that remembers its ``Trace``; everywhere else it is just the text."""

    trace: Trace

    def __new__(cls, text: str, trace: Trace) -> "Traced":
        line = super().__new__(cls, text)
        line.trace = trace
        return line
