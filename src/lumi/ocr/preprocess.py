"""Image preparation before OCR."""

import numpy as np


def soft_whiteness(rgb: np.ndarray, gamma: float) -> np.ndarray:
    """Dark text on white, keeping near-white low-saturation pixels as the "text".

    In HSV terms the whiteness ``v * (1 - s)`` equals the smallest colour channel, so a pixel
    counts as text only when all three channels are bright. Coloured bright backgrounds
    (orange fire, green fog) therefore stay out. ``gamma`` > 1 suppresses mid-tones further.
    Takes an ``(H, W, 3)`` uint8 RGB array; returns a new ``(H, W, 3)`` uint8 gray image.
    """
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError("Expected an RGB image of shape (height, width, 3).")
    white = (rgb.min(axis=2).astype(np.float32) / 255.0) ** gamma
    low, high = float(white.min()), float(white.max())
    if high - low < 1e-6:
        white = np.zeros_like(white)
    else:
        white = (white - low) / (high - low)
    gray = (255.0 * (1.0 - white)).round().astype(np.uint8)
    return np.repeat(gray[:, :, None], 3, axis=2)

