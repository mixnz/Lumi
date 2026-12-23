"""Remembers translations so a line that comes back is not translated again.

``TranslationCache`` keeps the lines in a small SQLite file. ``CacheConfig`` says whether the cache is
used: one master switch, and each saved key (a translator entry) has its own tick.
``CachedTranslator`` puts the decision around one translator.

The answer to a line is remembered per provider and model, and it does not depend on the lines
spoken before it (the point of a cache); a line with a different glossary match is a different entry.
"""

import hashlib
import json
import os
import sqlite3
import threading
import time
from collections.abc import Callable
from pathlib import Path

from lumi.translator import Translator, relevant_glossary

MAX_ENTRIES = 20000


class CacheConfigError(ValueError):
    pass


class CacheConfig:
    """The master switch of the translation cache (each saved key also has its own cache tick)."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._enabled = True
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if isinstance(data, dict) and isinstance(data.get("enabled"), bool):
            self._enabled = data["enabled"]

    def enabled(self) -> bool:
        return self._enabled

    def save(self, enabled: bool) -> None:
        if not isinstance(enabled, bool):
            raise CacheConfigError("Use true or false.")
        with self._lock:
            self._enabled = enabled
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temp = self._path.with_name(self._path.name + ".tmp")
            temp.write_text(json.dumps({"enabled": enabled}), encoding="utf-8")
            os.replace(temp, self._path)


class TranslationCache:
    def __init__(self, path: Path | None, max_entries: int = MAX_ENTRIES) -> None:
        """``path`` None keeps the lines in memory only."""
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
        self._max = max_entries
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path) if path is not None else ":memory:", check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS lines (key TEXT PRIMARY KEY, provider TEXT NOT NULL, "
            "vietnamese TEXT NOT NULL, used REAL NOT NULL)"
        )
        self._db.execute("CREATE INDEX IF NOT EXISTS lines_provider ON lines (provider)")
        self._db.commit()

    def get(self, key: str) -> str | None:
        with self._lock:
            row = self._db.execute("SELECT vietnamese FROM lines WHERE key = ?", (key,)).fetchone()
            if row is None:
                return None
            self._db.execute("UPDATE lines SET used = ? WHERE key = ?", (time.time(), key))
            self._db.commit()
            return row[0]

    def put(self, key: str, provider: str, vietnamese: str) -> None:
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO lines (key, provider, vietnamese, used) VALUES (?, ?, ?, ?)",
                (key, provider, vietnamese, time.time()),
            )
            (count,) = self._db.execute("SELECT COUNT(*) FROM lines").fetchone()
            if count > self._max:
                self._db.execute(
                    "DELETE FROM lines WHERE key IN (SELECT key FROM lines ORDER BY used LIMIT ?)",
                    (count - self._max,),
                )
            self._db.commit()

    def count(self) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM lines").fetchone()[0]

    def clear(self, provider: str | None = None) -> None:
        with self._lock:
            if provider is None:
                self._db.execute("DELETE FROM lines")
            else:
                self._db.execute("DELETE FROM lines WHERE provider = ?", (provider,))
            self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()


def cache_key(provider: str, model: str, text: str, glossary: dict[str, str]) -> str:
    material = json.dumps([provider, model, text, sorted(relevant_glossary(text, glossary).items())], ensure_ascii=False)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class CachedTranslator:
    def __init__(
        self, inner: Translator, cache: TranslationCache, provider: str, model: str, is_on: Callable[[], bool]
    ) -> None:
        self._inner = inner
        self._cache = cache
        self._provider = provider
        self._model = model
        self._is_on = is_on

    def translate(self, text: str, glossary: dict[str, str], recent: list[tuple[str, str]]) -> str:
        if not self._is_on():
            return self._inner.translate(text, glossary, recent)
        key = cache_key(self._provider, self._model, text, glossary)
        known = self._cache.get(key)
        if known is not None:
            return known
        answer = self._inner.translate(text, glossary, recent)
        if answer.strip():
            self._cache.put(key, self._provider, answer)
        return answer
