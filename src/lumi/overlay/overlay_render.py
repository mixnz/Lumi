"""Drawing the subtitle lines into a transparent picture, and where that picture goes on screen."""

import os
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from lumi.overlay.overlay_model import Row

MAX_ROWS = 6  # a line takes at most this many rows, blank rows between paragraphs included (the rest is cut with "…")
PAD_X, PAD_Y = 14, 6
MIN_WIDTH_RATIO = 0.4  # the picture is at least this part of the captured area wide
EDGE_GAP = 8  # pixels between the scanned region and the subtitle
MAX_DRAWN = 32  # drawn lines kept: a moving or fading line is not drawn again every frame
_FONT_FILES = ("segoeui.ttf", "tahoma.ttf", "arial.ttf")  # all carry the Vietnamese letters


def _font_path() -> str | None:
    folder = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for name in _FONT_FILES:
        if (folder / name).exists():
            return str(folder / name)
    return None


@dataclass(frozen=True)
class Style:
    font_size: int = 28
    background: int = 70  # percent opacity of the dark box behind a line


class LineRenderer:
    def __init__(self, style: Style) -> None:
        self.style = style
        path = _font_path()
        self._font = ImageFont.truetype(path, style.font_size) if path else ImageFont.load_default(style.font_size)
        self._probe = ImageDraw.Draw(Image.new("L", (1, 1)))
        self._drawn: OrderedDict[tuple[str, int, int], Image.Image] = OrderedDict()

    @property
    def row_height(self) -> int:
        return round(self.style.font_size * 1.3)

    def line_height(self, rows: int) -> int:
        return rows * self.row_height + 2 * PAD_Y

    def _width(self, text: str) -> float:
        return self._probe.textlength(text, font=self._font)

    def wrap(self, text: str, width: int) -> list[str]:
        """``text`` as at most ``MAX_ROWS`` rows that fit ``width``; the last row ends in "…" when cut."""
        limit = max(width - 2 * PAD_X, 1)
        rows: list[str] = []
        for paragraph in (p for p in text.split("\n") if p.strip()):
            if rows:
                rows.append("")  # a blank row between paragraphs
            for part in paragraph.split("\u2028"):  # a new row without a blank one
                current = ""
                for word in part.split():
                    trial = f"{current} {word}".strip()
                    if current and self._width(trial) > limit:
                        rows.append(current)
                        current = word
                    else:
                        current = trial
                if current:
                    rows.append(current)
        if len(rows) > MAX_ROWS:
            rows = rows[:MAX_ROWS]
            rows[-1] = rows[-1].rstrip() + "…" if rows[-1] else "…"
        return [self._fit(row, limit) for row in rows] or [""]

    def _fit(self, row: str, limit: int) -> str:
        if self._width(row) <= limit:
            return row
        while len(row) > 1 and self._width(row + "…") > limit:
            row = row[:-1]
        return row.rstrip("…").rstrip() + "…"

    def height_of(self, text: str, width: int) -> int:
        return self.line_height(len(self.wrap(text, width)))

    def render(self, rows: list[Row], width: int, height: int) -> Image.Image:
        """An RGBA picture ``width`` x ``height``; the newest line's bottom is at the bottom edge."""
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        for row in rows:
            if row.alpha <= 0.01:
                continue
            layer = self._line_layer(row, width)
            top = round(height - row.up - row.height)
            self._paste_clipped(canvas, layer, top)
        return canvas

    def _line_layer(self, row: Row, width: int) -> Image.Image:
        """The picture of ``row``; the caller must not change it."""
        key = (row.text, width, row.height)
        layer = self._drawn.get(key)
        if layer is None:
            layer = self._drawn[key] = self._draw_line(row.text, width, row.height)
            if len(self._drawn) > MAX_DRAWN:
                self._drawn.popitem(last=False)
        else:
            self._drawn.move_to_end(key)
        if row.alpha >= 1:
            return layer
        faded = layer.copy()
        faded.putalpha(layer.getchannel("A").point(lambda v: round(v * row.alpha)))
        return faded

    def _draw_line(self, text: str, width: int, height: int) -> Image.Image:
        texts = self.wrap(text, width)
        layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        box_width = min(width, round(max(self._width(t) for t in texts)) + 2 * PAD_X)
        left = (width - box_width) // 2
        draw.rounded_rectangle(
            (left, 0, left + box_width - 1, height - 1), radius=10, fill=(0, 0, 0, round(255 * self.style.background / 100))
        )
        for number, part in enumerate(texts):
            centre = (left + box_width / 2, PAD_Y + number * self.row_height + self.row_height / 2 - self.style.font_size * 0.04)
            draw.text(centre, part, font=self._font, fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 255), anchor="mm")
        return layer

    @staticmethod
    def _paste_clipped(canvas: Image.Image, layer: Image.Image, top: int) -> None:
        if top >= canvas.height or top + layer.height <= 0:
            return
        crop_top = max(-top, 0)
        part = layer.crop((0, crop_top, layer.width, min(layer.height, canvas.height - top)))
        canvas.alpha_composite(part, (0, max(top, 0)))


def box_width(region_width: int, area_width: int) -> int:
    """How wide the subtitle picture is: the region's width, but not narrower than a share of the area."""
    return min(max(region_width, round(area_width * MIN_WIDTH_RATIO)), area_width)


def place_box(
    region: tuple[int, int, int, int], area: tuple[int, int, int, int], width: int, height: int, lift: int = 0
) -> tuple[int, int]:
    """Top-left screen position of a ``width`` x ``height`` picture for ``region``.

    Both are ``(left, top, right, bottom)``-style boxes in screen pixels: ``region`` is
    ``(left, top, right, bottom)``, ``area`` is ``(left, top, right, bottom)`` of the captured screen
    or window. The picture sits just above the scanned region (older lines rise away from it, so
    they never cover it); when there is no room above it goes below the region. It is centred on
    the region and kept inside the area. ``lift`` pixels move it up afterwards (negative: down).
    """
    left, top, right, bottom = region
    a_left, a_top, a_right, a_bottom = area
    x = (left + right - width) // 2
    y = top - EDGE_GAP - height
    if y < a_top:
        y = bottom + EDGE_GAP
    y -= lift
    x = min(max(x, a_left), max(a_right - width, a_left))
    y = min(max(y, a_top), max(a_bottom - height, a_top))
    return x, y
