import json

import pytest

from lumi.engine_config import EngineConfigError, EngineConfigStore


def test_empty_store_has_no_providers(tmp_path):
    store = EngineConfigStore(tmp_path / "engines.json")
    assert store.providers() == {} and store.default_provider() == "" and store.as_env() == {}


def test_saved_values_survive_a_restart_and_become_env(tmp_path):
    path = tmp_path / "engines.json"
    store = EngineConfigStore(path)
    store.set_provider("deepseek", api_key="sk-secret", model="m1")
    store.set_provider("ollama", model="local-model", base_url="http://127.0.0.1:9999/v1")
    store.set_default("deepseek,ollama")
    again = EngineConfigStore(path)
    assert again.providers()["deepseek"] == {"api_key": "sk-secret", "model": "m1", "base_url": ""}
    assert again.as_env() == {
        "LUMI_DEEPSEEK_API_KEY": "sk-secret",
        "LUMI_DEEPSEEK_MODEL": "m1",
        "LUMI_OLLAMA_MODEL": "local-model",
        "LUMI_OLLAMA_BASE_URL": "http://127.0.0.1:9999/v1",
        "LUMI_TRANSLATOR_PROVIDER": "deepseek,ollama",
    }


def test_api_key_none_keeps_and_empty_clears(tmp_path):
    store = EngineConfigStore(tmp_path / "e.json")
    store.set_provider("deepseek", api_key="k", model="a")
    store.set_provider("deepseek", api_key=None, model="b")
    assert store.providers()["deepseek"]["api_key"] == "k" and store.providers()["deepseek"]["model"] == "b"
    store.set_provider("deepseek", api_key="", model="b")
    assert store.providers()["deepseek"]["api_key"] == ""


def test_remove_provider_also_drops_it_from_the_default_chain(tmp_path):
    store = EngineConfigStore(tmp_path / "e.json")
    store.set_provider("deepseek", api_key="k")
    store.set_provider("gemini", api_key="g")
    store.set_default("deepseek,gemini")
    store.remove_provider("deepseek")
    assert "deepseek" not in store.providers() and store.default_provider() == "gemini"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"name": "nope"},
        {"name": "deepseek", "api_key": "has space"},
        {"name": "deepseek", "api_key": "line\nbreak"},
        {"name": "deepseek", "api_key": "k" * 501},
        {"name": "deepseek", "model": "m" * 101},
        {"name": "deepseek", "base_url": "ftp://x"},
        {"name": "deepseek", "base_url": "http://" + "x" * 300},
    ],
)
def test_invalid_values_are_rejected_and_nothing_is_saved(tmp_path, kwargs):
    store = EngineConfigStore(tmp_path / "e.json")
    with pytest.raises(EngineConfigError):
        store.set_provider(**kwargs)
    assert not (tmp_path / "e.json").exists()


def test_default_chain_must_name_known_providers(tmp_path):
    store = EngineConfigStore(tmp_path / "e.json")
    with pytest.raises(EngineConfigError):
        store.set_default("deepseek,nope")
    store.set_default(" Deepseek , gemini ")
    assert store.default_provider() == "deepseek,gemini"
    store.set_default("")
    assert store.default_provider() == ""


def test_a_corrupt_file_is_reported_clearly(tmp_path):
    path = tmp_path / "engines.json"
    path.write_text("{oops", encoding="utf-8")
    with pytest.raises(EngineConfigError, match="engines.json"):
        EngineConfigStore(path).providers()


def test_the_file_is_plain_json_written_atomically(tmp_path):
    path = tmp_path / "sub" / "engines.json"
    EngineConfigStore(path).set_provider("groq", api_key="k", model="m")
    assert json.loads(path.read_text(encoding="utf-8"))["providers"]["groq"]["model"] == "m"
    assert not list(path.parent.glob("*.tmp"))
