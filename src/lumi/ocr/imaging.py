"""The few image operations OCR needs, in NumPy (so OpenCV is not needed).

They match the OpenCV functions they replace: ``gaussian_blur`` / ``sobel`` / ``box_blur`` use
OpenCV's default border (reflect without repeating the edge pixel), ``max_filter`` ignores
pixels outside the image, and ``resize_linear`` uses OpenCV's pixel-centre convention with plain
two-tap interpolation (no smoothing when shrinking), which the recognition model was tuned with.
"""

import numpy as np


def whitest_channel(pixels: np.ndarray) -> np.ndarray:
    """The smallest of the three colour channels of an ``(H, W, 3)`` image, in any channel order.

    Same result as ``pixels.min(axis=2)``, about ten times as fast.
    """
    return np.minimum(np.minimum(pixels[:, :, 0], pixels[:, :, 1]), pixels[:, :, 2])


def _area_axis(data: np.ndarray, target: int, axis: int) -> np.ndarray:
    """Average ``data`` into ``target`` cells along ``axis``, each source pixel counted by its overlap."""
    source = data.shape[axis]
    edges = np.arange(target + 1) * (source / target)
    low = np.minimum(np.floor(edges).astype(np.intp), source - 1)
    fraction = edges - low
    cumulative = np.cumsum(data, axis=axis, dtype=np.float64)
    zero_shape = list(data.shape)
    zero_shape[axis] = 1
    cumulative = np.concatenate([np.zeros(zero_shape), cumulative], axis=axis)  # cumulative[i] = sum of the first i pixels
    shape = [1] * data.ndim
    shape[axis] = -1
    weight = fraction.reshape(shape)
    at_edges = np.take(cumulative, low, axis=axis) * (1 - weight) + np.take(cumulative, low + 1, axis=axis) * weight
    return (np.diff(at_edges, axis=axis) / np.diff(edges).reshape(shape)).astype(np.float32)


def resize_area(rgb: np.ndarray, factor: float) -> np.ndarray:
    """Shrink a uint8 image (2-D or ``(H, W, C)``) by ``factor`` < 1, averaging the source pixels by overlap."""
    height, width = rgb.shape[:2]
    target_width, target_height = max(round(width * factor), 1), max(round(height * factor), 1)
    shrunk = _area_axis(_area_axis(rgb.astype(np.float64), target_height, 0), target_width, 1)
    return np.clip(np.rint(shrunk), 0, 255).astype(np.uint8)


def _axis_weights(source: int, target: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    position = (np.arange(target) + 0.5) * (source / target) - 0.5
    position = np.clip(position, 0, source - 1)
    low = np.minimum(np.floor(position).astype(np.intp), source - 1)
    high = np.minimum(low + 1, source - 1)
    return low, high, (position - low).astype(np.float32)


def resize_linear(image: np.ndarray, width: int, height: int) -> np.ndarray:
    """Bilinear resize of an ``(H, W, C)`` image to ``width`` x ``height`` (float32 result)."""
    source_height, source_width = image.shape[:2]
    x_low, x_high, x_weight = _axis_weights(source_width, width)
    y_low, y_high, y_weight = _axis_weights(source_height, height)
    data = image.astype(np.float32)
    columns = data[:, x_low] * (1 - x_weight)[None, :, None] + data[:, x_high] * x_weight[None, :, None]
    return columns[y_low] * (1 - y_weight)[:, None, None] + columns[y_high] * y_weight[:, None, None]


def _gaussian_kernel(sigma: float) -> np.ndarray:
    size = int(round(sigma * 6 + 1)) | 1
    offsets = np.arange(size) - size // 2
    kernel = np.exp(-(offsets**2) / (2 * sigma * sigma))
    return (kernel / kernel.sum()).astype(np.float32)


def _span(a: np.ndarray, axis: int, start: int, stop: int) -> np.ndarray:
    """``a[start:stop]`` along ``axis`` (a view)."""
    index = [slice(None)] * a.ndim
    index[axis] = slice(start, stop)
    return a[tuple(index)]


def _convolve_1d(a: np.ndarray, kernel: np.ndarray, axis: int) -> np.ndarray:
    radius = len(kernel) // 2
    padding = [(0, 0)] * a.ndim
    padding[axis] = (radius, radius)
    padded = np.pad(a, padding, mode="reflect")
    length = a.shape[axis]
    result = np.zeros(a.shape, dtype=np.float32)
    for index, weight in enumerate(kernel):
        if weight:
            result += weight * _span(padded, axis, index, index + length)
    return result


def gaussian_blur(a: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian blur of a 2-D array (float32 result)."""
    kernel = _gaussian_kernel(sigma)
    return _convolve_1d(_convolve_1d(a.astype(np.float32), kernel, 0), kernel, 1)


def sobel(a: np.ndarray, axis: int) -> np.ndarray:
    """3x3 Sobel derivative of a float32 2-D array along ``axis`` (1 = x, 0 = y)."""
    smooth, edge = np.array([1, 2, 1], np.float32), np.array([-1, 0, 1], np.float32)
    return _convolve_1d(_convolve_1d(a, edge, axis), smooth, 1 - axis)


def box_blur(a: np.ndarray, window: int) -> np.ndarray:
    """Mean over a ``window`` x ``window`` neighbourhood (``window`` odd) of a float32 2-D array."""
    radius = window // 2
    padded = np.pad(a, radius, mode="reflect").astype(np.float64)
    summed = np.pad(padded.cumsum(axis=0).cumsum(axis=1), ((1, 0), (1, 0)))
    height, width = a.shape
    total = (
        summed[window : window + height, window : window + width]
        - summed[:height, window : window + width]
        - summed[window : window + height, :width]
        + summed[:height, :width]
    )
    return (total / (window * window)).astype(np.float32)


def _max_1d(a: np.ndarray, window: int, axis: int) -> np.ndarray:
    radius = window // 2
    padding = [(0, 0)] * a.ndim
    padding[axis] = (radius, radius)
    result = np.pad(a, padding, constant_values=-np.inf)
    covered = 1
    while covered < window:  # doubling: after each step every entry is the max of ``covered`` neighbours
        step = min(covered, window - covered)
        length = result.shape[axis] - step
        result = np.maximum(_span(result, axis, 0, length), _span(result, axis, step, step + length))
        covered += step
    return result


def max_filter(a: np.ndarray, window: int) -> np.ndarray:
    """Maximum over a ``window`` x ``window`` neighbourhood (``window`` odd); outside pixels are ignored."""
    return _max_1d(_max_1d(a, window, 0), window, 1)


def shrunk_size(size: int, ratio: float) -> int:
    """A side length scaled by ``ratio`` and rounded to a multiple of 32 (the reference's rule)."""
    return int(round(int(size * ratio) / 32) * 32)


def longest_side_limit(rgb: np.ndarray, limit: int) -> np.ndarray:
    """Shrink so the longest side is about ``limit`` pixels (sides in steps of 32), as the reference does."""
    height, width = rgb.shape[:2]
    ratio = limit / max(height, width)
    resized = resize_linear(rgb, max(shrunk_size(width, ratio), 32), max(shrunk_size(height, ratio), 32))
    return np.clip(np.rint(resized), 0, 255).astype(np.uint8)  # an 8-bit image again, as OpenCV returns it

