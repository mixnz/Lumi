import json

import pytest

from lumi.config import ConfigError, Settings
from lumi.providers import FailoverTranslator, build_translator, resolve_chain
from lumi.translation_cache import CachedTranslator, TranslationCache
from lumi.translator import OpenAICompatTranslator, TranslationError


class Named:
    def __init__(self, name, fail=False):
        self.name, self.fail, self.calls = name, fail, 0

    def translate(self, text, glossary, recent):
        self.calls += 1
        if self.fail:
            raise TranslationError("limit")
        return self.name


class Clock:
    now = 0.0


def test_rotation_goes_through_every_translator_then_starts_over():
    rotating = FailoverTranslator([Named("a"), Named("b"), Named("c")], rotate=True)
    assert [rotating.translate("x", {}, []) for _ in range(7)] == list("abcabca")


def test_without_rotation_the_first_one_keeps_working():
    a, b = Named("a"), Named("b")
    plain = FailoverTranslator([a, b])
    assert {plain.translate("x", {}, []) for _ in range(4)} == {"a"} and b.calls == 0


def test_a_failing_one_is_skipped_and_comes_back_after_the_cool_down():
    clock = Clock()
    a, b = Named("a", fail=True), Named("b")
    rotating = FailoverTranslator([a, b], cool_down=30, clock=lambda: clock.now, rotate=True)
    assert [rotating.translate("x", {}, []) for _ in range(3)] == ["b", "b", "b"]
    assert a.calls == 1  # tried once, then left alone
    clock.now = 31
    a.fail = False
    assert "a" in {rotating.translate("x", {}, []) for _ in range(2)}


def test_every_one_failing_reports_the_error():
    with pytest.raises(TranslationError):
        FailoverTranslator([Named("a", True), Named("b", True)], rotate=True).translate("x", {}, [])


def entry(provider, label, key="k" * 12, **extra):
    return {"id": label, "label": label, "provider": provider, "api_key": key, "model": "", "base_url": "",
            "enabled": False, "cache": True, **extra}


def env_of(*entries, **more):
    return {"LUMI_TRANSLATOR_ENTRIES": json.dumps(list(entries)), **more}


def chain(env):
    return resolve_chain(Settings.from_env(env), env)


def test_only_the_entries_that_are_on_translate_and_in_the_order_of_the_list():
    env = env_of(
        entry("gemini", "Gemini 1", enabled=True), entry("gemini", "Gemini 2"),
        entry("deepseek", "Deepseek 1", enabled=True), entry("deepseek", "Deepseek 2", enabled=True),
    )
    assert [e.label for e in chain(env)] == ["Gemini 1", "Deepseek 1", "Deepseek 2"]
    assert [e.name for e in chain(env)] == ["gemini", "deepseek", "deepseek"]


def test_every_entry_uses_its_own_key_model_and_address():
    env = env_of(
        entry("gemini", "G1", key="key-one-aaaa", model="m1", enabled=True),
        entry("gemini", "G2", key="key-two-bbbb", enabled=True),
        entry("custom", "Mine", key="", base_url="http://127.0.0.1:9/v1", model="x", enabled=True),
    )
    first, second, third = chain(env)
    assert (first.api_key, first.model) == ("key-one-aaaa", "m1")
    assert (second.api_key, second.model) == ("key-two-bbbb", "gemini-3.5-flash-lite")
    assert third.base_url == "http://127.0.0.1:9/v1"


def test_several_entries_take_turns_and_a_single_one_is_used_directly():
    two = env_of(entry("gemini", "G1", enabled=True), entry("deepseek", "D1", enabled=True))
    translator = build_translator(Settings.from_env(two), two)
    assert isinstance(translator, FailoverTranslator) and translator._rotate
    one = env_of(entry("gemini", "G1", enabled=True), entry("deepseek", "D1"))
    assert isinstance(build_translator(Settings.from_env(one), one), OpenAICompatTranslator)


def test_nothing_on_means_nothing_configured():
    env = env_of(entry("gemini", "G1"), entry("deepseek", "D1"))
    assert chain(env) == []


def test_an_entry_that_is_on_without_a_key_is_reported_by_its_label():
    env = env_of(entry("gemini", "Gemini 1", key="", enabled=True))
    with pytest.raises(ConfigError, match="Gemini 1 needs an API key"):
        chain(env)


def test_a_provider_named_by_a_profile_uses_all_its_entries_whether_on_or_not_with_failover_and_its_model():
    env = env_of(entry("gemini", "G1"), entry("gemini", "G2"), entry("deepseek", "D1", enabled=True),
                 LUMI_TRANSLATOR_PROVIDER="gemini", LUMI_TRANSLATOR_MODEL="forced")
    found = chain(env)
    assert [e.label for e in found] == ["G1", "G2"] and all(e.model == "forced" for e in found)
    translator = build_translator(Settings.from_env(env), env)
    assert isinstance(translator, FailoverTranslator) and not translator._rotate


def test_a_provider_without_entries_still_reads_the_environment():
    env = {"LUMI_TRANSLATOR_PROVIDER": "deepseek", "LUMI_DEEPSEEK_API_KEY": "from-env"}
    assert chain(env)[0].api_key == "from-env"


def test_each_entry_has_its_own_cache_tick_under_the_master_switch():
    env = env_of(entry("gemini", "Cached", enabled=True), entry("deepseek", "Plain", enabled=True, cache=False))
    master = {"on": True}
    translator = build_translator(Settings.from_env(env), env, TranslationCache(None), lambda: master["on"])
    cached, plain = translator._translators
    assert isinstance(cached, CachedTranslator) and isinstance(plain, CachedTranslator)
    assert cached._is_on() is True and plain._is_on() is False
    master["on"] = False
    assert cached._is_on() is False
