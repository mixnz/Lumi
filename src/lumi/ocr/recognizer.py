"""Text-line recognition with a PP-OCR model on ONNX Runtime, without the RapidOCR library.

The recognizer takes one line of text as an image and returns ``(text, confidence)``. The
model file carries its own character list, so the only runtime needs are ``onnxruntime``,
NumPy and OpenCV. The preprocessing and the CTC decoding follow the PP-OCR reference.
"""

import math
from pathlib import Path

import cv2
import numpy as np

INPUT_HEIGHT = 48     # the model's fixed input height
MIN_WIDTH = 320       # shorter lines are padded to this width (the reference does the same)
BLANK = 0             # CTC blank token index
MAX_SIDE = 2000       # longest side before the line is resized to the model's height


class LineRecognizer:
    def __init__(self, model_path: Path, threads: int = 1) -> None:
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self._session = ort.InferenceSession(str(model_path), options, providers=["CPUExecutionProvider"])
        metadata = self._session.get_modelmeta().custom_metadata_map
        if "character" not in metadata:
            raise ValueError(f"{model_path.name} does not carry its character list.")
        # index 0 is the CTC blank, the space is the last class
        self._characters = ["blank", *metadata["character"].split("\n"), " "]
        self._input = self._session.get_inputs()[0].name

    def read(self, rgb: np.ndarray) -> tuple[str, float]:
        """Read one text line from an ``(H, W, 3)`` uint8 RGB image."""
        height, width = rgb.shape[:2]
        if height < 2 or width < 2:
            return "", 0.0
        if max(height, width) > MAX_SIDE:  # as the reference does: a very long line is shrunk first (sizes in steps of 32)
            ratio = MAX_SIDE / max(height, width)
            rgb = cv2.resize(rgb, (int(round(int(width * ratio) / 32) * 32), int(round(int(height * ratio) / 32) * 32)))
            height, width = rgb.shape[:2]
        wide = max(width / height, MIN_WIDTH / INPUT_HEIGHT)
        padded_width = int(INPUT_HEIGHT * wide)
        resized_width = min(padded_width, math.ceil(INPUT_HEIGHT * width / height))
        bgr = rgb[:, :, ::-1]  # the model was trained on BGR
        resized = cv2.resize(bgr, (resized_width, INPUT_HEIGHT)).astype(np.float32)
        tensor = np.zeros((1, 3, INPUT_HEIGHT, padded_width), dtype=np.float32)
        tensor[0, :, :, :resized_width] = (resized.transpose(2, 0, 1) / 255.0 - 0.5) / 0.5
        probabilities = self._session.run(None, {self._input: tensor})[0][0]  # (time, classes)
        best = probabilities.argmax(axis=1)
        keep = np.ones(len(best), dtype=bool)
        keep[1:] = best[1:] != best[:-1]  # CTC: repeated tokens count once
        keep &= best != BLANK
        if not keep.any():
            return "", 0.0
        text = "".join(self._characters[index] for index in best[keep])
        return text, float(probabilities.max(axis=1)[keep].mean())
