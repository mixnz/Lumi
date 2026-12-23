"""Speak faster without changing the pitch of the voice (Rubber Band via ``pedalboard``).

``pedalboard`` is optional (``pip install lumi[speed]``). Without it the audio is returned
unchanged, so a long queue is simply spoken at normal speed.
"""

import importlib.util

import numpy as np

MIN_SPEED = 0.5
MAX_SPEED = 2.0


def is_available() -> bool:
    return importlib.util.find_spec("pedalboard") is not None


def change_speed(audio: np.ndarray, sample_rate: int, speed: float) -> np.ndarray:
    """Return ``audio`` spoken ``speed`` times as fast (1.25 = 25% faster)."""
    if not MIN_SPEED <= speed <= MAX_SPEED:
        raise ValueError(f"The speed must be between {MIN_SPEED} and {MAX_SPEED}.")
    if speed == 1.0 or not is_available():
        return audio
    import pedalboard

    stretched = pedalboard.time_stretch(
        np.asarray(audio, dtype=np.float32), sample_rate, stretch_factor=speed, high_quality=False
    )
    return np.clip(np.squeeze(stretched), -1.0, 1.0).astype(np.float32)
