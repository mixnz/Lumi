import numpy as np
import pytest

from lumi.ocr.image.preprocess import soft_whiteness


def image(h=20, w=40, color=(0, 0, 0)):
    img = np.empty((h, w, 3), dtype=np.uint8)
    img[:] = color
    return img


def test_white_text_on_black_becomes_dark_text_on_white():
    img = image(color=(0, 0, 0))
    img[5:10, 5:30] = (255, 255, 255)
    out = soft_whiteness(img, gamma=2.0)
    assert out.shape == img.shape and out.dtype == np.uint8
    assert out[7, 10].tolist() == [0, 0, 0]  # text pixel
    assert out[0, 0].tolist() == [255, 255, 255]  # background pixel


def test_coloured_bright_background_is_suppressed_but_white_text_is_kept():
    img = image(color=(255, 140, 20))  # bright orange
    img[5:10, 5:30] = (245, 240, 225)  # near-white text
    out = soft_whiteness(img, gamma=2.0)
    assert out[7, 10, 0] < 40  # text is dark
    assert out[0, 0, 0] > 215  # orange background is light


def test_result_is_three_identical_gray_channels():
    img = np.random.default_rng(1).integers(0, 255, (10, 12, 3), dtype=np.uint8)
    out = soft_whiteness(img, gamma=3.0)
    assert np.array_equal(out[..., 0], out[..., 1]) and np.array_equal(out[..., 1], out[..., 2])


def test_flat_image_does_not_divide_by_zero():
    out = soft_whiteness(image(color=(120, 120, 120)), gamma=2.0)
    assert out.min() == out.max() == 255


def test_higher_gamma_suppresses_mid_gray_more():
    img = image(color=(0, 0, 0))
    img[:, :10] = (255, 255, 255)
    img[:, 10:20] = (150, 150, 150)
    low = soft_whiteness(img, gamma=2.0)[0, 15, 0]
    high = soft_whiteness(img, gamma=4.0)[0, 15, 0]
    assert high > low  # lighter output = weaker "text" signal


@pytest.mark.parametrize("bad", [np.zeros((4, 4), dtype=np.uint8), np.zeros((4, 4, 4), dtype=np.uint8)])
def test_rejects_non_rgb_input(bad):
    with pytest.raises(ValueError):
        soft_whiteness(bad, gamma=2.0)


def test_input_is_not_modified():
    img = image(color=(10, 20, 30))
    copy = img.copy()
    soft_whiteness(img, gamma=2.0)
    assert np.array_equal(img, copy)


def _whiteness_by_formula(rgb, gamma):
    white = (rgb.min(axis=2).astype(np.float32) / 255.0) ** gamma
    low, high = float(white.min()), float(white.max())
    white = np.zeros_like(white) if high - low < 1e-6 else (white - low) / (high - low)
    gray = (255.0 * (1.0 - white)).round().astype(np.uint8)
    return np.repeat(gray[:, :, None], 3, axis=2)


@pytest.mark.parametrize("gamma", [1.5, 2.0, 3.0])
def test_the_output_equals_the_formula_byte_for_byte(gamma):
    rng = np.random.default_rng(7)
    ramp = np.repeat(np.arange(256, dtype=np.uint8)[None, :, None], 3, axis=2)  # every level once
    crops = [ramp, ramp[:, 40:200], ramp[:, 250:], ramp[:, 9:10]]
    crops += [rng.integers(low, high, (40, 70, 3), dtype=np.uint8) for low, high in ((0, 256), (90, 140), (200, 202))]
    for crop in crops:
        np.testing.assert_array_equal(soft_whiteness(crop, gamma), _whiteness_by_formula(crop, gamma))
