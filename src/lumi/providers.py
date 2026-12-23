"""Translation providers: presets for OpenAI-compatible endpoints and a failover chain."""

import json
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from lumi.config import ConfigError, Settings
from lumi.translation_cache import CachedTranslator, TranslationCache
from lumi.translator import OpenAICompatTranslator, TranslationError, Translator


@dataclass(frozen=True)
class Preset:
    base_url: str
    model: str = ""  # empty: the user must name a model
    needs_key: bool = True
    extra_body: dict = field(default_factory=dict)


# Only the default models that were actually tried are filled in.
PRESETS: dict[str, Preset] = {
    "deepseek": Preset("https://api.deepseek.com", "deepseek-flash"),
    "gemini": Preset("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3.5-flash-lite"),
    "openai": Preset("https://api.openai.com/v1"),
    "openrouter": Preset("https://openrouter.ai/api/v1"),
    "groq": Preset("https://api.groq.com/openai/v1"),
    "mistral": Preset("https://api.mistral.ai/v1"),
    "together": Preset("https://api.together.xyz/v1"),
    "ollama": Preset("http://127.0.0.1:11434/v1", needs_key=False),
    "lmstudio": Preset("http://127.0.0.1:1234/v1", needs_key=False),
    "llamacpp": Preset("http://127.0.0.1:8080/v1", needs_key=False),
    "local": Preset("http://127.0.0.1:18780/v1", "local", needs_key=False),  # the model Lumi runs itself (local_llm.py)
    "custom": Preset("", needs_key=False),  # any other OpenAI-compatible server: set its address
}


@dataclass(frozen=True)
class ChainEntry:
    name: str  # the provider
    base_url: str
    model: str
    api_key: str
    extra_body: dict = field(default_factory=dict)
    label: str = ""  # what the user called this saved key, for messages
    cache: bool = True  # whether this entry's answers are remembered


def _env_name(provider: str, suffix: str) -> str:
    return f"LUMI_{provider.upper().replace('-', '_')}_{suffix}"


def _key_name(provider: str) -> str:
    return _env_name(provider, "API_KEY")


def _entries_from(env: Mapping[str, str]) -> list[dict]:
    """The saved entries (``LUMI_TRANSLATOR_ENTRIES``, a JSON list written by ``EngineConfigStore``)."""
    raw = env.get("LUMI_TRANSLATOR_ENTRIES", "")
    if not raw:
        return []
    try:
        return [item for item in json.loads(raw) if isinstance(item, dict)]
    except (ValueError, TypeError) as exc:
        raise ConfigError(f"LUMI_TRANSLATOR_ENTRIES is not a JSON list: {exc}") from exc


def _saved_entry(item: dict, model: str = "") -> ChainEntry:
    """A saved entry (one API key with its model and address) as a chain element."""
    provider = str(item.get("provider", "")).strip().lower()
    preset = PRESETS.get(provider)
    label = str(item.get("label", "")) or provider
    if preset is None:
        raise ConfigError(f"{label}: unknown translator provider {provider!r}.")
    model = model or str(item.get("model", "")) or preset.model
    if not model:
        raise ConfigError(f"{label}: name a model.")
    key = str(item.get("api_key", ""))
    if preset.needs_key and not key:
        raise ConfigError(f"{label} needs an API key.")
    base_url = str(item.get("base_url", "")) or preset.base_url
    if not base_url:
        raise ConfigError(f"{label} needs an address.")
    return ChainEntry(provider, base_url, model, key, preset.extra_body, label, bool(item.get("cache", True)))


def resolve_chain(settings: Settings, env: Mapping[str, str]) -> list[ChainEntry]:
    """The translators to use, in order; an empty list means nothing is configured.

    Without a provider name the saved entries that are switched on are used (they take turns).
    A provider name (a profile's choice, or the local model as application default) uses the saved
    entries of that provider, else ``LUMI_<NAME>_API_KEY`` / ``_MODEL`` / ``_BASE_URL`` from the
    environment (the first name also accepts ``LUMI_TRANSLATOR_API_KEY`` / ``_MODEL`` / ``_BASE_URL``).
    Without any name and entry, ``LUMI_TRANSLATOR_BASE_URL`` + ``_MODEL`` describe one custom endpoint.
    """
    entries = _entries_from(env)
    names = [n.strip().lower() for n in settings.translator_provider.split(",") if n.strip()]
    if not names:
        chosen = [e for e in entries if e.get("enabled")]
        if chosen:
            return [_saved_entry(e) for e in chosen]
        if not settings.translator_model:
            return []
        return [ChainEntry("custom", settings.translator_base_url, settings.translator_model, settings.translator_api_key)]
    chain = []
    for index, name in enumerate(names):
        own = [e for e in entries if str(e.get("provider", "")).strip().lower() == name]
        if own:
            chain += [_saved_entry(e, settings.translator_model if index == 0 else "") for e in own]
        else:
            chain.append(_entry(settings, env, name, index == 0))
    return chain


