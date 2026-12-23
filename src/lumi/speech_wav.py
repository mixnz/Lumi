"""Mono audio as 16-bit WAV bytes: the format a speech server sends to the game PC."""

import io
import wave

import numpy as np


def encode_wav(audio: np.ndarray, sample_rate: int) -> bytes:
    samples = np.clip(np.asarray(audio, dtype=np.float32).reshape(-1), -1.0, 1.0)
    pcm = np.round(samples * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(sample_rate)
        out.writeframes(pcm.tobytes())
    return buffer.getvalue()


def decode_wav(data: bytes) -> tuple[np.ndarray, int]:
    """Return ``(float32 mono audio, sample_rate)``; raises ``ValueError`` for anything but 16-bit mono WAV."""
    try:
        with wave.open(io.BytesIO(data), "rb") as source:
            if source.getnchannels() != 1 or source.getsampwidth() != 2:
                raise ValueError("The audio is not 16-bit mono WAV.")
            rate, frames = source.getframerate(), source.readframes(source.getnframes())
    except (wave.Error, EOFError) as exc:
        raise ValueError(f"The audio is not a WAV file: {exc}") from exc
    return np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32767.0, rate
