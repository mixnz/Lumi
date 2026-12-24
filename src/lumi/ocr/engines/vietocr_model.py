"""Vietnamese text-line recognition with the VietOCR seq2seq model on ONNX Runtime.

The model is split in two files (``scripts/export_vietocr.py``): ``encoder.onnx`` turns a line image
into an attention memory, ``decoder.onnx`` gives one character per step from it. Preprocessing and
greedy decoding follow the VietOCR reference, except that a very long line is read in parts. The recognizer takes one line of text as an image and
returns ``(text, confidence)``.
"""

import math
import re
from pathlib import Path

import numpy as np
from PIL import Image

from lumi.ocr.image.imaging import whitest_channel

ENCODER_FILE = "encoder.onnx"
DECODER_FILE = "decoder.onnx"

HEIGHT = 32        # the model's line height
MIN_WIDTH = 32
MAX_WIDTH = 512    # the reference limit; wider input made the model cut long lines off
SPLIT_ASPECT = 14  # width / height above which a line is read in parts: the model drops words from denser ones
WIDTH_STEP = 10
MAX_STEPS = 129    # characters per line, as in the reference
START, END = 1, 2
FIRST_CHARACTER = 4  # 0..3 are padding, start, end and mask


def line_tensor(rgb: np.ndarray) -> np.ndarray:
    """The ``(1, 3, 32, width)`` model input for an ``(H, W, 3)`` uint8 RGB line image."""
    height, width = rgb.shape[:2]
    scaled = math.ceil(int(HEIGHT * width / height) / WIDTH_STEP) * WIDTH_STEP
    scaled = min(max(scaled, MIN_WIDTH), MAX_WIDTH)
    resized = Image.fromarray(rgb).resize((scaled, HEIGHT), Image.Resampling.LANCZOS)
    return (np.asarray(resized, dtype=np.float32) / 255.0).transpose(2, 0, 1)[None]


def split_line(rgb: np.ndarray) -> list[np.ndarray]:
    """Cut a very long line, at the emptiest column near its middle, until every part fits the model."""
    height, width = rgb.shape[:2]
    if width <= height * SPLIT_ASPECT:
        return [rgb]
    edges = np.abs(np.diff(whitest_channel(rgb).astype(np.int16), axis=1)).mean(axis=0)
    window = max(3, height // 8)
    edges = np.convolve(edges, np.ones(window) / window, "same")
    low, high = int(width * 0.35), int(width * 0.65)
    quiet = low + np.flatnonzero(edges[low:high] == edges[low:high].min())
    cut = int(quiet[len(quiet) // 2])  # the middle of the gap
    return split_line(rgb[:, :cut]) + split_line(rgb[:, cut:])


class VietLineRecognizer:
    def __init__(self, encoder, decoder, characters: str) -> None:
        self._encoder = encoder
        self._decoder = decoder
        self._characters = characters

    @classmethod
    def load(cls, folder: Path, threads: int = 1) -> "VietLineRecognizer":
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        encoder, decoder = (
            ort.InferenceSession(str(folder / name), options, providers=["CPUExecutionProvider"])
            for name in (ENCODER_FILE, DECODER_FILE)
        )
        metadata = encoder.get_modelmeta().custom_metadata_map
        if "character" not in metadata:
            raise ValueError(f"{ENCODER_FILE} does not carry its character list.")
        return cls(encoder, decoder, metadata["character"])

    def read(self, rgb: np.ndarray) -> tuple[str, float]:
        """Read one text line from an ``(H, W, 3)`` uint8 RGB image."""
        words, confidence = self.read_words(rgb)
        return " ".join(word for word, _ in words), confidence

    def read_words(self, rgb: np.ndarray) -> tuple[list[tuple[str, float]], float]:
        """``read`` word by word, each with the probability of its least certain character."""
        if rgb.shape[0] < 2 or rgb.shape[1] < 2:
            return [], 0.0
        words: list[tuple[str, float]] = []
        averages = []
        for text, scores in map(self._read_part, split_line(rgb)):
            if text:
                averages.append(sum(scores) / len(scores))
                words.extend((match[0], min(scores[match.start() : match.end()])) for match in re.finditer(r"\S+", text))
        # The weakest part speaks for the line: junk read at one end must not hide behind a long good rest.
        return words, min(averages, default=0.0)

    def _read_part(self, rgb: np.ndarray) -> tuple[str, list[float]]:
        """The text of a part that fits the model and the probability of each of its characters."""
        hidden, outputs = self._encoder.run(None, {"image": line_tensor(rgb)})
        token, text, probabilities = START, [], []
        for _ in range(MAX_STEPS):
            logits, hidden = self._decoder.run(
                None, {"token": np.array([token], np.int64), "hidden": hidden, "outputs": outputs})
            scores = np.exp(logits[0] - logits[0].max())
            token = int(scores.argmax())
            if token == END:
                break
            if token >= FIRST_CHARACTER:
                text.append(self._characters[token - FIRST_CHARACTER])
                probabilities.append(float(scores[token] / scores.sum()))
        return "".join(text), probabilities
