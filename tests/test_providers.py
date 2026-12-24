import pytest

from lumi.config import ConfigError, Settings
from lumi.translate.providers import PRESETS, FailoverTranslator, build_translator, resolve_chain
from lumi.translate.translator import OpenAICompatTranslator, TranslationError


def _settings(**env):
    return Settings.from_env(env)


def test_presets_are_openai_compatible_urls():
    assert {"deepseek", "gemini", "openai", "openrouter", "groq", "ollama", "llamacpp"} <= set(PRESETS)
    for name, preset in PRESETS.items():
        assert preset.base_url.startswith("http") or name == "custom"


def test_no_provider_is_a_single_custom_endpoint():
    chain = resolve_chain(_settings(LUMI_TRANSLATOR_BASE_URL="http://x/v1", LUMI_TRANSLATOR_MODEL="m"), {})
    assert [(e.name, e.base_url, e.model) for e in chain] == [("custom", "http://x/v1", "m")]


def test_provider_supplies_url_and_default_model_with_overrides():
    env = {"LUMI_TRANSLATOR_PROVIDER": "deepseek", "LUMI_TRANSLATOR_API_KEY": "k"}
    entry = resolve_chain(_settings(**env), env)[0]
    assert entry.base_url == PRESETS["deepseek"].base_url
    assert entry.model == PRESETS["deepseek"].model and entry.api_key == "k"
    env["LUMI_TRANSLATOR_MODEL"] = "other"
    assert resolve_chain(_settings(**env), env)[0].model == "other"


def test_chain_uses_per_provider_keys_and_order():
    env = {
        "LUMI_TRANSLATOR_PROVIDER": "deepseek, gemini",
        "LUMI_DEEPSEEK_API_KEY": "a",
        "LUMI_GEMINI_API_KEY": "b",
    }
    chain = resolve_chain(_settings(**env), env)
    assert [(e.name, e.api_key) for e in chain] == [("deepseek", "a"), ("gemini", "b")]


def test_unknown_provider_and_missing_model_are_config_errors():
    with pytest.raises(ConfigError):
        resolve_chain(_settings(LUMI_TRANSLATOR_PROVIDER="nope"), {"LUMI_TRANSLATOR_PROVIDER": "nope"})
    env = {"LUMI_TRANSLATOR_PROVIDER": "openai", "LUMI_OPENAI_API_KEY": "k"}
    with pytest.raises(ConfigError, match="LUMI_TRANSLATOR_MODEL"):
        resolve_chain(_settings(**env), env)


def test_cloud_provider_without_key_is_a_config_error():
    env = {"LUMI_TRANSLATOR_PROVIDER": "deepseek"}
    with pytest.raises(ConfigError, match="LUMI_DEEPSEEK_API_KEY"):
        resolve_chain(_settings(**env), env)


def test_local_provider_needs_no_key():
    env = {"LUMI_TRANSLATOR_PROVIDER": "ollama", "LUMI_TRANSLATOR_MODEL": "m"}
    assert resolve_chain(_settings(**env), env)[0].api_key == ""


def test_build_translator_single_and_chain():
    env = {"LUMI_TRANSLATOR_PROVIDER": "deepseek", "LUMI_TRANSLATOR_API_KEY": "k"}
    assert isinstance(build_translator(_settings(**env), env), OpenAICompatTranslator)
    env = {"LUMI_TRANSLATOR_PROVIDER": "deepseek,ollama", "LUMI_DEEPSEEK_API_KEY": "k", "LUMI_OLLAMA_MODEL": "m"}
    assert isinstance(build_translator(_settings(**env), env), FailoverTranslator)


class _Fake:
    def __init__(self, result):
        self.result, self.calls = result, 0

    def translate(self, text, recent):
        self.calls += 1
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def test_failover_uses_the_next_translator_after_a_failure():
    bad, good = _Fake(TranslationError("down")), _Fake("Xin chào.")
    chain = FailoverTranslator([bad, good])
    assert chain.translate("Hi", []) == "Xin chào."
    assert (bad.calls, good.calls) == (1, 1)


def test_failover_skips_a_failed_translator_for_a_cool_down():
    clock = [0.0]
    bad, good = _Fake(TranslationError("down")), _Fake("ok")
    chain = FailoverTranslator([bad, good], cool_down=30.0, clock=lambda: clock[0])
    chain.translate("a", [])
    chain.translate("b", [])
    assert bad.calls == 1  # skipped while cooling down
    clock[0] = 31.0
    chain.translate("c", [])
    assert bad.calls == 2


def test_failover_raises_when_every_translator_fails():
    chain = FailoverTranslator([_Fake(TranslationError("a")), _Fake(TranslationError("b"))])
    with pytest.raises(TranslationError):
        chain.translate("Hi", [])


def test_each_provider_can_have_its_own_address():
    env = {
        "LUMI_TRANSLATOR_PROVIDER": "ollama,llamacpp",
        "LUMI_OLLAMA_MODEL": "a",
        "LUMI_OLLAMA_BASE_URL": "http://10.0.0.5:11434/v1",
        "LUMI_LLAMACPP_MODEL": "b",
    }
    chain = resolve_chain(_settings(**env), env)
    assert [e.base_url for e in chain] == ["http://10.0.0.5:11434/v1", PRESETS["llamacpp"].base_url]


def test_custom_provider_needs_an_address():
    env = {"LUMI_TRANSLATOR_PROVIDER": "custom", "LUMI_CUSTOM_MODEL": "m"}
    with pytest.raises(ConfigError, match="LUMI_CUSTOM_BASE_URL"):
        resolve_chain(_settings(**env), env)
    env["LUMI_CUSTOM_BASE_URL"] = "http://srv/v1"
    assert resolve_chain(_settings(**env), env)[0].base_url == "http://srv/v1"


def test_nothing_configured_gives_an_empty_chain_and_a_translator_that_explains():
    from lumi.translate.providers import UnconfiguredTranslator

    assert resolve_chain(_settings(), {}) == []
    translator = build_translator(_settings(), {})
    assert isinstance(translator, UnconfiguredTranslator)
    with pytest.raises(TranslationError, match="Engines"):
        translator.translate("Hi", [])


def test_provider_status_tells_what_is_configured():
    from lumi.translate.providers import provider_status

    env = {"LUMI_DEEPSEEK_API_KEY": "k", "LUMI_OLLAMA_MODEL": "m"}
    by_name = {s["name"]: s for s in provider_status(env)}
    assert by_name["deepseek"]["configured"] is True and by_name["deepseek"]["has_key"] is True
    assert by_name["deepseek"]["model"] == PRESETS["deepseek"].model
    assert by_name["gemini"]["configured"] is False and by_name["gemini"]["has_key"] is False
    assert by_name["openai"]["configured"] is False  # key and model missing
    assert by_name["ollama"]["configured"] is True and by_name["ollama"]["local"] is True
    assert by_name["custom"]["configured"] is False
    assert all("api_key" not in s for s in by_name.values())
