"""Remembers which speech engine was loaded last, so the next start loads it again."""

import json
import os
from pathlib import Path


class VoiceChoice:
    def __init__(self, path: Path, allowed: tuple[str, ...]) -> None:
        self._path = path
        self._allowed = allowed

    def get(self) -> str | None:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        engine = data.get("engine") if isinstance(data, dict) else None
        return engine if engine in self._allowed else None

    def set(self, engine: str) -> None:
        if engine not in self._allowed:
            return
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temp = self._path.with_name(self._path.name + ".tmp")
            temp.write_text(json.dumps({"engine": engine}), encoding="utf-8")
            os.replace(temp, self._path)
        except OSError:
            pass  # not remembering is not worth failing a load
