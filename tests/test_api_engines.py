import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.screen.grabber import ImageFileGrabber
from lumi.screen.sources import SourceInfo
from lumi.screen.capture_service import CaptureService
from lumi.config import Settings
from lumi.translate.engine_config import EngineConfigStore
from lumi.ocr.engines import EngineRegistry


class Lister:
    def list_sources(self):
        return [SourceInfo("monitor:1", "monitor", "Screen", 100, 100)]


class Synth:
    sample_rate = 1000

    def list_preset_voices(self):
        return [("V", "v")]

    def synthesize(self, text, voice_key):
        return np.zeros(10, dtype=np.float32)


class Player:
    def play(self, audio, rate):
        pass


@pytest.fixture
def env(tmp_path):
    registry = EngineRegistry(
        {"windows": lambda: None, "rapidocr": lambda: None}, availability={"windows": lambda: True, "rapidocr": lambda: False}
    )
    service = CaptureService(ImageFileGrabber({}), Lister(), registry)
    store = EngineConfigStore(tmp_path / "engines.json")
    app = create_app(
        Settings(data_dir=tmp_path), None, lambda p: Synth(), Player(),
        capture=service, engine_config=store, base_env={},
    )
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        yield client, store, tmp_path


def test_lists_the_providers_the_entries_and_the_ocr_engines_without_secrets(env):
    client, *_ = env
    data = client.get("/api/engines").json()
    names = {t["name"]: t for t in data["translators"]}
    assert {"deepseek", "gemini", "ollama", "custom"} <= set(names) and "local" not in names
    assert all(not t["configured"] for t in data["translators"] if not t["local"])
    assert data["ocr"] == {"windows": True, "rapidocr": False} and data["entries"] == []


def add(client, provider, label, key, **extra):
    response = client.post("/api/engines/entries", json={"provider": provider, "label": label, "api_key": key, **extra})
    assert response.status_code == 200
    return response.json()


def test_each_key_is_its_own_entry_and_the_key_is_never_returned(env):
    client, store, tmp_path = env
    add(client, "gemini", "Gemini 1", "sk-secret-aaaaaaaa1111")
    body = add(client, "gemini", "Gemini 2", "sk-secret-bbbbbbbb2222")
    assert [(e["label"], e["key_hint"], e["enabled"], e["cache"]) for e in body["entries"]] == [
        ("Gemini 1", "…1111", False, True),
        ("Gemini 2", "…2222", False, True),
    ]
    assert "sk-secret" not in json.dumps(client.get("/api/engines").json())
    assert "sk-secret-aaaaaaaa1111" in (tmp_path / "engines.json").read_text(encoding="utf-8")  # saved in the app folder


def test_the_ticks_and_the_details_are_changed_per_entry(env):
    client, store, _ = env
    first = add(client, "gemini", "G1", "aaaaaaaaaaaa1111")["entries"][0]["id"]
    second = add(client, "deepseek", "D1", "bbbbbbbbbbbb2222")["entries"][1]["id"]
    client.put(f"/api/engines/entries/{first}", json={"enabled": True, "cache": False})
    client.put(f"/api/engines/entries/{second}", json={"label": "Spare", "model": "m2"})
    entries = {e["id"]: e for e in client.get("/api/engines").json()["entries"]}
    assert (entries[first]["enabled"], entries[first]["cache"]) == (True, False)
    assert (entries[second]["enabled"], entries[second]["label"], entries[second]["model"]) == (False, "Spare", "m2")
    assert store.entries()[0]["api_key"] == "aaaaaaaaaaaa1111"  # leaving the key out keeps it


def test_invalid_entries_are_a_400_and_an_unknown_one_a_404_or_400(env):
    client, *_ = env
    assert client.post("/api/engines/entries", json={"provider": "nope"}).status_code == 400
    assert client.post("/api/engines/entries", json={"provider": "gemini", "api_key": "has space"}).status_code == 400
    assert client.put("/api/engines/entries/zzzz", json={"enabled": True}).status_code == 400
    assert client.delete("/api/engines/entries/zzzz").status_code == 400
    assert client.delete("/api/engines/entries/local:translate-x").status_code == 400


def test_an_entry_that_is_switched_on_without_what_it_needs_is_reported(env):
    client, *_ = env
    entry = add(client, "gemini", "G1", "")["entries"][0]["id"]
    body = client.put(f"/api/engines/entries/{entry}", json={"enabled": True}).json()
    assert "needs an API key" in body["warning"]
    assert client.put(f"/api/engines/entries/{entry}", json={"api_key": "kkkkkkkkkkkk"}).json()["warning"] is None


def test_a_saved_key_can_be_used_by_a_profile_and_removing_it_is_reported(env):
    client, *_ = env
    active = client.get("/api/profile").json()
    body = {**active, "translator_provider": "deepseek"}
    assert client.put(f"/api/profiles/{active['id']}", json=body).status_code == 400  # no key yet
    entry = add(client, "deepseek", "D1", "k")["entries"][0]["id"]
    assert client.put(f"/api/profiles/{active['id']}", json=body).status_code == 200  # not switched on, still chosen by name
    removed = client.delete(f"/api/engines/entries/{entry}")
    assert removed.status_code == 200 and "deepseek" in removed.json()["warning"]


def test_lines_report_a_missing_translator_until_one_is_switched_on(env):
    client, *_ = env
    entry = add(client, "deepseek", "D1", "k")["entries"][0]["id"]  # saved but not on
    with client.websocket_connect("ws://127.0.0.1/ws") as ws:
        client.post("/api/text", json={"text": "Hello there."})
        event = next(e for e in iter(ws.receive_json, None) if e["type"] == "subtitle")
    assert "Engines" in event["error"]
    assert entry


def test_test_button_asks_that_entry_only(env):
    client, *_ = env
    entry = add(client, "gemini", "G1", "")["entries"][0]["id"]
    result = client.post(f"/api/engines/entries/{entry}/test").json()
    assert result["ok"] is False and "needs an API key" in result["error"]
    assert client.post("/api/engines/entries/zzzz/test").json()["ok"] is False


def test_engine_routes_are_local_only(tmp_path):
    service = CaptureService(ImageFileGrabber({}), Lister(), EngineRegistry({}, {}))
    app = create_app(
        Settings(data_dir=tmp_path), None, lambda p: Synth(), Player(),
        capture=service, engine_config=EngineConfigStore(tmp_path / "e.json"), base_env={},
    )
    remote = TestClient(app, base_url="http://127.0.0.1", client=("192.168.1.9", 50000))
    for method, path in (
        ("get", "/api/engines"), ("post", "/api/engines/entries"), ("put", "/api/engines/entries/x"),
        ("delete", "/api/engines/entries/x"), ("post", "/api/engines/entries/x/test"),
    ):
        assert getattr(remote, method)(path).status_code == 403, path
