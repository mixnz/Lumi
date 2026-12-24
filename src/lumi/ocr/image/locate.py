"""Find the text lines inside a region crop, so a recognizer can read each line on its own.

Text is where strong brightness edges are packed closely together; a smooth background
(sky, fog, a gradient) has almost none. Edges are measured relative to the local brightness.
Two edge maps are used because no single threshold suits every background: a strict one
(only the strongest edges in the crop) and a loose one (edges compared with their neighbourhood,
which also sees pale text on a bright sky). A textured background can make both smear the text and
the scenery into one tall line; a third map of the sharpest edges in absolute terms (text with its
shadow or outline) then gives the real lines inside it. Lines are found first by rows (the empty rows
between lines), then each line's extent by columns. Each line comes back with several
candidate boxes; the recognizer's confidence decides which one is right.
The region should be drawn around the subtitle, not much larger than it.
"""

import numpy as np

from lumi.ocr.image.imaging import box_blur, gaussian_blur, max_filter, resize_area, sobel

Box = tuple[int, int, int, int]

WORK_WIDTH = 1200       # crops wider than this are located on a copy shrunk to this width
STRICT_PERCENTILE = 96.0  # strict map: the strongest 4% of the crop's edges ...
MIN_CONTRAST = 0.12     # ... and never an edge weaker than this (relative to local brightness)
LOOSE_SHARE = 0.5       # loose map: an edge counts when it is this share of the strongest edge nearby
ROW_KEEP = 0.15         # a row belongs to a line with this share of the busiest row's edges
COL_KEEP = 0.10         # a column belongs to a line with this share of the busiest column's edges
SHARP_PERCENTILE = 98.0   # sharp map: the steepest 2% of the edges, whatever the local brightness
SMEARED = 1.8           # a line this much taller than every sharp line inside it is text merged with scenery
SAME_BOX = 0.85         # boxes overlapping this much are the same guess
MIN_LINE = 6            # lines shorter than this (pixels) are noise
MIN_ASPECT = 1.4        # a line is wider than tall (rejects logos, icons)
SIDE_MASS = 0.25        # a separate piece of a line must hold this share of its main piece's edges


def _runs(active: np.ndarray, max_gap: int) -> list[tuple[int, int]]:
    """Ranges of True values, joining runs closer than ``max_gap``."""
    runs: list[list[int]] = []
    start = None
    for index, on in enumerate(active):
        if on and start is None:
            start = index
        elif not on and start is not None:
            runs.append([start, index])
            start = None
    if start is not None:
        runs.append([start, len(active)])
    merged: list[list[int]] = []
    for run in runs:
        if merged and run[0] - merged[-1][1] <= max_gap:
            merged[-1][1] = run[1]
        else:
            merged.append(run)
    return [(a, b) for a, b in merged]


def _near_main(pieces: list[tuple[int, int, float]], max_gap: int) -> list[tuple[int, int, float]]:
    """The strongest piece plus the pieces chained to it by gaps up to ``max_gap`` (same line)."""
    main = max(range(len(pieces)), key=lambda index: pieces[index][2])
    low = high = main
    while low > 0 and pieces[low][0] - pieces[low - 1][1] <= max_gap and pieces[low - 1][2] >= SIDE_MASS * pieces[main][2]:
        low -= 1
    while (
        high < len(pieces) - 1
        and pieces[high + 1][0] - pieces[high][1] <= max_gap
        and pieces[high + 1][2] >= SIDE_MASS * pieces[main][2]
    ):
        high += 1
    return pieces[low : high + 1]


