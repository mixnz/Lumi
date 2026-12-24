import numpy as np
import pytest

from lumi.ocr.image import imaging

cv2 = pytest.importorskip("cv2")  # OpenCV is only the reference these functions are checked against

rng = np.random.default_rng(7)


def picture(height=60, width=130):
    return rng.integers(0, 256, (height, width, 3), dtype=np.uint8)


def test_gaussian_blur_matches_opencv():
    a = picture()[:, :, 0]
    expected = cv2.GaussianBlur(a, (0, 0), 1.0).astype(np.float32)
    assert np.abs(imaging.gaussian_blur(a, 1.0) - expected).max() <= 1.0  # OpenCV rounds to 8 bits


@pytest.mark.parametrize("axis", [0, 1])
def test_sobel_matches_opencv(axis):
    a = picture()[:, :, 1].astype(np.float32)
    expected = cv2.Sobel(a, cv2.CV_32F, axis, 1 - axis)
    assert np.allclose(imaging.sobel(a, axis), expected, atol=1e-3)


@pytest.mark.parametrize("window", [3, 9, 31])
def test_box_blur_matches_opencv(window):
    a = picture()[:, :, 2].astype(np.float32)
    assert np.allclose(imaging.box_blur(a, window), cv2.blur(a, (window, window)), atol=1e-2)


@pytest.mark.parametrize("window", [3, 7, 31, 75])
def test_max_filter_matches_opencv(window):
    a = rng.random((40, 90)).astype(np.float32)
    expected = cv2.dilate(a, np.ones((window, window), np.uint8))
    assert np.array_equal(imaging.max_filter(a, window), expected)


@pytest.mark.parametrize("size", [(300, 48), (97, 48), (400, 80)])
def test_linear_resize_matches_opencv_within_rounding(size):
    image = picture(120, 500)
    expected = cv2.resize(image, size).astype(np.float32)
    assert np.abs(np.rint(imaging.resize_linear(image, *size)) - expected).max() <= 1


def test_area_resize_matches_opencv_closely():
    image = picture(300, 1000)
    expected = cv2.resize(image, None, fx=0.37, fy=0.37, interpolation=cv2.INTER_AREA)
    got = imaging.resize_area(image, 0.37)
    assert got.shape == expected.shape
    assert np.abs(got.astype(int) - expected.astype(int)).max() <= 1


def test_longest_side_limit_keeps_the_aspect_roughly_and_steps_of_32():
    shrunk = imaging.longest_side_limit(picture(150, 3225), 2000)
    assert shrunk.dtype == np.uint8 and shrunk.shape[1] == 1984 and shrunk.shape[0] % 32 == 0
