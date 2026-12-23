"""Plays audio on the default output device."""

import numpy as np


class SoundDevicePlayer:
    def play(self, audio: np.ndarray, sample_rate: int) -> None:
        import sounddevice as sd

        sd.play(np.asarray(audio, dtype=np.float32), sample_rate)
        sd.wait()
