from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.config import Settings
from lumi.providers import build_translator
from lumi.translation_cache import CacheConfig, CachedTranslator, TranslationCache, cache_key
from lumi.translator import TranslationError
from tests.test_api_engines import Synth


class Counting:
    def __init__(self, answer="Xin chào."):
        self.calls, self.answer = 0, answer

    def translate(self, text, glossary, recent):
        self.calls += 1
        return self.answer


class Player:
    def play(self, audio, sample_rate):
        pass


def test_a_repeated_line_is_answered_from_the_cache():
    inner, cache = Counting(), TranslationCache(None)
    translator = CachedTranslator(inner, cache, "deepseek", "m1", lambda: True)
    assert translator.translate("Hello.", {}, []) == translator.translate("Hello.", {}, [("a", "b")]) == "Xin chào."
    assert inner.calls == 1 and cache.count() == 1


def test_switched_off_neither_reads_nor_writes():
    inner, cache = Counting(), TranslationCache(None)
    translator = CachedTranslator(inner, cache, "deepseek", "m1", lambda: False)
    translator.translate("Hello.", {}, [])
    translator.translate("Hello.", {}, [])
    assert inner.calls == 2 and cache.count() == 0


def test_each_provider_model_and_glossary_match_has_its_own_entry():
    assert cache_key("a", "m", "Hello", {}) != cache_key("b", "m", "Hello", {})
    assert cache_key("a", "m1", "Hello", {}) != cache_key("a", "m2", "Hello", {})
    assert cache_key("a", "m", "Hello", {"hello": "chào"}) != cache_key("a", "m", "Hello", {})
    assert cache_key("a", "m", "Hello", {"unrelated": "x"}) == cache_key("a", "m", "Hello", {})


def test_a_failure_and_an_empty_answer_are_not_remembered():
    class Failing:
        def translate(self, text, glossary, recent):
            raise TranslationError("down")

    cache = TranslationCache(None)
    try:
        CachedTranslator(Failing(), cache, "p", "m", lambda: True).translate("Hi", {}, [])
    except TranslationError:
        pass
    CachedTranslator(Counting("  "), cache, "p", "m", lambda: True).translate("Hi", {}, [])
    assert cache.count() == 0


def test_the_oldest_lines_go_first_when_the_cache_is_full():
    cache = TranslationCache(None, max_entries=3)
    for n in range(5):
        cache.put(f"k{n}", "p", f"v{n}")
    assert cache.count() == 3 and cache.get("k4") == "v4" and cache.get("k0") is None


def test_clear_all_or_one_provider(tmp_path):
    cache = TranslationCache(tmp_path / "t.db")
    cache.put("1", "local", "a")
    cache.put("2", "deepseek", "b")
    cache.clear("local")
    assert cache.get("1") is None and cache.get("2") == "b"
    cache.close()
    reopened = TranslationCache(tmp_path / "t.db")
    assert reopened.get("2") == "b"  # lines survive a restart
    reopened.clear()
    assert reopened.count() == 0


def test_the_master_switch_defaults_on_and_is_remembered(tmp_path):
    config = CacheConfig(tmp_path / "c.json")
    assert config.enabled()
    config.save(False)
    assert not CacheConfig(tmp_path / "c.json").enabled()


def make(tmp_path):
    app = create_app(Settings(data_dir=tmp_path), None, lambda profile: Synth(), Player())
    return TestClient(app, client=("127.0.0.1", 50000))


def test_cache_api_saves_the_master_switch_and_clears_the_lines(tmp_path):
    client = make(tmp_path)
    assert client.get("/api/cache").json() == {"enabled": True, "entries": 0}
    assert client.put("/api/cache", json={"enabled": False}).json()["enabled"] is False
    assert make(tmp_path).get("/api/cache").json()["enabled"] is False
    assert client.delete("/api/cache").json()["entries"] == 0
    assert client.put("/api/cache", json={"enabled": "maybe"}).status_code == 422
