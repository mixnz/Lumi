"""Engine settings saved by the user (API keys, models, endpoints) in ``data/engines.json``.

The file lives next to the application so a portable copy keeps its settings. It holds secrets:
it is git-ignored, the keys are never returned by the API, and only the local computer may
change it.
"""

import json
import os
from pathlib import Path

from lumi.providers import PRESETS

MAX_KEY_CHARS = 500
MAX_MODEL_CHARS = 100
MAX_URL_CHARS = 300


class EngineConfigError(ValueError):
    """The submitted engine settings or the settings file are not usable."""


def _env_name(provider: str, suffix: str) -> str:
    return f"LUMI_{provider.upper().replace('-', '_')}_{suffix}"


def _known(name: str) -> str:
    name = name.strip().lower()
    if name not in PRESETS:
        raise EngineConfigError(f"Unknown translator provider {name!r}; known: {', '.join(sorted(PRESETS))}.")
    return name


class EngineConfigStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def _read(self) -> dict:
        if not self._path.exists():
            return {"default_provider": "", "providers": {}}
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise EngineConfigError(f"{self._path.name} is not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise EngineConfigError(f"{self._path.name} must contain a JSON object.")
        providers = data.get("providers") if isinstance(data.get("providers"), dict) else {}
        return {"default_provider": str(data.get("default_provider", "")), "providers": providers}

    def _write(self, data: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_name(self._path.name + ".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, self._path)

    def providers(self) -> dict[str, dict[str, str]]:
        """``{name: {api_key, model, base_url}}`` for every configured provider."""
        found = {}
        for name, item in self._read()["providers"].items():
            if name in PRESETS and isinstance(item, dict):
                found[name] = {k: str(item.get(k, "")) for k in ("api_key", "model", "base_url")}
        return found

    def default_provider(self) -> str:
        return self._read()["default_provider"]

    def set_provider(
        self, name: str, api_key: str | None = None, model: str = "", base_url: str = ""
    ) -> None:
        """Save a provider. ``api_key=None`` keeps the stored key, ``""`` removes it."""
        name = _known(name)
        model, base_url = model.strip(), base_url.strip()
        if len(model) > MAX_MODEL_CHARS:
            raise EngineConfigError(f"The model name is longer than {MAX_MODEL_CHARS} characters.")
        if base_url and (not base_url.startswith(("http://", "https://")) or len(base_url) > MAX_URL_CHARS):
            raise EngineConfigError(f"The address must start with http:// or https:// (at most {MAX_URL_CHARS} characters).")
        if api_key is not None:
            api_key = api_key.strip()
            if len(api_key) > MAX_KEY_CHARS or any(c.isspace() for c in api_key):
                raise EngineConfigError("The API key must be one piece of text without spaces or line breaks.")
        data = self._read()
        old = data["providers"].get(name, {})
        data["providers"][name] = {
            "api_key": str(old.get("api_key", "")) if api_key is None else api_key,
            "model": model,
            "base_url": base_url,
        }
        self._write(data)

    def remove_provider(self, name: str) -> None:
        name = _known(name)
        data = self._read()
        data["providers"].pop(name, None)
        chain = [n for n in data["default_provider"].split(",") if n and n != name]
        data["default_provider"] = ",".join(chain)
        self._write(data)

    def set_default(self, chain: str) -> None:
        names = [_known(n) for n in chain.split(",") if n.strip()]
        data = self._read()
        data["default_provider"] = ",".join(names)
        self._write(data)

    def as_env(self) -> dict[str, str]:
        """The saved settings as ``LUMI_*`` variables (they override the process environment)."""
        env = {}
        for name, item in self.providers().items():
            for field, suffix in (("api_key", "API_KEY"), ("model", "MODEL"), ("base_url", "BASE_URL")):
                if item[field]:
                    env[_env_name(name, suffix)] = item[field]
        default = self.default_provider()
        if default:
            env["LUMI_TRANSLATOR_PROVIDER"] = default
        return env
