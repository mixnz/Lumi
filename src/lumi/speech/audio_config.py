"""Audio settings saved in ``data/audio.json``: lowering the other programs while Lumi speaks."""

import json
import os
from pathlib import Path

DEFAULT_LEVEL = 25  # percent of their own volume the other programs keep


class AudioConfigError(ValueError):
    pass


class DuckConfig:
    def __init__(self, path: Path) -> None:
        self._path = path

    def _read(self) -> dict:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def enabled(self) -> bool:
        value = self._read().get("duck_enabled", True)
        return value if isinstance(value, bool) else True

    def level(self) -> int:
        value = self._read().get("duck_level", DEFAULT_LEVEL)
        return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 100 else DEFAULT_LEVEL

    def save(self, enabled: bool, level: int) -> None:
        if not isinstance(level, int) or isinstance(level, bool) or not 0 <= level <= 100:
            raise AudioConfigError("The remaining volume must be a whole number from 0 to 100.")
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_name(self._path.name + ".tmp")
        temp.write_text(json.dumps({"duck_enabled": bool(enabled), "duck_level": level}), encoding="utf-8")
        os.replace(temp, self._path)
