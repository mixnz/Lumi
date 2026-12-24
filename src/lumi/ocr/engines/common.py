"""What every engine is: the interface and the error for "cannot run here"."""

from typing import Protocol

import numpy as np


class OcrUnavailableError(RuntimeError):
    """The engine cannot run here (package or language pack missing)."""


class OcrEngine(Protocol):
    name: str

    def recognize(self, rgb: np.ndarray) -> str:
        """Return the text found in an ``(H, W, 3)`` uint8 RGB crop ("" if none)."""
        ...
