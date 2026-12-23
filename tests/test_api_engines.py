import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.capture.grabber import ImageFileGrabber
from lumi.capture.sources import SourceInfo
from lumi.capture_service import CaptureService
from lumi.config import Settings
from lumi.engine_config import EngineConfigStore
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
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        yield client, store, tmp_path


def test_lists_every_provider_and_the_ocr_engines_without_secrets(env):
    client, *_ = env
    data = client.get("/api/engines").json()
    names = {t["name"]: t for t in data["translators"]}
    assert {"deepseek", "gemini", "ollama", "custom"} <= set(names)
    assert all(not t["configured"] for t in data["translators"] if not t["local"])
    assert data["ocr"] == {"windows": True, "rapidocr": False}
    assert data["default_provider"] == ""


def test_saving_a_key_configures_the_provider_and_never_returns_the_key(env):
    client, store, tmp_path = env
    response = client.put("/api/engines/deepseek", json={"api_key": "sk-top-secret", "model": ""})
    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is True and body["has_key"] is True
    assert "sk-top-secret" not in json.dumps(client.get("/api/engines").json())
    assert "sk-top-secret" in (tmp_path / "engines.json").read_text(encoding="utf-8")  # saved in the app folder
    assert store.providers()["deepseek"]["api_key"] == "sk-top-secret"


def test_leaving_the_key_out_keeps_the_saved_one_and_empty_clears_it(env):
    client, store, _ = env
    client.put("/api/engines/deepseek", json={"api_key": "k1"})
    client.put("/api/engines/deepseek", json={"model": "other"})
    assert store.providers()["deepseek"]["api_key"] == "k1"
    client.put("/api/engines/deepseek", json={"api_key": ""})
    deepseek = next(t for t in client.get("/api/engines").json()["translators"] if t["name"] == "deepseek")
    assert deepseek["has_key"] is False
    assert store.providers()["deepseek"]["api_key"] == ""


def test_invalid_settings_are_a_400(env):
    client, *_ = env
    assert client.put("/api/engines/nope", json={"api_key": "k"}).status_code == 400
    assert client.put("/api/engines/deepseek", json={"api_key": "has space"}).status_code == 400
    assert client.put("/api/engines/deepseek", json={"base_url": "ftp://x"}).status_code == 400


def test_a_saved_provider_can_be_used_by_a_profile_and_removing_it_is_reported(env):
    client, *_ = env
    active = client.get("/api/profile").json()
    body = {**active, "translator_provider": "deepseek"}
    assert client.put(f"/api/profiles/{active['id']}", json=body).status_code == 400  # not configured yet
    client.put("/api/engines/deepseek", json={"api_key": "k"})
    assert client.put(f"/api/profiles/{active['id']}", json=body).status_code == 200
    removed = client.delete("/api/engines/deepseek")
    assert removed.status_code == 200 and "deepseek" in removed.json()["warning"]


def test_default_providers_are_saved_and_must_exist(env):
    client, store, _ = env
    client.put("/api/engines/deepseek", json={"api_key": "k"})
    assert client.put("/api/engines", json={"default_provider": "deepseek"}).json()["default_provider"] == "deepseek"
    assert client.put("/api/engines", json={"default_provider": "nope"}).status_code == 400
    assert store.default_provider() == "deepseek"


def test_lines_report_a_missing_translator_until_one_is_configured(env):
    client, *_ = env
    with client.websocket_connect("/ws") as ws:
        client.post("/api/text", json={"text": "Hello there."})
        event = next(e for e in iter(ws.receive_json, None) if e["type"] == "subtitle")
    assert "Engines" in event["error"]


def test_test_button_reports_a_failure_for_an_unconfigured_provider(env):
    client, *_ = env
    result = client.post("/api/engines/deepseek/test").json()
    assert result["ok"] is False and "LUMI_DEEPSEEK_API_KEY" in result["error"]


def test_engine_routes_are_local_only(tmp_path):
    service = CaptureService(ImageFileGrabber({}), Lister(), EngineRegistry({}, {}))
    app = create_app(
        Settings(data_dir=tmp_path), None, lambda p: Synth(), Player(),
        capture=service, engine_config=EngineConfigStore(tmp_path / "e.json"), base_env={},
    )
    remote = TestClient(app, client=("192.168.1.9", 50000))
    for method, path in (
        ("get", "/api/engines"), ("put", "/api/engines"), ("put", "/api/engines/deepseek"),
        ("delete", "/api/engines/deepseek"), ("post", "/api/engines/deepseek/test"),
    ):
        assert getattr(remote, method)(path).status_code == 403, path
