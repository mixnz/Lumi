"""Speak Vietnamese lines one after another, never cutting a line that is playing.

When lines pile up, the next lines are spoken faster (up to a cap) so the speech catches up.
One thread synthesizes the next line while another plays the current one (one line of
lookahead), so there is no gap between lines.
"""

import logging
import queue
import threading
from collections.abc import Callable
from typing import Protocol

import numpy as np

from lumi.speech.audio_speed import change_speed
from lumi.speech.ducking import Ducker, NullDucker
from lumi.events import SpeechStatus

logger = logging.getLogger(__name__)

STOPPED = "The speech engine was changed or stopped before this line was spoken."
SKIPPED = "Bỏ qua không đọc để theo kịp video."
BACKLOG_LINES = 3  # lines that may wait when a profile skips old ones


class Synthesizer(Protocol):
    sample_rate: int

    def synthesize(self, text: str, voice_key: str) -> np.ndarray:
        """Return mono float audio at ``sample_rate``; raise on failure."""
        ...


class AudioPlayer(Protocol):
    def play(self, audio: np.ndarray, sample_rate: int) -> None:
        """Play ``audio`` and return when it has finished."""
        ...


def _trace(text: str):
    """The ``Trace`` of a line queued as ``Traced``, else None."""
    return getattr(text, "trace", None)


def speed_for_waiting(waiting: int, step: float, cap: float) -> float:
    """Speed for a line that starts while ``waiting`` more lines are queued behind it.

    0 or 1 waiting: normal speed. Each further waiting line adds ``step``, up to ``cap``.
    """
    return min(cap, 1.0 + step * max(0, waiting - 1))


class SpeechQueue:
    def __init__(
        self,
        synthesizer: Synthesizer,
        player: AudioPlayer,
        voice_key: str,
        speed_step: float,
        speed_cap: float,
        stretch: Callable[[np.ndarray, int, float], np.ndarray] = change_speed,
        on_status: Callable[[SpeechStatus], None] = lambda status: None,
        on_skipped: Callable[[str, str], None] = lambda text, error: None,
        ducker: Ducker | None = None,
        on_line: Callable[[str, str, float], None] = lambda text, state, seconds: None,
        on_audio: Callable[[int], None] = lambda line: None,
    ) -> None:
        """``on_line(text, "started", seconds)`` when a line starts playing (``seconds`` long) and
        ``on_line(text, "finished", 0)`` when it ends; a line that cannot be spoken goes to ``on_skipped``."""
        self._on_line = on_line
        self._on_audio = on_audio  # the voice of the numbered line is made
        self.max_waiting: int | None = None  # more waiting lines than this: the oldest are not spoken
        self._synth = synthesizer
        self._player = player
        self.voice_key = voice_key
        self._step = speed_step
        self._cap = speed_cap
        self._stretch = stretch
        self._on_status = on_status
        self._on_skipped = on_skipped
        self._ducker = ducker or NullDucker()
        # Each line carries the generation it was queued in; ``clear`` starts a new one.
        self._lines: queue.Queue[tuple[int, str] | None] = queue.Queue()
        self._ready: queue.Queue[tuple[int, str, np.ndarray | None, int] | None] = queue.Queue(maxsize=1)
        self._generation = 0
        self._lock = threading.Lock()
        self._pending = 0  # lines enqueued whose playback has not started yet
        self._playing = False
        self._stopping = threading.Event()
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        self._threads = [
            threading.Thread(target=self._synth_loop, name="lumi-speech-synth", daemon=True),
            threading.Thread(target=self._play_loop, name="lumi-speech-play", daemon=True),
        ]
        for thread in self._threads:
            thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        """Finish the line being played, report the waiting ones as skipped, then stop."""
        self._stopping.set()
        self._lines.put(None)
        for thread in self._threads:
            thread.join(timeout)

    def enqueue(self, text: str) -> None:
        with self._lock:
            self._pending += 1
            self._lines.put((self._generation, text))

    def clear(self) -> None:
        """Drop the waiting lines without reporting them; the line being played is finished."""
        with self._lock:
            self._generation += 1

    @property
    def waiting(self) -> int:
        with self._lock:
            return self._pending

    def _synth_loop(self) -> None:
        while True:
            item = self._lines.get()
            if item is None:
                self._ready.put(None)
                return
            generation, text = item
            if generation != self._generation:
                self._ready.put((generation, text, None, 0))  # dropped: the play thread settles the count
                continue
            if self._stopping.is_set():
                self._skip(text, STOPPED)
                continue
            limit = self.max_waiting
            if limit is not None and self.waiting > limit:
                self._skip(text, SKIPPED)
                continue
            trace = _trace(text)
            if trace:
                trace.making_voice(self.waiting)
            try:
                audio = self._synth.synthesize(text, self.voice_key)
                if audio is None or len(audio) == 0:
                    raise RuntimeError("The speech engine returned no audio.")
            except Exception as exc:  # a failed line must not stop the queue
                logger.warning("Speech synthesis failed", exc_info=True)
                self._skip(text, str(exc))
                continue
            rate = int(self._synth.sample_rate)  # read now: a fallback engine may change it
            if trace:
                trace.audio_ready(len(audio) / rate)
                self._on_audio(trace.number)
            self._ready.put((generation, text, audio, rate))

    def _play_loop(self) -> None:
        lowered = False  # the other programs are turned down
        while True:
            item = self._ready.get()
            if item is None:
                if lowered:  # stopped with lines still waiting: the queue never became idle
                    self._ducker.release()
                return
            generation, text, audio, rate = item
            if generation != self._generation:
                if _trace(text):
                    _trace(text).log("dropped: the waiting lines were cleared")
                with self._lock:
                    self._pending -= 1
                    idle = self._pending == 0
                if idle:
                    if lowered:
                        self._ducker.release()
                        lowered = False
                    self._on_status(SpeechStatus("idle", 0, 1.0))
                continue
            if self._stopping.is_set():
                self._skip(text, STOPPED)
                continue
            with self._lock:
                self._pending -= 1
                waiting = self._pending
                self._playing = True
            speed = speed_for_waiting(waiting, self._step, self._cap)
            if speed > 1.0:
                try:
                    audio = self._stretch(audio, rate, speed)
                except Exception:
                    logger.warning("Speed change failed, speaking at normal speed", exc_info=True)
                    speed = 1.0
            self._on_status(SpeechStatus("speaking", waiting, round(speed, 3)))
            self._ducker.engage()  # the other programs fade down while the line starts
            lowered = True
            self._on_line(text, "started", len(audio) / rate)
            if _trace(text):
                _trace(text).playing(waiting, speed)
            try:
                self._player.play(audio, rate)
                if _trace(text):
                    _trace(text).finished()
                self._on_line(text, "finished", 0.0)
            except Exception as exc:
                logger.warning("Audio playback failed", exc_info=True)
                self._on_skipped(text, f"Playback failed: {exc}")
            with self._lock:
                self._playing = False
                idle = self._pending == 0
            if idle:
                self._ducker.release()
                lowered = False
                self._on_status(SpeechStatus("idle", 0, 1.0))

    def _skip(self, text: str, error: str) -> None:
        with self._lock:
            self._pending -= 1
            idle = self._pending == 0 and not self._playing
        if _trace(text):
            _trace(text).log(f"not spoken: {error}")
        self._on_skipped(text, error)
        if idle:
            self._on_status(SpeechStatus("idle", 0, 1.0))
