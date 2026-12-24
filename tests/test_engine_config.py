import json

import pytest

from lumi.translate.engine_config import EngineConfigError, EngineConfigStore, key_hint


def test_an_empty_store_has_no_entries_and_no_env(tmp_path):
    store = EngineConfigStore(tmp_path / "engines.json")
    assert store.entries() == [] and store.as_env() == {}


def test_entries_keep_their_own_label_key_model_and_ticks(tmp_path):
    path = tmp_path / "engines.json"
    store = EngineConfigStore(path)
    a = store.add_entry("gemini", "Gemini 1", "aaaaaaaaaaaa1111", "model-a")
    b = store.add_entry("gemini", "Gemini 2", "bbbbbbbbbbbb2222")
    store.add_entry("deepseek", "", "cccccccccccc3333")
    again = EngineConfigStore(path).entries()
    assert [(e["id"], e["label"], e["api_key"], e["model"]) for e in again[:2]] == [
        (a, "Gemini 1", "aaaaaaaaaaaa1111", "model-a"),
        (b, "Gemini 2", "bbbbbbbbbbbb2222", ""),
    ]
    assert again[2]["label"] == "deepseek 1"  # a name is made up when none is given
    assert all(e["enabled"] is False and e["cache"] is True for e in again)  # saving a key does not turn it on


def test_the_ticks_and_the_rest_can_be_changed_one_entry_at_a_time(tmp_path):
    store = EngineConfigStore(tmp_path / "engines.json")
    a = store.add_entry("gemini", "G1", "aaaaaaaaaaaa1111")
    b = store.add_entry("gemini", "G2", "bbbbbbbbbbbb2222")
    store.update_entry(a, enabled=True, cache=False)
    store.update_entry(b, label="Spare", model="m2", base_url="https://example.test/v1")
    first, second = store.entries()
    assert (first["enabled"], first["cache"], first["api_key"]) == (True, False, "aaaaaaaaaaaa1111")
    assert (second["enabled"], second["label"], second["model"], second["base_url"]) == (False, "Spare", "m2", "https://example.test/v1")
    store.update_entry(b, api_key="dddddddddddd4444")
    assert store.entries()[1]["api_key"] == "dddddddddddd4444"


def test_public_entries_never_carry_the_key(tmp_path):
    store = EngineConfigStore(tmp_path / "engines.json")
    store.add_entry("gemini", "G1", "aaaaaaaaaaaa1111")
    shown = store.public_entries()[0]
    assert "api_key" not in shown and shown["has_key"] and shown["key_hint"] == "…1111"
    assert "aaaaaaaaaaaa1111" not in json.dumps(shown)
    assert key_hint("short") == "…" and key_hint("") == ""


def test_env_carries_every_entry_for_the_translator(tmp_path):
    store = EngineConfigStore(tmp_path / "engines.json")
    store.add_entry("gemini", "G1", "aaaaaaaaaaaa1111", enabled=True)
    entries = json.loads(store.as_env()["LUMI_TRANSLATOR_ENTRIES"])
    assert entries[0]["provider"] == "gemini" and entries[0]["api_key"] == "aaaaaaaaaaaa1111" and entries[0]["enabled"]


def test_remove_entry(tmp_path):
    store = EngineConfigStore(tmp_path / "engines.json")
    a = store.add_entry("gemini", "G1", "aaaaaaaaaaaa1111")
    store.remove_entry(a)
    assert store.entries() == []
    with pytest.raises(EngineConfigError):
        store.remove_entry(a)
    with pytest.raises(EngineConfigError):
        store.update_entry(a, enabled=True)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"provider": "nope"},
        {"provider": "local"},
        {"provider": "gemini", "api_key": "has space"},
        {"provider": "gemini", "api_key": "line\nbreak"},
        {"provider": "gemini", "api_key": "k" * 501},
        {"provider": "gemini", "model": "m" * 101},
        {"provider": "gemini", "label": "l" * 61},
        {"provider": "custom", "base_url": "ftp://example.test"},
    ],
)
def test_invalid_values_are_rejected_and_nothing_is_saved(tmp_path, kwargs):
    store = EngineConfigStore(tmp_path / "engines.json")
    with pytest.raises(EngineConfigError):
        store.add_entry(**kwargs)
    assert store.entries() == []


def test_models_of_this_pc_only_keep_their_two_ticks(tmp_path):
    store = EngineConfigStore(tmp_path / "engines.json")
    assert store.local_flags("translate-a") == {"enabled": False, "cache": True}
    store.set_local_flags("translate-a", enabled=True)
    store.set_local_flags("translate-b", cache=False)
    again = EngineConfigStore(tmp_path / "engines.json")
    assert again.local_flags("translate-a") == {"enabled": True, "cache": True}
    assert again.local_flags("translate-b") == {"enabled": False, "cache": False}
    assert again.any_enabled(["translate-a"]) and not again.any_enabled(["translate-b"])


def test_a_corrupt_file_is_reported_clearly(tmp_path):
    path = tmp_path / "engines.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(EngineConfigError, match="not valid JSON"):
        EngineConfigStore(path).entries()
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(EngineConfigError, match="JSON object"):
        EngineConfigStore(path).entries()