def _edge_maps(brightness: np.ndarray) -> list[np.ndarray]:
    gray = gaussian_blur(brightness, 1.0)
    magnitude = np.hypot(sobel(gray, 1), sobel(gray, 0))
    window = max(gray.shape[0] // 3, 9) | 1  # local brightness over about a line's height
    contrast = magnitude / (box_blur(gray, window) + 40.0)
    strict = contrast > max(float(np.percentile(contrast, STRICT_PERCENTILE)), MIN_CONTRAST)
    reach = max(gray.shape[0] // 2, 5) | 1
    nearby = max_filter(contrast, reach)
    loose = contrast > np.maximum(LOOSE_SHARE * nearby, MIN_CONTRAST)
    sharp = magnitude > np.percentile(magnitude, SHARP_PERCENTILE)
    return [strict.astype(np.float32), loose.astype(np.float32), sharp.astype(np.float32)]


def _box_for(strong: np.ndarray, top: int, bottom: int, left: int, right: int) -> Box:
    height, width = strong.shape
    # the busy rows were measured over the full width; measure again over this span only
    inner = np.convolve(strong[top:bottom, left:right].sum(axis=1), np.ones(3) / 3, mode="same")
    used = np.nonzero(inner > ROW_KEEP * inner.max())[0]
    top, bottom = top + int(used[0]), top + int(used[-1]) + 1
    line_height = bottom - top
    pad_x, pad_y = line_height + 2, line_height // 8 + 2  # the recognizer reads best with a margin; ascenders and descenders reach past the busy rows
    return (max(left - pad_x, 0), min(right + pad_x, width), max(top - pad_y, 0), min(bottom + pad_y, height))


def _lines_in(strong: np.ndarray) -> list[tuple[int, int, list[Box]]]:
    """``(top, bottom, candidate boxes)`` for each line of one edge map."""
    height = strong.shape[0]
    if not strong.any():
        return []
    rows = np.convolve(strong.sum(axis=1), np.ones(3) / 3, mode="same")
    lines = []
    for top, bottom in _runs(rows > ROW_KEEP * rows.max(), max(height // 40, 1)):
        line_height = bottom - top
        if line_height < MIN_LINE:
            continue
        columns = np.convolve(strong[top:bottom].sum(axis=0), np.ones(5) / 5, mode="same")
        pieces = [
            (a, b, float(columns[a:b].sum()))
            for a, b in _runs(columns > COL_KEEP * columns.max(), int(line_height * 1.3))
            if b - a >= MIN_ASPECT * line_height
        ]
        if not pieces:
            continue
        main = max(range(len(pieces)), key=lambda index: pieces[index][2])
        spans = [
            [piece for piece in pieces if piece[2] >= SIDE_MASS * pieces[main][2]],  # everything that looks like text
            _near_main(pieces, int(line_height * 2.5)),  # the pieces chained to the strongest one
            [pieces[main]],  # only the strongest piece
        ]
        candidates: list[Box] = []
        for kept in spans:
            _add_distinct(candidates, [_box_for(strong, top, bottom, kept[0][0], kept[-1][1])])
        lines.append((top, bottom, candidates))
    return lines


def _overlap_ratio(a: Box, b: Box) -> float:
    """Intersection over union of two boxes."""
    width = min(a[1], b[1]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[2], b[2])
    if width <= 0 or height <= 0:
        return 0.0
    inter = width * height
    return inter / ((a[1] - a[0]) * (a[3] - a[2]) + (b[1] - b[0]) * (b[3] - b[2]) - inter)


def _add_distinct(known: list[Box], boxes: list[Box]) -> None:
    """Append boxes that are not nearly the same as one already there (reading costs time)."""
    for box in boxes:
        if all(_overlap_ratio(box, other) < SAME_BOX for other in known):
            known.append(box)


def _same_line(a: tuple[int, int], b: tuple[int, int]) -> bool:
    overlap = min(a[1], b[1]) - max(a[0], b[0])
    return overlap > 0.5 * min(a[1] - a[0], b[1] - b[0])


def _unsmear(lines: list, sharp: list) -> list:
    """Replace each smeared line by the sharp lines inside it."""
    result = []
    for top, bottom, candidates in lines:
        inside = [line for line in sharp if top <= (line[0] + line[1]) / 2 < bottom]
        smeared = inside and bottom - top > SMEARED * max(b - t for t, b, _ in inside)
        result.extend(inside if smeared else [(top, bottom, candidates)])
    return result


def _scaled(box: Box, factor: float, width: int, height: int) -> Box:
    if factor >= 1.0:
        return box
    x0, x1, y0, y1 = box
    return (int(x0 / factor), min(int(x1 / factor) + 1, width), int(y0 / factor), min(int(y1 / factor) + 1, height))


def find_lines(rgb: np.ndarray) -> list[list[Box]]:
    """Return the text lines of an RGB crop, top to bottom.

    Each line is a list of candidate boxes ``(x0, x1, y0, y1)``: the guesses of both edge maps,
    widest span first. The caller reads them all and keeps the most confident reading.
    """
    full_height, full_width = rgb.shape[:2]
    if full_height < 8 or full_width < 8:
        return []
    factor = min(1.0, WORK_WIDTH / full_width)  # a 4K crop is located on a smaller copy: much faster
    brightness = rgb.min(axis=2)
    if factor < 1.0:
        brightness = resize_area(brightness, factor)

    strict, loose, sharp = _edge_maps(brightness)
    merged = _lines_in(strict)
    for top, bottom, candidates in _lines_in(loose):
        for m_top, m_bottom, known in merged:
            if _same_line((top, bottom), (m_top, m_bottom)):
                _add_distinct(known, candidates)
                break
        else:
            if not merged:  # the strict map saw nothing: pale text only the loose map can find
                merged.append((top, bottom, list(candidates)))
    merged = _unsmear(merged, _lines_in(sharp))
    merged.sort(key=lambda line: line[0])
    return [[_scaled(box, factor, full_width, full_height) for box in candidates] for _, _, candidates in merged]
