"""Developer mode (``data/developer.json``): a read log on disk and reading details on the overlay."""

import json
import os
from pathlib import Path

from lumi.events import SubtitleEvent


class DeveloperConfig:
    def __init__(self, path: Path) -> None:
        self._path = path

    def enabled(self) -> bool:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return isinstance(data, dict) and data.get("enabled") is True

    def save(self, enabled: bool) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_name(self._path.name + ".tmp")
        temp.write_text(json.dumps({"enabled": bool(enabled)}), encoding="utf-8")
        os.replace(temp, self._path)


def overlay_rows(event: SubtitleEvent) -> list[str]:
    """What the overlay shows for a line in developer mode: English, Vietnamese, then the scores there are."""
    rows = [event.english] if event.english != event.vietnamese else []
    rows.append(event.vietnamese)
    info = event.info
    if info is not None:
        scores = [("Độ tự tin", info.confidence), ("Điểm từ điển", info.quality)]
        found = " · ".join(f"{label} {value:.2f}" for label, value in scores if value is not None)
        if found:
            rows.append(found)
    return rows
