"""OCR regions: rectangles stored as ratios of the captured frame."""

from dataclasses import asdict, dataclass

MAX_REGIONS = 10
MIN_SIZE = 0.005
MAX_NAME_CHARS = 40
ACTIONS = ("speak", "subtitle")  # subtitle + speech, or subtitle only
ENGINES = ("rapidocr", "windows")
MODES = ("auto", "manual")


class RegionError(ValueError):
    """A region or the region list is not usable."""


@dataclass(frozen=True)
class Region:
    name: str
    x: float
    y: float
    w: float
    h: float
    action: str = "speak"
    engine: str = "rapidocr"
    mode: str = "auto"  # "auto": read all the time; "manual": read only after a hotkey (see modules/manual-regions.md)

    def to_dict(self) -> dict:
        return asdict(self)


def _validate_one(r: Region) -> Region:
    name = r.name.strip() if isinstance(r.name, str) else ""
    if not 1 <= len(name) <= MAX_NAME_CHARS:
        raise RegionError(f"A region name must be 1-{MAX_NAME_CHARS} characters.")
    for field in ("x", "y", "w", "h"):
        value = getattr(r, field)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise RegionError(f"Region {name!r}: {field} must be a number.")
    if r.x < 0 or r.y < 0:
        raise RegionError(f"Region {name!r}: x and y must not be negative.")
    if r.w < MIN_SIZE or r.h < MIN_SIZE:
        raise RegionError(f"Region {name!r}: width and height must be at least {MIN_SIZE}.")
    if r.x + r.w > 1 + 1e-9 or r.y + r.h > 1 + 1e-9:
        raise RegionError(f"Region {name!r} goes outside the frame.")
    if r.action not in ACTIONS:
        raise RegionError(f"Region {name!r}: action must be one of {', '.join(ACTIONS)}.")
    if r.engine not in ENGINES:
        raise RegionError(f"Region {name!r}: engine must be one of {', '.join(ENGINES)}.")
    if r.mode not in MODES:
        raise RegionError(f"Region {name!r}: mode must be one of {', '.join(MODES)}.")
    return Region(name, float(r.x), float(r.y), float(r.w), float(r.h), r.action, r.engine, r.mode)


def validate_regions(regions: list[Region]) -> list[Region]:
    if len(regions) > MAX_REGIONS:
        raise RegionError(f"At most {MAX_REGIONS} regions are allowed.")
    clean = [_validate_one(r) for r in regions]
    names = [r.name.casefold() for r in clean]
    if len(set(names)) != len(names):
        raise RegionError("Region names must be unique.")
    return clean


def regions_from_data(data: object) -> list[Region]:
    """Build and validate regions from parsed JSON (a list of objects)."""
    if not isinstance(data, list):
        raise RegionError("The regions must be a list.")
    regions = []
    for item in data:
        if not isinstance(item, dict):
            raise RegionError("Each region must be an object.")
        try:
            regions.append(
                Region(
                    name=item["name"],
                    x=item["x"],
                    y=item["y"],
                    w=item["w"],
                    h=item["h"],
                    action=item.get("action", "speak"),
                    engine=item.get("engine", "rapidocr"),
                    mode=item.get("mode", "auto"),
                )
            )
        except KeyError as exc:
            raise RegionError(f"A region is missing {exc.args[0]!r}.") from exc
    return validate_regions(regions)


def crop_box(region: Region, width: int, height: int) -> tuple[int, int, int, int]:
    """Pixel box ``(left, top, right, bottom)`` of ``region`` in a frame; never empty."""
    if width < 1 or height < 1:
        raise ValueError("The frame is empty.")
    left = min(max(round(region.x * width), 0), width - 1)
    top = min(max(round(region.y * height), 0), height - 1)
    right = min(max(round((region.x + region.w) * width), left + 1), width)
    bottom = min(max(round((region.y + region.h) * height), top + 1), height)
    return left, top, right, bottom
