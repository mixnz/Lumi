"""Plays audio on the default output device."""

import threading

import numpy as np

TAIL_SECONDS = 0.25  # the sound card still holds the last moments when playback "ends"


def with_tail(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    """``audio`` followed by a short silence, so the end of the line is not cut off."""
    mono = np.asarray(audio, dtype=np.float32)
    return np.concatenate([mono, np.zeros(int(TAIL_SECONDS * sample_rate), dtype=np.float32)])


class SoundDevicePlayer:
    def __init__(self) -> None:
        self._lock = threading.Lock()  # a new line must not cut off the one still playing

    def play(self, audio: np.ndarray, sample_rate: int) -> None:
        import sounddevice as sd

        with self._lock:
            sd.play(with_tail(audio, sample_rate), sample_rate)
            sd.wait()
