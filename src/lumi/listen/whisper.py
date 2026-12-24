"""Speech to words with faster-whisper: on the CPU here, on a GPU in the recognition server."""

import os
from pathlib import Path

import numpy as np

from .base import Word

THREADS = 4


class WhisperRecognizer:
    """``SpeechRecognizer`` over a ``faster_whisper.WhisperModel``."""

    def __init__(self, model) -> None:
        self._model = model

    @classmethod
    def load(
        cls, source: Path | str, threads: int = THREADS, device: str = "cpu", compute_type: str = "int8", revision: str | None = None
    ) -> "WhisperRecognizer":
        """``source`` is a model folder, or a Hugging Face repository to download at ``revision``."""
        # idle OpenMP threads sleep instead of spinning: about half the CPU at the same speed
        os.environ.setdefault("KMP_BLOCKTIME", "0")
        os.environ.setdefault("OMP_WAIT_POLICY", "PASSIVE")
        from faster_whisper import WhisperModel

        return cls(WhisperModel(str(source), device=device, compute_type=compute_type, cpu_threads=threads, revision=revision))

    def recognize(self, samples: np.ndarray) -> list[Word]:
        segments, _ = self._model.transcribe(
            samples, language="en", beam_size=1, temperature=0.0, word_timestamps=True,
            condition_on_previous_text=False, vad_filter=False,  # the segmenter already cuts at pauses
        )
        words = []
        for segment in segments:
            for word in segment.words or []:
                # Whisper writes "..." where a phrase is cut off; it must not count as the end of a sentence
                text = word.word.strip().replace("…", "...")
                if text.endswith(".."):
                    text = text.rstrip(".")
                if text:
                    words.append(Word(text, float(word.start), float(word.end)))
        return words
