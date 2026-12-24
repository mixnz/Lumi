"""Translation settings saved by the user in ``data/engines.json``.

Every saved *entry* is one API key (or one server address) of one provider with its own label,
model, and two ticks: ``enabled`` (it takes part in translating) and ``cache`` (its answers are
remembered). Saving a key never turns it on. Models run on this PC are not stored here; only their two
ticks are (``local_flags``).

The file lives next to the application so a portable copy keeps its settings. It holds secrets:
it is git-ignored, the keys are never returned by the API, and only the local computer may
change it.
"""

import json
import os
import uuid
from pathlib import Path

from lumi.translate.providers import PRESETS

MAX_KEY_CHARS = 500
MAX_LABEL_CHARS = 60
MAX_MODEL_CHARS = 100
MAX_URL_CHARS = 300
MAX_ENTRIES = 50
LOCAL_PROVIDER = "local"  # the models Lumi runs itself; they are not added by hand


class EngineConfigError(ValueError):
    """The submitted settings or the settings file are not usable."""


def _provider(name: str) -> str:
    name = name.strip().lower()
    if name not in PRESETS or name == LOCAL_PROVIDER:
        choices = ", ".join(sorted(n for n in PRESETS if n != LOCAL_PROVIDER))
        raise EngineConfigError(f"Unknown translator provider {name!r}; known: {choices}.")
    return name


def _text(value: str, limit: int, what: str) -> str:
    value = value.strip()
    if len(value) > limit:
        raise EngineConfigError(f"The {what} is longer than {limit} characters.")
    return value


def _key(value: str) -> str:
    value = value.strip()
    if len(value) > MAX_KEY_CHARS or any(c.isspace() for c in value):
        raise EngineConfigError("The API key must be one piece of text without spaces or line breaks.")
    return value


def _url(value: str) -> str:
    value = value.strip()
    if value and (not value.startswith(("http://", "https://")) or len(value) > MAX_URL_CHARS):
        raise EngineConfigError(f"The address must start with http:// or https:// (at most {MAX_URL_CHARS} characters).")
    return value


def key_hint(key: str) -> str:
    """Enough of a key to tell two keys apart, never the key."""
    return ("…" + key[-4:]) if len(key) >= 12 else ("…" if key else "")


class EngineConfigStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def _read(self) -> dict:
        data = {}
        if self._path.exists():
            try:
                data = json.loads(self._path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise EngineConfigError(f"{self._path.name} is not valid JSON: {exc}") from exc
            if not isinstance(data, dict):
                raise EngineConfigError(f"{self._path.name} must contain a JSON object.")
        raw = data.get("entries") if isinstance(data.get("entries"), list) else []
        entries = [e for e in raw if isinstance(e, dict) and e.get("id") and e.get("provider") in PRESETS]
        flags = data.get("local_flags") if isinstance(data.get("local_flags"), dict) else {}
        return {"entries": entries, "local_flags": flags}

    def _write(self, data: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_name(self._path.name + ".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, self._path)

    # ------------------------------------------------------------------ cloud and server entries
    def entries(self) -> list[dict]:
        """Every saved entry in order (with its key: for building translators only, never for the API)."""
        return [
            {
                "id": str(e["id"]),
                "label": str(e.get("label", "")),
                "provider": e["provider"],
                "api_key": str(e.get("api_key", "")),
                "model": str(e.get("model", "")),
                "base_url": str(e.get("base_url", "")),
                "enabled": bool(e.get("enabled", False)),
                "cache": bool(e.get("cache", True)),
            }
            for e in self._read()["entries"]
        ]

    def public_entries(self) -> list[dict]:
        shown = []
        for e in self.entries():
            key = e.pop("api_key")
            shown.append({**e, "has_key": bool(key), "key_hint": key_hint(key)})
        return shown

    def add_entry(
        self, provider: str, label: str = "", api_key: str = "", model: str = "", base_url: str = "",
        enabled: bool = False, cache: bool = True,
    ) -> str:
        provider = _provider(provider)
        data = self._read()
        if len(data["entries"]) >= MAX_ENTRIES:
            raise EngineConfigError(f"At most {MAX_ENTRIES} entries.")
        same = sum(1 for e in data["entries"] if e["provider"] == provider)
        entry = {
            "id": uuid.uuid4().hex[:8],
            "label": _text(label, MAX_LABEL_CHARS, "label") or f"{provider} {same + 1}",
            "provider": provider,
            "api_key": _key(api_key),
            "model": _text(model, MAX_MODEL_CHARS, "model name"),
            "base_url": _url(base_url),
            "enabled": bool(enabled),
            "cache": bool(cache),
        }
        data["entries"].append(entry)
        self._write(data)
        return entry["id"]

    def update_entry(
        self, entry_id: str, label: str | None = None, api_key: str | None = None, model: str | None = None,
        base_url: str | None = None, enabled: bool | None = None, cache: bool | None = None,
    ) -> None:
        """Change what is given; ``api_key=None`` keeps the saved key."""
        data = self._read()
        entry = next((e for e in data["entries"] if e["id"] == entry_id), None)
        if entry is None:
            raise EngineConfigError("There is no such entry.")
        if label is not None:
            entry["label"] = _text(label, MAX_LABEL_CHARS, "label") or entry.get("label", "")
        if api_key is not None:
            entry["api_key"] = _key(api_key)
        if model is not None:
            entry["model"] = _text(model, MAX_MODEL_CHARS, "model name")
        if base_url is not None:
            entry["base_url"] = _url(base_url)
        if enabled is not None:
            entry["enabled"] = bool(enabled)
        if cache is not None:
            entry["cache"] = bool(cache)
        self._write(data)

    def remove_entry(self, entry_id: str) -> None:
        data = self._read()
        kept = [e for e in data["entries"] if e["id"] != entry_id]
        if len(kept) == len(data["entries"]):
            raise EngineConfigError("There is no such entry.")
        data["entries"] = kept
        self._write(data)

    # ------------------------------------------------------------------ models run on this PC
    def local_flags(self, model_id: str) -> dict[str, bool]:
        raw = self._read()["local_flags"].get(model_id, {})
        raw = raw if isinstance(raw, dict) else {}
        return {"enabled": bool(raw.get("enabled", False)), "cache": bool(raw.get("cache", True))}

    def set_local_flags(self, model_id: str, enabled: bool | None = None, cache: bool | None = None) -> None:
        data = self._read()
        flags = self.local_flags(model_id)
        if enabled is not None:
            flags["enabled"] = bool(enabled)
        if cache is not None:
            flags["cache"] = bool(cache)
        data["local_flags"][model_id] = flags
        self._write(data)

    def any_enabled(self, local_ids: list[str]) -> bool:
        return any(e["enabled"] for e in self.entries()) or any(self.local_flags(m)["enabled"] for m in local_ids)

    def as_env(self) -> dict[str, str]:
        """The saved entries as ``LUMI_TRANSLATOR_ENTRIES`` (they override the process environment)."""
        entries = self.entries()
        return {"LUMI_TRANSLATOR_ENTRIES": json.dumps(entries)} if entries else {}
