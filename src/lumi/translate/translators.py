"""The translators of the running application: the default one, those profiles ask for, and the saved entries."""

import json
import time
from collections.abc import Callable

from lumi.config import ConfigError, Settings
from lumi.translate.engine_config import EngineConfigStore
from lumi.translate.local_llm import LocalLlm
from lumi.profiles import Profile, ProfileError
from lumi.translate.providers import UnconfiguredTranslator, build_translator, provider_status
from lumi.translate.translation_cache import TranslationCache
from lumi.translate.translator import TranslationError, Translator


class TranslatorHub:
    """``translator`` is a fixed default translator (tests); None builds it from the engine settings.
    ``factory(provider, model)`` builds the translator a profile asks for; without one, translators are
    built from ``base_env`` overlaid with the saved engine settings."""

    def __init__(
        self,
        cache: TranslationCache,
        base_env: dict,
        translator: Translator | None = None,
        factory: Callable[[str, str], Translator] | None = None,
        engine_config: EngineConfigStore | None = None,
        local_llm: LocalLlm | None = None,
    ) -> None:
        self._cache = cache
        self._base_env = base_env
        self._fixed = translator
        self._factory = factory if factory is not None or engine_config is None else self._build
        self._engine_config = engine_config
        self._local_llm = local_llm
        self._by_choice: dict[tuple[str, str], Translator] = {}
        self.default = self._build_default()

    # ------------------------------------------------------------------ building
    def _local_entries(self) -> list[dict]:
        """The models run on this PC as translator entries (their servers may or may not be running)."""
        found = []
        for model in self._local_llm.models() if self._local_llm is not None else []:
            config = self._engine_config
            flags = config.local_flags(model["id"]) if config is not None else {"enabled": False, "cache": True}
            found.append(
                {
                    "id": "local:" + model["id"], "label": model["title"], "provider": "local", "api_key": "",
                    "model": model["id"], "base_url": f"http://127.0.0.1:{model['port']}/v1", **flags,
                }
            )
        return found

    def _env(self) -> dict:
        saved = self._engine_config.as_env() if self._engine_config is not None else {}
        env = {**self._base_env, **saved}
        extra = self._local_entries()
        if extra:
            env["LUMI_TRANSLATOR_ENTRIES"] = json.dumps(json.loads(env.get("LUMI_TRANSLATOR_ENTRIES", "[]")) + extra)
        return env

    def _build(self, provider: str, model: str) -> Translator:
        env = self._env()
        if provider:
            env["LUMI_TRANSLATOR_PROVIDER"] = provider
        if model:
            env["LUMI_TRANSLATOR_MODEL"] = model
        return build_translator(Settings.from_env(env), env, self._cache)

    def _build_default(self) -> Translator:
        if self._fixed is not None:
            return self._fixed
        try:
            return self._factory("", "") if self._factory else UnconfiguredTranslator()
        except ConfigError:
            return UnconfiguredTranslator()

    # ------------------------------------------------------------------ use
    def for_profile(self, profile: Profile) -> Translator:
        """The profile's own choice, else the default; raises ``ProfileError`` when it cannot be used."""
        if not profile.translator_provider and not profile.translator_model:
            return self.default
        if self._factory is None:
            raise ProfileError("This setup cannot choose a translator per profile.")
        key = (profile.translator_provider, profile.translator_model)
        if key not in self._by_choice:
            try:
                self._by_choice[key] = self._factory(*key)
            except ConfigError as exc:
                raise ProfileError(str(exc)) from exc
        return self._by_choice[key]

    def rebuild(self) -> None:
        """After the engine settings changed: forget the built translators."""
        self._by_choice.clear()
        self.default = self._build_default()

    def config_warning(self) -> str | None:
        """Why an entry that is switched on cannot be used yet, if so."""
        if self._fixed is None and self._factory is not None:
            try:
                self._factory("", "")
            except ConfigError as exc:
                return str(exc)
        return None

    # ------------------------------------------------------------------ the saved entries
    def entry_items(self) -> list[dict]:
        """Saved keys and the models of this PC as one list: what is switched on, what is cached."""
        config = self._engine_config
        saved = [{**e, "kind": "cloud"} for e in (config.public_entries() if config is not None else [])]
        mine = []
        by_id = {m["id"]: m for m in (self._local_llm.models() if self._local_llm is not None else [])}
        for entry in self._local_entries():
            model = by_id[entry["model"]]
            mine.append(
                {
                    "id": entry["id"], "kind": "local", "label": entry["label"], "provider": "local", "model": entry["model"],
                    "base_url": "", "has_key": False, "key_hint": "", "enabled": entry["enabled"], "cache": entry["cache"],
                    "state": model["state"], "error": model["error"],
                }
            )
        return saved + mine

    def providers(self) -> list[dict]:
        """The providers a key or server address can be added for."""
        return [t for t in provider_status(self._env()) if t["name"] != "local"]

    def test_entry(self, entry_id: str) -> dict:
        """Translate one short line with that entry only, without the cache."""
        started = time.perf_counter()
        try:
            env = self._env()
            chosen = [e for e in json.loads(env.get("LUMI_TRANSLATOR_ENTRIES", "[]")) if e.get("id") == entry_id]
            if not chosen:
                raise TranslationError("There is no such entry.")
            env["LUMI_TRANSLATOR_ENTRIES"] = json.dumps([{**chosen[0], "enabled": True}])
            env.pop("LUMI_TRANSLATOR_PROVIDER", None)
            env.pop("LUMI_TRANSLATOR_MODEL", None)
            text = build_translator(Settings.from_env(env), env).translate("Hello.", [])  # no cache: it must really ask
        except (ConfigError, TranslationError) as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "text": text, "ms": round((time.perf_counter() - started) * 1000)}