def _entry(settings: Settings, env: Mapping[str, str], name: str, first: bool) -> ChainEntry:
    preset = PRESETS.get(name)
    if preset is None:
        raise ConfigError(f"Unknown translator provider {name!r}; known: {', '.join(sorted(PRESETS))}.")
    model = env.get(_env_name(name, "MODEL")) or (env.get("LUMI_TRANSLATOR_MODEL") if first else "") or preset.model
    if not model:
        raise ConfigError(
            f"Provider {name!r} has no default model: set {_env_name(name, 'MODEL')} (or LUMI_TRANSLATOR_MODEL)."
        )
    key = env.get(_key_name(name), "") or (settings.translator_api_key if first else "")
    if preset.needs_key and not key:
        raise ConfigError(f"Provider {name!r} needs an API key: set {_key_name(name)}.")
    base_url = (
        env.get(_env_name(name, "BASE_URL")) or (env.get("LUMI_TRANSLATOR_BASE_URL") if first else "") or preset.base_url
    )
    if not base_url:
        raise ConfigError(f"Provider {name!r} needs an address: set {_env_name(name, 'BASE_URL')}.")
    return ChainEntry(name, base_url, model, key, preset.extra_body)


def provider_status(env: Mapping[str, str]) -> list[dict]:
    """One item per preset: whether it can be used, with its non-secret settings."""
    entries = _entries_from(env)
    result = []
    for name, preset in PRESETS.items():
        own = [e for e in entries if str(e.get("provider", "")).strip().lower() == name]
        has_key = bool(env.get(_key_name(name))) or any(e.get("api_key") for e in own)
        model = env.get(_env_name(name, "MODEL")) or preset.model
        base_url = env.get(_env_name(name, "BASE_URL")) or preset.base_url
        result.append(
            {
                "name": name,
                "local": not preset.needs_key,
                "configured": bool(own) or bool(model and base_url and (has_key or not preset.needs_key)),
                "has_key": has_key,
                "key_count": len(own),
                "model": model,
                "base_url": base_url,
                "default_model": preset.model,
                "default_base_url": preset.base_url,
            }
        )
    return result


class UnconfiguredTranslator:
    """Stands in until a translator is chosen: every line reports what to do."""

    def translate(self, text: str, glossary: dict[str, str], recent: list[tuple[str, str]]) -> str:
        raise TranslationError("No translator is configured: open Engines and add one.")


class FailoverTranslator:
    """Tries translators one after another; one that failed is skipped for ``cool_down`` seconds.

    With ``rotate`` every call starts at the next translator, so they take turns and, after the
    last one, the first is used again. Without it the first one that works is always used.
    """

    def __init__(
        self,
        translators: list[Translator],
        cool_down: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
        rotate: bool = False,
    ) -> None:
        self._translators = translators
        self._cool_down = cool_down
        self._clock = clock
        self._rotate = rotate
        self._lock = threading.Lock()
        self._turn = 0
        self._failed_at: dict[int, float] = {}

    def _order(self) -> list[int]:
        count = len(self._translators)
        with self._lock:
            first = self._turn % count if self._rotate else 0
            if self._rotate:
                self._turn += 1
            now = self._clock()
            order = [(first + step) % count for step in range(count)]
            ready = [i for i in order if now - self._failed_at.get(i, -self._cool_down) >= self._cool_down]
        return ready or order

    def translate(self, text: str, glossary: dict[str, str], recent: list[tuple[str, str]]) -> str:
        last_error: TranslationError | None = None
        for i in self._order():
            try:
                return self._translators[i].translate(text, glossary, recent)
            except TranslationError as exc:
                with self._lock:
                    self._failed_at[i] = self._clock()
                last_error = exc
        raise TranslationError(f"Every translation provider failed: {last_error}")


def build_translator(
    settings: Settings,
    env: Mapping[str, str],
    cache: TranslationCache | None = None,
    cache_enabled: Callable[[], bool] = lambda: True,
) -> Translator:
    """The translator the settings describe.

    The saved entries that are switched on take turns; a named provider (or a list of names) is a
    primary followed by fallbacks. ``cache`` remembers answers of the entries that have caching
    switched on, while ``cache_enabled()`` is the master switch.
    """
    chain = resolve_chain(settings, env)
    if not chain:
        return UnconfiguredTranslator()
    translators = []
    for e in chain:
        translator = OpenAICompatTranslator(e.base_url, e.model, e.api_key, settings.translator_timeout, extra_body=e.extra_body)
        if cache is not None:
            translator = CachedTranslator(translator, cache, e.name, e.model, lambda e=e: e.cache and cache_enabled())
        translators.append(translator)
    if len(translators) == 1:
        return translators[0]
    named = any(n.strip() for n in settings.translator_provider.split(","))
    return FailoverTranslator(translators, rotate=not named)
