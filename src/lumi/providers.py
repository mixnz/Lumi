"""Translation providers: presets for OpenAI-compatible endpoints and a failover chain."""

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from lumi.config import ConfigError, Settings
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
    name: str
    base_url: str
    model: str
    api_key: str
    extra_body: dict = field(default_factory=dict)


def _env_name(provider: str, suffix: str) -> str:
    return f"LUMI_{provider.upper().replace('-', '_')}_{suffix}"


def _key_name(provider: str) -> str:
    return _env_name(provider, "API_KEY")


def resolve_chain(settings: Settings, env: Mapping[str, str]) -> list[ChainEntry]:
    """The providers to try in order; an empty list means nothing is configured.

    Each provider reads ``LUMI_<NAME>_API_KEY``, ``_MODEL`` and ``_BASE_URL`` (the first one
    also accepts ``LUMI_TRANSLATOR_API_KEY`` / ``_MODEL`` / ``_BASE_URL``). Without any provider
    name, ``LUMI_TRANSLATOR_BASE_URL`` + ``_MODEL`` describe one custom endpoint.
    """
    names = [n.strip().lower() for n in settings.translator_provider.split(",") if n.strip()]
    if not names:
        if not settings.translator_model:
            return []
        return [ChainEntry("custom", settings.translator_base_url, settings.translator_model, settings.translator_api_key)]
    chain = []
    for index, name in enumerate(names):
        preset = PRESETS.get(name)
        if preset is None:
            raise ConfigError(f"Unknown translator provider {name!r}; known: {', '.join(sorted(PRESETS))}.")
        first = index == 0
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
        chain.append(ChainEntry(name, base_url, model, key, preset.extra_body))
    return chain


def provider_status(env: Mapping[str, str]) -> list[dict]:
    """One entry per preset: whether it is configured, with its non-secret settings."""
    result = []
    for name, preset in PRESETS.items():
        has_key = bool(env.get(_key_name(name)))
        model = env.get(_env_name(name, "MODEL")) or preset.model
        base_url = env.get(_env_name(name, "BASE_URL")) or preset.base_url
        result.append(
            {
                "name": name,
                "local": not preset.needs_key,
                "configured": bool(model and base_url and (has_key or not preset.needs_key)),
                "has_key": has_key,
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
    """Tries translators in order; one that failed is skipped for ``cool_down`` seconds."""

    def __init__(
        self,
        translators: list[Translator],
        cool_down: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._translators = translators
        self._cool_down = cool_down
        self._clock = clock
        self._failed_at: dict[int, float] = {}

    def translate(self, text: str, glossary: dict[str, str], recent: list[tuple[str, str]]) -> str:
        now = self._clock()
        order = list(range(len(self._translators)))
        ready = [i for i in order if now - self._failed_at.get(i, -self._cool_down) >= self._cool_down]
        last_error: TranslationError | None = None
        for i in ready or order:
            try:
                return self._translators[i].translate(text, glossary, recent)
            except TranslationError as exc:
                self._failed_at[i] = self._clock()
                last_error = exc
        raise TranslationError(f"Every translation provider failed: {last_error}")


def build_translator(settings: Settings, env: Mapping[str, str]) -> Translator:
    chain = resolve_chain(settings, env)
    if not chain:
        return UnconfiguredTranslator()
    translators = [
        OpenAICompatTranslator(
            e.base_url, e.model, e.api_key, settings.translator_timeout, extra_body=e.extra_body
        )
        for e in chain
    ]
    return translators[0] if len(translators) == 1 else FailoverTranslator(translators)
