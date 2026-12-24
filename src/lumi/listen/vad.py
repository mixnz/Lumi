"""Silero voice activity detection through sherpa-onnx."""

from pathlib import Path

import numpy as np

from .base import RATE

_WINDOW = 512  # what the model takes at a time


def _load(model_path: Path):
    import sherpa_onnx

    config = sherpa_onnx.VadModelConfig()
    config.silero_vad.model = str(model_path)
    config.silero_vad.min_silence_duration = 0.1
    config.sample_rate = RATE
    return sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=60)


class SileroDetector:
    def __init__(self, model_path: Path | None = None, vad=None):
        self._vad = vad if vad is not None else _load(model_path)
        self._rest = np.zeros(0, np.float32)
        self._speaking = False

    def is_speech(self, samples: np.ndarray) -> bool:
        self._rest = np.concatenate([self._rest, samples])
        while self._rest.size >= _WINDOW:
            self._vad.accept_waveform(self._rest[:_WINDOW])
            self._rest = self._rest[_WINDOW:]
            self._speaking = self._vad.is_speech_detected()
            while not self._vad.empty():  # its own segments are not used
                self._vad.pop()
        return self._speaking

    def reset(self) -> None:
        self._vad.reset()
        self._rest = self._rest[:0]
        self._speaking = False
