"""Parakeet TDT 0.6B v2 (English, int8) on the CPU through sherpa-onnx."""

from pathlib import Path

import numpy as np

from .base import RATE, Word

THREADS = 2  # one is too slow to follow speech; more takes cores from the game


def words_from_tokens(tokens: list[str], stamps: list[float]) -> list[Word]:
    """Join subword tokens into words; a token starting with a space opens a new word."""
    found: list[list] = []
    for token, stamp in zip(tokens, stamps):
        if not found or token.startswith((" ", "\u2581")):
            found.append([token.strip(" \u2581"), stamp, stamp])
        else:
            found[-1][0] += token
            if token.strip() not in ".?!,;:":  # punctuation is placed after the sound has ended
                found[-1][2] = stamp
    return [Word(text, start, end) for text, start, end in found if text]


class ParakeetRecognizer:
    def __init__(self, folder: Path, threads: int = THREADS):
        import sherpa_onnx

        self._model = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(folder / "encoder.int8.onnx"),
            decoder=str(folder / "decoder.int8.onnx"),
            joiner=str(folder / "joiner.int8.onnx"),
            tokens=str(folder / "tokens.txt"),
            num_threads=threads,
            model_type="nemo_transducer",
        )

    def recognize(self, samples: np.ndarray) -> list[Word]:
        stream = self._model.create_stream()
        stream.accept_waveform(RATE, samples)
        self._model.decode_stream(stream)
        return words_from_tokens(stream.result.tokens, stream.result.timestamps)
