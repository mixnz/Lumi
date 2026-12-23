"""Settings of the in-game subtitle, saved in ``data/overlay.json``."""

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

LIMITS = {"lines": (2, 5), "font_size": (14, 72), "background": (0, 100), "offset": (-50, 50)}


class OverlayConfigError(ValueError):
    pass


@dataclass(frozen=True)
class OverlaySettings:
    enabled: bool = False  # off until the user switches it on
    lines: int = 2  # how many lines stay on screen at most
    font_size: int = 28
    background: int = 70  # percent opacity of the dark box behind a line
    offset: int = 0  # percent of the captured height to move the subtitle up (negative: down)


def _number(data: dict, key: str, default: int) -> int:
    value = data.get(key, default)
    low, high = LIMITS[key]
    return value if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high else default


class OverlayConfig:
    def __init__(self, path: Path) -> None:
        self._path = path

    def get(self) -> OverlaySettings:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        default = OverlaySettings()
        enabled = data.get("enabled", default.enabled)
        return OverlaySettings(
            enabled=enabled if isinstance(enabled, bool) else default.enabled,
            lines=_number(data, "lines", default.lines),
            font_size=_number(data, "font_size", default.font_size),
            background=_number(data, "background", default.background),
            offset=_number(data, "offset", default.offset),
        )

    def save(self, settings: OverlaySettings) -> OverlaySettings:
        if not isinstance(settings.enabled, bool):
            raise OverlayConfigError("enabled must be true or false.")
        for key, (low, high) in LIMITS.items():
            value = getattr(settings, key)
            if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
                raise OverlayConfigError(f"{key} must be a whole number from {low} to {high}.")
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_name(self._path.name + ".tmp")
        temp.write_text(json.dumps(asdict(settings)), encoding="utf-8")
        os.replace(temp, self._path)
        return settings
