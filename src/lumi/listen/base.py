"""What the listening stages exchange, so each one can be replaced."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import numpy as np

RECOGNIZERS = ("parakeet", "whisper-base", "whisper-small", "whisper-remote")  # the first is the default
RATE = 16000  # samples per second of all audio here: mono float32


class CaptureError(RuntimeError):
    """The sound of an app cannot be captured."""


@dataclass(frozen=True)
class Word:
    text: str
    start: float  # seconds from the start of the recognized samples
    end: float


class AudioCapture(Protocol):
    error: str  # why a running capture stopped by itself; empty while it runs

    def start(self, pid: int, on_block: Callable[[np.ndarray], None]) -> None:
        """Deliver the sound of one process tree until ``stop``."""

    def stop(self) -> None: ...


class SpeechRecognizer(Protocol):
    def recognize(self, samples: np.ndarray) -> list[Word]: ...


class VoiceDetector(Protocol):
    def is_speech(self, samples: np.ndarray) -> bool:
        """Whether someone speaks at the end of the next block of the stream."""

    def reset(self) -> None: ...
